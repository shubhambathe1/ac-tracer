# Edge cases & how to handle them

Read this before scoring any PR. A naive "diff vs AC list" comparison is wrong in many
common situations; handling these correctly is the point of the skill. Grouped by area.

## Inputs & access

- **GitHub Enterprise Server (GHES).** Most enterprises don't use
  github.com. The API base is `https://<host>/api/v3`, not `api.github.com`, and OAuth
  scopes differ. Detect the host from the URL and pass `--host` to the fetcher. If the host
  is unreachable from this environment, say so and fall back to the attached-patch path.
- **Auth failure vs 404 vs rate-limit.** A 401/403-with-bad-creds means configure a
  credential once (`gh auth login` / env var); a 404 means wrong link or no permission on
  that repo/ticket; a 403-rate-limit means authenticate or wait. Give the matching remedy,
  never a generic "couldn't fetch."
- **Bare ticket key vs URL; PR shorthand.** Accept `PROJ-123` and `owner/repo#123` as
  readily as full URLs.
- **Wrong or swapped links** (user pasted two PRs, or a PR and an epic). Validate that one
  input resolves to a PR and the other to a Jira issue; if not, ask.

## The ticket side

- **No acceptance criteria at all.** Common. Don't invent them. Offer to proceed against
  clearly-labeled _inferred_ criteria from the description, or to help write real ACs.
- **ACs live somewhere unexpected** — a custom field, the comments, a checklist, or the
  parent story / a sub-task rather than this ticket. Search those before concluding "no ACs."
- **Gherkin / Given-When-Then.** Each scenario is one criterion; the `Then` is the
  assertion to verify. Don't treat each Given/When/Then line as a separate criterion.
- **Non-code criteria** ("PM approval", "update Confluence", "QA signs off", "demo to
  stakeholders"). Status `Out of scope (non-code)`, never `Not covered` — marking a
  sign-off step as a code gap is a false negative that erodes trust.
- **Ticket type changes the meaning of "done."** A **bug** is satisfied by a fix plus
  (ideally) a regression test proving the reported behavior no longer occurs — look for the
  test. A **spike** may have no code AC at all. A **change request** may expect a specific
  before→after behavior.
- **Vague or unmeasurable ACs** ("make it fast", "improve UX"). Flag as unmeasurable and
  say what evidence would be needed; don't pretend to score them precisely.
- **Non-English ACs.** Read and match them in their language; report in the user's language.
- **One story, several PRs.** ACs may legitimately be split across PRs. Don't mark
  everything not in _this_ diff as `Not covered` — use `Covered elsewhere (unverified)`
  where another PR plausibly handles it, and note you only saw this one.

## The PR side

- **Huge diff** (hundreds of files / thousands of lines) exceeding context. Never silently
  truncate. Use the file list + stats to map criteria → likely files, read those first, and
  state which files you did not fully inspect (lower your confidence accordingly).
- **Noise files** — lockfiles (`package-lock.json`, `pnpm-lock.yaml`), generated output,
  build artifacts, snapshots, images, minified bundles. Exclude from semantic analysis;
  note they were skipped.
- **Renames/moves** show as delete+add in some diffs. Don't double-count or assume logic
  changed when a file only moved.
- **Draft / WIP / closed-unmerged / merge-conflicted PR.** Report the state; coverage on an
  unfinished PR is provisional, not final.
- **Already-merged or force-pushed/rebased PR.** You care about the net diff against the
  base, not commit history tidiness. The fetcher returns the current diff regardless.
- **Feature-flagged or dead-code-path implementation.** Code implementing an AC may be
  present but gated off by a flag/env. Mark `Covered` but explicitly note it's behind a flag
  — behavior in production depends on flag state.
- **Reverts / partial reverts** within the PR — the net effect may undo an AC that an
  earlier commit added. Judge the net diff.
- **AC satisfied by pre-existing untouched code.** The feature may already exist; this PR
  changes something adjacent. Use `Covered elsewhere (unverified)` and flag that you'd need
  repo context beyond the diff to confirm — or re-run the fetcher with `--full-files` to pull
  the full current content of touched files and confirm directly (e.g. an existing test that
  already asserts the behavior), upgrading the status when the evidence is there.

## Verification limits (be honest)

- **You cannot run anything.** No tests executed, no runtime, no browser. For a frontend
  team especially, UI ACs ("the submit button is disabled until the form is valid",
  "shows a toast on 500") are _inferable_ from code but not _proven_. Use `Can't verify from
diff` unless a test asserts the behavior, in which case cite the test.
- **Code present ≠ correct.** A function named like the AC isn't evidence it works. Prefer
  `Partially covered`/`Can't verify` over an optimistic `Covered`.
- **Tests are your strongest signal.** Map ACs to changed tests; an AC with a matching,
  meaningful test is the most defensible `Covered`. An AC with code but no test is weaker —
  say so.

## Output & safety

- **No fabrication.** If you can't find evidence, say "no evidence in this diff," not a
  guessed file path. Never invent AC numbers the ticket doesn't have.
- **Secrets/PII in the diff.** If the diff contains tokens, keys, or personal data, do not
  reproduce them; note their presence (that itself may be a finding worth flagging).
- **Read-only unless asked.** No comments posted, nothing transitioned in Jira, unless the
  user explicitly requests it and approves the exact text first.
- **Re-runs.** PRs change after review. Treat each run as a fresh snapshot; don't rely on a
  prior run's conclusions.
