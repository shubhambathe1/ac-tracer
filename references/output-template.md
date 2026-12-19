# Output template

The report is read in a terminal first, pasted into a PR comment second. A developer should
answer two questions in five seconds: _am I done?_ and _if not, what do I fix?_ Optimize for
glanceability with glyphs, bars, alignment, grouping, and whitespace — NOT prose, and not
ANSI color codes (they won't render from skill output; the status emoji carry the color).

Hard rules:

- **Always put a space between a glyph and an adjacent number** — write `✅ 4   🟡 0`, never
  `✅4 🟡0`. Emoji are wide, so a glued digit reads as cramped/merged in a terminal. Separate
  the count pairs with three spaces.
- **Pure-ASCII left grid, emoji on the right.** Terminal emoji are not all the same width
  (`✅` vs `⏭️`), so anything to the RIGHT of a glyph drifts out of alignment. Keep every aligned
  column (id, layer, title, test mark) as plain ASCII and place the status glyph LAST on the
  line. Never put an aligned column after an emoji.
- **Hard-cap the criterion title at ~34 chars and never wrap.** Rephrase or truncate to fit
  one line — no continuation lines, no inner header row inside the criteria list.
- **No multi-sentence evidence in the criteria list.** Each row is a short title + a `✓`
  (tested) / `X` (no test) / `-` (n/a) mark + the status glyph. Spend words only in GAPS.
- **Lead with the Shape strip and SCORE.** No separate multi-line "Verdict" paragraph.
- **GAPS are the focus** — only 🟡 Partial and ❌ Not covered appear there, as cards with a
  concrete 1–3 line action. If none: a loud "NO GAPS" banner.
- **The dashboard is the ENTIRE report.** Nothing before the top banner, nothing after the
  BOTTOM LINE box — no intro sentence, no closing "Key points" / "Summary" / "what this PR
  does" paragraph. The last characters you output are the BOTTOM LINE box's final line. If
  you want to state what the PR does, it goes inside BOTTOM LINE (≤2 lines) and nowhere else.
- **Each DETAILS bullet appears at most ONCE.** Cap Notes at ~4 distinct bullets and
  Verify-in-QA at ~4. Never repeat, restate, or rephrase a point you have already written —
  if you catch yourself writing a near-duplicate bullet, drop it. Deduplicate before output.
- **Keep every line within ~69 columns** so it never wraps in a terminal or PR comment. Wrap
  the whole report in a ` ``` ` fence when posting to GitHub so the alignment holds.
- Use light rules (`─`) and the banner glyphs below; avoid full `┌┬┐` grid tables.

Produce exactly this structure (keep glyphs/alignment; fill the brackets):

```
┌───────────────────────────────────────────────────────────────────┐
│  AC TRACEABILITY  ·  <TICKET> ⇔ PR #<n>  ·  <repo>                │
└───────────────────────────────────────────────────────────────────┘
 Scope: <Frontend/Backend/Full-stack> PR    Ticket: <status>    PR: <state>

 Shape   <one glyph per criterion, ticket order>     <covered>/<in-layer total> <layer> · <d> deferred<· g gap(s)>

 ┌─ SCORE ──────────────────────────────────────────────────────────
 │ <layer> coverage  <bar>  <covered>/<in-layer total>   ✅ <c>   🟡 <p>   ❌ <n>   🔍 <u>
 │ Other layers      ⏭️ <d> deferred → <where><,  ⚪ v out-of-scope if any>
 │ Confidence        <High/Med/Low> · <terse why>
 └──────────────────────────────────────────────────────────────────

── ⚠️ GAPS TO FIX (<count>) ─────────────────────────────────────────
  <ACx>  <one-line gap title>
         → <file + concrete action, 1–3 short lines>
         ( ...or, when zero gaps: )
── ✓ NO GAPS — READY FOR REVIEW ────────────────────────────────────

── CRITERIA ──────────────────────────────────── test · status ──
  <id>  [<Lyr>]  <short title ≤34 chars>             <✓|X|->  <glyph> <◀ GAP?>
  ...                                            (- for deferred / out-of-scope )

▾ DETAILS (skip if not fixing anything)
  Verify in QA: <can't-verify / visual items, terse>
  Notes:  <one "Notes:" header only — then one "·" bullet per point below it;
          never repeat the "Notes:" label>
    · <point>
    · <point>
  ⚠ <any flag like PR/ticket mismatch, on its own marked line>
  Source: Jira <how> · PR <how> · scope from <source>

── BOTTOM LINE ─────────────────────────────────────────────────────
  <2 lines max: where it stands + the single next action.>
```

Nothing is output after the BOTTOM LINE box — its final line is the last thing rendered. (Do
not print this instruction or any "END OF REPORT" marker; it is guidance, not part of the
report.)

## Visual components

- **Shape strip** — one status glyph per criterion in ticket order, e.g.
  `✅ ✅ ✅ ✅ ⏭️ ✅ ✅ ✅ ⏭️`. The at-a-glance signal; place it high. Its summary count uses the
  **same in-layer denominator as SCORE** (covered ÷ in-layer total), never the all-criteria
  total, so the two never disagree. Show deferred separately, e.g. `4/4 FE · 3 deferred`.
- **Coverage bar** — 20 cells, `█` × round(20 × covered/in-layer-total), `░` for the rest.
  5/5 → `████████████████████`. A signal, not a percentage — never print "100%".
- **Test mark** — `✓` tested, `X` no test, `-` n/a (deferred / out-of-scope).
- **Status glyph** — last item on each criteria row (see ASCII-left rule).
- **GAP pointer** — append `◀ GAP` after the glyph on each 🟡/❌ row.

## Status glyphs (use exactly)

- ✅ Covered · 🟡 Partial · ❌ Not covered · 🔍 Can't verify · ↗️ Covered elsewhere
- ⏭️ Deferred (other layer) · ⚪ Out of scope (non-code) · ⏮️ Descoped (per PR)

## Sizing rules

- Only 🟡/❌ become GAPS cards. 🔍 → "Verify in QA" under DETAILS. ⏭️/⚪/⏮️ never gap.
- A covered-but-untested item (✅ with X) is NOT a gap; note it under DETAILS if it matters.
- CRITERIA stays in ticket order, one line each, so numbering is scannable; the Shape strip
  and GAPS surface what needs attention and `◀ GAP` marks those rows.
- Zero gaps → the NO GAPS banner replaces the GAPS block; DETAILS may still hold QA notes.
- DETAILS is terse bullets; a developer with nothing to fix can ignore it entirely.
