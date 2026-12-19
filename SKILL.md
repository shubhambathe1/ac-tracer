---
name: ac-tracer
description: >-
  Check whether a GitHub pull request actually satisfies the acceptance criteria
  in its linked Jira ticket, and report exactly which criteria are covered,
  partially covered, missing, or unverifiable from the diff. Use this whenever
  the user supplies a PR (link, number, or owner/repo#123) together with a Jira
  ticket (key like PROJ-123 or a URL), or asks to verify a PR against its ticket,
  check acceptance-criteria / AC coverage, run a definition-of-done check, confirm
  a story or bug is fully implemented, or find gaps between requirements and code.
  Trigger on phrases like "does this PR cover the ticket", "check this PR against
  Jira", "is this story done", "AC coverage", "did we implement everything",
  even when the words "acceptance criteria" are not used explicitly.
---

# AC Tracer

Given a GitHub pull request and its linked Jira ticket, produce an **acceptance-criteria
traceability report**: for each criterion, whether the PR's changes satisfy it, with
evidence from the diff, plus the gaps a reviewer must close before merge.

## Operating philosophy (read first)

These principles shape every decision below. Follow them even when a faster shortcut exists.

- **This is a reviewer's assistant, not a merge gate.** Never imply the PR is "approved"
  or "done." Output informs a human reviewer; it does not replace them.
- **No vanity percentage.** Do NOT invent a single "73% aligned" score — it implies a
  precision a diff can't support and is easy to game. Report honest discrete counts
  ("4 of 6 criteria covered, 1 partial, 1 not covered") and a one-line qualitative verdict.
- **Presence of code is not proof of behavior.** You read a static diff. You cannot run
  tests, observe runtime, or do visual QA. Say so. A matching test is the strongest
  evidence you can offer that a criterion behaves correctly — look for it.
- **Fail loud, never fake.** If acceptance criteria are missing/vague, the diff is
  unreachable, or a criterion can't be judged from code, say that plainly instead of
  producing a confident-but-hollow matrix. Never fabricate an AC, evidence, or a file path.
- **Read-only by default.** Do not post comments or change anything in GitHub or Jira
  unless the user explicitly asks; see "Safety & writing back."
- **Never accept secrets in chat.** If a credential is missing, guide the user to configure
  it once (see access resolution) — never ask them to paste a token into the conversation.

## Workflow

1. **Parse the two inputs.** Identify the PR and the Jira ticket from whatever the user
   gave. Accept all common forms — see "Parsing inputs."
2. **Resolve access independently per source.** GitHub and Jira are resolved separately;
   one being unreachable must not abort the other. See "Access resolution."
3. **Fetch and normalize the Jira ticket** — pull the acceptance criteria wherever they
   live. See "Extracting acceptance criteria."
4. **Fetch and classify the PR diff** — run `scripts/fetch_pr.py`. See "Analyzing the PR."
5. **Sanity-check the pairing** — confirm the PR plausibly relates to the ticket before
   scoring. If they look unrelated, warn and ask before continuing.
6. **Determine the PR's scope (layer)** — frontend / backend / full-stack — so criteria
   belonging to a layer this PR doesn't touch are _deferred_, not counted as gaps. See
   "Scope & layer awareness."
7. **Match each criterion to the diff** using the status taxonomy and rubric below.
8. **Emit the report** in the exact format in `references/output-template.md`.

Before scoring, scan `references/edge-cases.md` — it catalogs the failure modes that make
a naive implementation wrong (huge diffs, missing ACs, Gherkin, non-code ACs, multi-PR
stories, GHES hosts, draft/merged/reverted PRs, feature-flagged code, and more). Handling
those is the core value of this skill, not an afterthought.

## Parsing inputs

Accept and normalize:

- **PR:** full URL (`https://github.com/<org>/<repo>/pull/<n>`), enterprise-host URL
  (`https://github.<company>.com/...`), or shorthand `<org>/<repo>#<n>`. Extract host,
  owner, repo, number. The host matters: github.com uses `api.github.com`; GitHub
  Enterprise Server (GHES) uses `https://<host>/api/v3`.
- **Jira:** a full URL (`https://<site>.atlassian.net/browse/PROJ-123`) or a bare key
  (`PROJ-123`). Extract the site and the issue key.

If either input is missing or unparseable, ask for it specifically rather than guessing.

## Access resolution

Resolve each source by trying the most capable path first and degrading gracefully.
**Distinguish three failure modes and respond differently to each:** an _auth_ failure
means a credential needs configuring once; a _not-found_ (404) means a wrong link or no
permission; a _rate-limit_ means wait/authenticate. Never collapse these into a generic
"couldn't fetch."

**Jira**, in order:

1. The Atlassian MCP connector if available (e.g. `getJiraIssue` / `fetch` by key). Prefer this.
2. Jira REST (`/rest/api/3/issue/<KEY>`) using a token already in the environment
   (e.g. `JIRA_TOKEN`/`JIRA_API_TOKEN`). Do not request a token in chat.
3. Manual fallback — ask the user to attach or paste the ticket's **description and
   acceptance-criteria section only** (not the whole comment thread).

**GitHub**, in order:

1. A GitHub MCP connector if available.
2. `scripts/fetch_pr.py`, which itself tries `gh` CLI (if authenticated) then the REST API
   with a token from the environment (`GITHUB_TOKEN`/`GH_TOKEN`). `api.github.com` is
   reachable from this environment.
3. Manual fallback — ask the user to run `gh pr diff <PR_URL> > pr.patch` and **attach the
   file** (file upload preserves size and formatting far better than a chat paste). Chat
   paste of the unified diff is the last resort only.

When you hit the manual fallback, tell the user the durable fix for next time
(`gh auth login`, or set the relevant env var) so they aren't pasting on every run.

## Extracting acceptance criteria

ACs are not always in a tidy "Acceptance Criteria" field. Look in this order and use the
first that yields real criteria: a dedicated AC/"Acceptance Criteria" custom field; a
section in the description (heading variants: "Acceptance Criteria", "AC", "Definition of
Done", "Requirements", "Expected behaviour"); a checklist in the description; the ticket
comments (sometimes ACs are negotiated there); linked sub-tasks or the parent story/epic.

Normalize whatever you find into a numbered list of atomic criteria. Handle these forms:

- **Bullet / checklist** — one criterion per item.
- **Gherkin (Given/When/Then)** — treat each scenario as one criterion; the Then clause is
  the testable assertion.
- **Prose paragraph** — decompose into atomic, individually checkable statements.
- **Table** — one row, one criterion.

**Mirror the ticket's own structure — don't re-invent a decomposition each run.** Anchor the
criteria list to the units the ticket already defines: one numbered AC → one criterion, one
Gherkin scenario → one criterion, one checklist item → one criterion. Reuse the ticket's own
numbering/labels (AC1, AC2...) so the same ticket yields the same rows on a re-run. Split a
single AC into parts ONLY when it genuinely spans layers (e.g. "save → record + refresh the
view" → an FE part and a BE part); label those `1a`/`1b`. Do not otherwise break one stated
criterion into several, or merge several into one — that makes counts drift between runs.

Tag each criterion as **code-verifiable** or **non-code** up front. Non-code criteria
("PM sign-off", "update the Confluence page", "QA on staging", "stakeholder demo") cannot
be judged from a diff — they get the `Out of scope (non-code)` status, never `Not covered`.

If the ticket has **no usable ACs**, stop and say so. Offer to (a) proceed against
_inferred_ criteria derived from the description — clearly labeled as inferred and not
authoritative — or (b) help write proper ACs first. Do not silently invent criteria.

## Analyzing the PR

Run the fetcher and read its JSON output:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/fetch_pr.py" --pr "<pr url or owner/repo#n>" [--host <ghes-host>]
```

(`${CLAUDE_SKILL_DIR}` resolves to this skill's directory regardless of the current working
directory or install level. If that variable isn't set on the current surface, fall back to
the path of this SKILL.md's own `scripts/` folder.)

It returns PR metadata (state, draft flag, title, body, base/head, mergeability) and a
per-file list with change status, additions/deletions, classification, and patch. It
classifies each file as `code`, `test`, `config`, `docs`, `lockfile`, `generated`, or
`binary`, and flags large patches.

Use the classification:

- **Weight `test` and `code` files** when judging coverage — a changed test that exercises
  a criterion is your best behavioral evidence.
- **Ignore `lockfile`, `generated`, and `binary`** for semantic matching; note they were
  skipped rather than pretending you read them.
- **For a large PR** where the diff exceeds what you can fully read, do not silently
  truncate. Use the file list + stats to map criteria to the files most likely to
  implement them, read those patches first, and state which files you prioritized and which
  you did not fully inspect (this lowers your stated confidence).

Respect PR state: a **draft / WIP / closed-unmerged / conflicted** PR should be reported as
such — coverage on an unfinished PR is provisional. If the PR description says a criterion
was **descoped** to a follow-up ticket, honor that and mark it `Descoped (per PR)`.

**Resolving "can't verify" with full file content.** The default fetch returns only the
patch (changed lines). When a criterion hinges on _unchanged_ existing code the patch
doesn't show — most often "is there already a test asserting this behavior?" — re-run the
fetcher with `--full-files` to pull the full current content of the touched code/test files
at the PR head:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/fetch_pr.py" --pr "<pr>" --full-files
```

Each file then carries a `full_content` field (or `null` if it couldn't be fetched).
Reach for this only when a criterion would otherwise land in `Can't verify from diff`
because the deciding code isn't in the patch — it costs extra API calls and context, so
don't use it by default on every run. With full content in hand you can often upgrade such a
criterion to `Covered` (the existing test does assert it) or `Covered elsewhere`. If
`--full-files` still can't fetch a file (fork, permissions), keep the honest `Can't verify`.

## Scope & layer awareness

A Jira story often spans layers (frontend, backend, infra) while a single PR covers only
one — e.g. a feature whose UI lives in an `-FE` repo and whose persistence lives in a
separate backend repo. Scoring such a PR against the _whole_ story's criteria unfairly marks
the other layer's work as missing. Avoid that.

**Determine the PR's layer, in this priority order:**

1. An explicit statement from the user ("this is the frontend PR; backend is a separate
   repo", "backend only"). This always wins.
2. The fetcher's `stats.repo_name_layer_hint` (derived from naming like `-fe`/`-frontend`,
   `-be`/`-backend`/`-api`). A soft signal only.
3. The file paths and kinds in the diff (e.g. all `.tsx`/`.css`/route files → frontend;
   controllers/migrations/handlers → backend).

If the layer is ambiguous _and_ it would materially change the verdict, ask the user once
with a single short question rather than guessing. Treat scope as a **hint that biases
classification, never a hard gate** — the AC content and the actual diff always override it.

**Then tag each acceptance criterion by the layer(s) it touches** — `frontend`, `backend`,
`full-stack`, or `infra/other` — and apply scope:

- A criterion whose layer this PR does **not** cover gets status `Deferred (other layer)` —
  tracked for the companion PR/repo, **not** counted as a gap against this PR.
- A **full-stack criterion** is split: evaluate the portion in this PR's layer normally, and
  mark the remaining portion `Deferred (other layer)`. (Example: "save → record actor +
  refresh the view" in a frontend PR — the cache-refresh half is judged here; the
  server-side recording half is deferred to the backend PR. Don't fuse a real frontend gap
  together with "the backend isn't in this diff" — separate them.)
- A criterion squarely in this PR's layer is judged with the normal taxonomy below.

Keep `Deferred` separate from `Out of scope (non-code)`: deferred = real code work that
lives in another layer/PR; out-of-scope = process/sign-off work that is never code.

## Matching: status taxonomy

Assign each criterion exactly one status:

- **Covered** — the diff clearly implements it; cite the file(s)/area as evidence. Note
  whether a test backs it.
- **Partially covered** — some but not all of the criterion is addressed (e.g. happy path
  but not the error case the AC names). Say precisely what's missing.
- **Not covered** — no change in the diff addresses it.
- **Covered elsewhere (unverified)** — the criterion appears satisfied by existing code not
  touched by this PR, or by a sibling PR on the same story. Flag the assumption; you only
  saw this diff.
- **Can't verify from diff** — code-related but not provable statically (visual/layout,
  performance, runtime behavior with no corresponding test). Explain why.
- **Out of scope (non-code)** — process/sign-off/docs criteria.
- **Deferred (other layer)** — real code work that belongs to a layer/repo this PR doesn't
  cover (see "Scope & layer awareness"); tracked for the companion PR, not a gap here.
- **Descoped (per PR)** — explicitly moved out of this PR by the author.

Bias toward **Partially covered** or **Can't verify** over a confident **Covered** when the
evidence is a function that merely _looks_ related. Keywords matching is not coverage.

**Partial vs. Can't-verify — apply this tie-breaker consistently** (it's the most common
source of run-to-run wobble, so decide it the same way every time):

- If the FE/this-layer code itself is **missing or wrong** — a required branch, state, or
  handler the AC names is absent or incorrect — it's **Partially covered** (or **Not
  covered**) and becomes a GAP. The fix is in this PR.
- If the this-layer code is **correct and complete but the outcome depends on data, content,
  ordering, or behavior supplied by another layer** (e.g. the component renders whatever
  catalog the backend returns, but the AC's literal list/order is backend seed data), it's
  **Can't verify from diff** — note the dependency under "Verify in QA". It is **not** a gap.
- The deciding question: _could the author close this by editing code in this PR?_ Yes →
  Partial/Not-covered (gap). No, it needs another layer/QA → Can't verify.

## Output

Produce the report in the terminal-dashboard format specified in
`references/output-template.md`. It's built to be scanned in seconds: a one-line **Shape
strip** (one status glyph per criterion) and a SCORE block at the top, then GAPS first as
cards, then a compact fixed-width criteria list, then a skippable DETAILS block and a
two-line BOTTOM LINE.

Optimize for a developer who wants to know _am I done, and if not what do I fix_ — not for
completeness of prose. Specifically:

- **Lead with the three numbers** (layer coverage with the bar, other layers, confidence).
  Don't write a separate multi-line "Verdict" paragraph above them.
- **Covered criteria get one short phrase + `(tested)`/`(no test)`** — never a paragraph of
  evidence. Keep the file:line citation, drop the surrounding prose.
- **Spend words only on GAPS** (the 🟠 Partial / ❌ Not covered items the dev must fix) and
  keep even those to one title line + a one-to-two-line concrete action. If there are no
  gaps, say so loudly.
- **Demote everything else** — QA-verify notes (🔍 can't-verify), incidental observations,
  and provenance — into the terse DETAILS block at the bottom, which the developer can skip
  entirely when nothing needs fixing.

Keep the analytical rigor in _how you judge_ each criterion; only the _presentation_ is
compressed. Never inflate the matrix with criteria the ticket didn't state, and never print
a fabricated percentage.

## Safety & writing back

Default to **read-only**: produce the report in chat, nothing else. Only if the user
explicitly asks ("post this as a comment", "comment on the PR") may you offer to draft a
comment — and even then, show the draft and get a yes before any write call. Never echo
back tokens, credentials, or obvious secrets/PII that appear in the diff; summarize that
such content exists instead of reproducing it.

## Bundled resources

- `scripts/fetch_pr.py` — robust PR fetch + file classification (gh CLI → REST API, GHES
  aware, distinct exit codes for auth/404/rate-limit).
- `references/edge-cases.md` — the full edge-case catalog and how to handle each. Read it
  before scoring.
- `references/output-template.md` — the exact report format with a worked example.
