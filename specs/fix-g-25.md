# Fix G25: design advice "Switch" works, and never suggests what is out of scope

Updated 16 Dec 2026: brought up to the fix spec rules 1 to 6 (`claude/spec-rules.md`): impact
lists, builder check line after each list, old-data section, protected-folders line. One change
to A3, decided by Gian on 16 Dec: **I need help** stays on the retry question. No other piece,
step, test or acceptance line changed.

Version 1.0 APPROVED, 15 Dec 2026 16:45 SGT (Gian's standing order 15:23: "Queue all the fixes
properly"; finding sent 16:39). Queued after G24. Source: `claude/work-test-2026-12-15-findings.md`
(W15-16). Small fix.

Branch `phase-g-fix-25`, cut from the newest `origin/auto/phases-7-10` after G24 is merged.
Builder: commit this spec as `specs/fix-g-25.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G25 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net,
G10-1 to G10-17 must stay green).

## Screens and flows this touches

**Understand, design advice question card**

| Item | Mark |
|---|---|
| Advice line "You asked for X. I suggest Y ..." | changes: cites the ADV rule when one matches, instead of "(AI suggestion, no rule)" (A4) |
| Advice items that go against the request's out of scope | goes: dropped before the card (A1) |
| Switch to <suggestion> (Recommended) | changes: works on SUMMARY, AC-n and DD-n (A2); after a failure it is not offered again, and the retry question has no Recommended tag (A3, issue #180) |
| Keep <asked> | stays (reason rule only checked, A5) |
| I need help | stays, on the first question and on the A3 retry question (Gian, 16 Dec) |
| My own answer | new in the A3 retry question; typed text replaces the DD-n or sentence, AV-n recorded as switched, rule check runs again (issue #180) |
| Line "The wording could not be changed: Try Switch again, or keep your choice." | goes (replaced by the A3 line) |
| Chat line "I could not apply '<suggestion>' to DD-n: <reason>." | new (A3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Saved values**

| Item | Mark |
|---|---|
| Design decision text (DD-n) | changes when Switch succeeds (A2) |
| Advice record AV-n | stays (records "switched" as today) |
| Out-of-scope list | stays (read only, A1) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Protected folders:** no step changes `ops/` or `.claude/`.

## Saved data from older versions: what still reads it

- A request with an open design-advice question saved before G25 shows it as saved. The A3 retry
  rules apply from the next answer. Nothing is rewritten in the database.
- AV-n records saved before G25 read as today.
- Old-data pack (G12 R1) gains a row for the open-question case.

## What Gian saw (CVDA-2026-0025 File Size Validation, 16:35 to 16:36)

- Out of scope on the record: "Configuration of the 10 MB limit."
- Design advice (question card): "You asked for hardcoded limit (DD-1). I suggest configurable limit
  ... (AI suggestion, no rule)". Options: Switch to configurable limit (Recommended), Keep hardcoded
  limit, I need help.
- He chose Switch three times. Each time: "The wording could not be changed: Try Switch again, or
  keep your choice." and the same question came back with Switch still Recommended.
- Keep hardcoded limit went through at once ("Here is my understanding ... Proceed").

## Likely causes (builder confirms in code, writes the cause in the plan before changing code)

1. Switch rewords "the named criterion" (G10 A6). The advice is about **DD-1**, a decision; the
   rewording may only handle SUMMARY and AC-n.
2. Or the reworded text is refused by the out-of-scope check (G9 U3), because "configurable limit"
   matches "Configuration of the 10 MB limit". Then the advisor recommended something the
   developer had already ruled out.
3. ADV-5 (values that change, such as limits → settings or constants) should have matched, yet the
   line says "no rule". Also check whether Keep still asks for a reason (G10-5) in the card.

## What we build

| # | Piece |
|---|---|
| A1 | **Advice never goes against the request's own scope.** The advisor prompt gets the out-of-scope list: "Never suggest something the request puts out of scope." Plain code (G10 A4) also drops an item whose `suggest` matches an out-of-scope item with the G9 U3 match. Dropped items are logged as count and kind only |
| A2 | **Switch works for SUMMARY, AC-n and DD-n.** Whatever the cause found above, Switch on a decision updates that decision's text, records AV-n "switched" and runs the rule check again (G10 G10-4 behaviour) |
| A3 | **No loop.** When a Switch cannot be applied, the chat says why in plain words, from constants: "I could not apply 'configurable limit' to DD-1: <reason>." The question comes back once with **no Recommended option** (G13 L2 pattern) and the options Keep <asked>, My own answer and I need help. A second failure on the same item is not offered again |
| A4 | **ADV rule citing.** When an ADV rule's condition matches (ADV-5 for a hardcoded limit), the line cites it instead of "(AI suggestion, no rule)". If ADV-5 says "settings or constants", a module constant counts as following it; the advisor must not push "configurable at runtime" over a constant without saying so in the trade-off |
| A5 | **Keep reason (check and report).** If Keep in the question card no longer asks for the 10+ character reason (G10-5), report it in the plan; do not change it in G25 unless G10-5 is red |

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G25-1 | Given out of scope "Configuration of the 10 MB limit" and fake advice "hardcoded limit -> configurable limit", the advice is dropped and no question is shown |
| G25-2 | Given advice about DD-1 with no scope clash, Switch updates DD-1, records AV-1 switched and the rule check runs again |
| G25-3 | Given a Switch that fails, the chat shows the A3 line, the question has no Recommended option, and a second failure does not offer Switch again |
| G25-4 | Given a hardcoded limit and ADV-5 in the rulebook, the line cites ADV-5 |
| G25-5 | The plan states the cause of the Switch failure before the A2 code change |
| G25-6 | Full pytest green; G10 tests green; G12 safety net green |

## Answers from Gian (issue #180, 19 Dec 2026)

- **Q1 (A1 match), option A:** drop an advice item when every content word of its suggestion, compared
  by 6-letter stem, is found in one out-of-scope line. This replaces the exact G9 U3 subset match for A1.
- **Q2 (A3 retry question), option A:** the retry question offers Keep, My own answer and I need help
  only. Switch is not offered again after a failure (not even once, and never Recommended).
- **My own answer, option A:** the typed text replaces the text of DD-n (or the named sentence), records
  AV-n as switched with the typed text, and the rule check runs again as for Switch.

## Work-test line for Gian (after merge)

New request with a hardcoded limit and "configuration of the limit" out of scope: no design advice
about making it configurable. Without that out-of-scope line: Switch works on the first try.
