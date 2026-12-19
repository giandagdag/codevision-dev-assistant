# Plan: Fix G25 (design advice Switch works, never suggests what is out of scope)

Spec: `specs/fix-g-25.md`. Branch `phase-g-fix-25`, PR into `auto/phases-7-10`. Commit subjects "G25 step N".
No step changes `ops/` or `.claude/`. Stage files by name.

## Checks done before any code (spec step-1 checks)

**Screen list vs code.** Every listed item exists: the advice line (`advice_line`, `AI_TAG` in
`src/agents/da_understand_advice.py`), the Switch (recommended) and Keep options
(`_advice_question`, `src/agents/da_question_popup.py:122`), "I need help" (added after, G13 Q4),
`SWITCH_FAILED` (`da_understand_advice.py:39`, used at `da_understand_answers.py:212` and
`da_understand_flow.py:1110`). "My own answer" is not on the advice question today: it is new, as the
spec says. Nothing unlisted found.
**Saved values.** DD-n is `record.decisions[n-1].choice`; AV-n is `record.advice_notes`; out of scope is
`record.out_of_scope`. All exist.

**A5 check (report only).** Keep in the popup is `Option(..., needs_reason=True)` and
`keep_advice` still refuses under `KEEP_MIN_CHARS` = 10 (`da_understand_flow.py:1136`). Test
`test_g10_5_keep_needs_ten_characters...` and `test_keep_needs_a_reason_then_keeps...` cover it. No change.

## Cause of the Switch failure (G25-5, written before the A2 code change)

Two code paths run Switch: the popup path `_apply_advice` (`da_understand_answers.py:348`, the real one
since G13 Q3) and the old chat path `_switch_advice` (`da_understand_flow.py:1086`). Both call
`new_wording` (`da_advice_reword.py:42`) and then `rules.with_wording`. The line "The wording could not
be changed" is said only when `new_wording` returns "" (or `with_wording` raises). Reading the code:
- DD-n IS handled by `field_text` and `with_wording`. Likely cause 1 in the spec (only SUMMARY and AC-n)
  is **not** the cause.
- `new_wording` returns "" when the AI wording equals the old text, or when the AI gives no wording and
  the plain fallback `_swap` finds nothing to replace. `_swap` replaces the advisor's `asked` phrase
  ("hardcoded limit") inside the decision's choice text. A decision choice is the developer's own
  words (for example "Use a fixed 10 MB limit"); the advisor's `asked` is a paraphrase that is not in
  that text, so the swap changes nothing, `new_wording` gives "", and every Switch fails the same way.
  This matches what Gian saw (three tries, same line, same question back).
- Likely cause 2 (out-of-scope check refuses the new text) is **not** the cause of the failure line:
  the G9 U3 match (`plain_conflicts`) needs every word of the out-of-scope item inside the text, and
  "configurable limit" lacks "configuration". It IS the cause that the advice was offered at all (A1:
  the advisor never saw `record.out_of_scope`; `texts_of` does not include it).
- Cause 3: ADV-5's `when` is free text, so plain code never matches it (`da_advisor_rules.py` docstring);
  only the AI could cite it, and it answered "none". Hence "(AI suggestion, no rule)".
Not provable against the real AI at home; the red test in step 3 shows the fake-AI form of the cause.

## Answers from Gian (issue #180, 19 Dec 2026): all three option A, recorded in the spec
- Q1 A1 match: stemmed (6 letters); every content word of the suggestion is in one out-of-scope line.
- Q2 A3 retry question: options Keep, My own answer, I need help only. Switch is not offered again.
- My own answer: typed text replaces DD-n (or the named sentence), AV-n recorded as switched with the
  typed text, rule check runs again as for Switch.
No step waits on #180 any more.
- Real-AI cause: Gian can check the work log for "Advice reword: the AI call failed" or "could not be
  read" (also paths that make `new_wording` return ""); not needed to build.

## Steps

0. **Current phase line** in `CLAUDE.md`: G25 in progress, G24 merged (PR number from the log), keep at
   most 2 merged lines. Proof: `pytest tests/test_da_claude_md*.py` (size budget test), if present.

1. **A1: advice never goes against the request's scope.** (matcher answered, #180 Q1 A)
   Callers of `final_advice` (`da_advisor_rules.py:169`, where the scope drop now runs):
   `da_understand_advice.py:95` (no change) and `tests/test_da_advisor_rules.py:128` (test_g10_10: its
   record has no out-of-scope lines, so it stays green; the run proves it). Proof also runs
   `tests/test_da_advice_buttons.py tests/test_da_g13_advice_popup.py tests/test_da_understand_flow.py`.
   Step 0 proof is `tests/ops/test_ops_status.py` (the 6,000 byte test). SUMMARY and AC-n Switch can
   still fail when `asked` is not in the text: A3 (step 4) covers that, noted for Gian in #180.
   Callers: `build_prompt` (`da_advisor_agent.py:38`) called by `run_advisor` only, and tests in
   `tests/test_da_advisor_agent*.py` (no change needed: new placeholder is filled the same way).
   `keep_real_advice` (`da_advisor_rules.py:141`) called by `final_advice` only; tests call it with
   the same signature, which I keep.
   - `src/data/da_advisor_prompt.md`: new section "Out of scope for this request" with `{{out_of_scope}}`
     and the line "Never suggest something the request puts out of scope."
   - `build_prompt`: fill `out_of_scope` from `record.out_of_scope` ("(none)" when empty).
   - The out-of-scope lines are filled into the prompt last, with the request text (a typed
     `{{request}}` stays text); marker test like `test_da_approach_agent.py:80`. Stop words reuse
     `_EVIDENCE_FILLER` (`da_rule_conflicts.py:390`).
   - The drop runs in `final_advice` on every item, rule-backed ones too (not only in `keep_real_advice`).
   - New check function used by `final_advice`: drop reason "out of scope" when the suggestion's content words are all among
     the words of one out-of-scope line, compared by stem (first 6 letters, so configurable and
     configuration match; stop words dropped). The plain G9 U3 subset match (`_bag`) is reused as the
     idea but with stems, because the exact-word match would not catch this case. Logged as count and
     kind only (existing log line).
   - Tests (new file `tests/test_da_g25_scope.py`): G25-1 (out of scope "Configuration of the 10 MB
     limit", advice "hardcoded limit -> configurable limit" is dropped, no question shown); advice
     that has no clash stays; the prompt holds the out-of-scope line.
   Proof: `pytest tests/test_da_g25_scope.py tests/test_da_advisor*.py`, ruff.

2. **A4: cite the ADV rule.**
   Callers: `keep_real_advice` sets `rule` to `cited` or `none` (same function as step 1);
   `advice_line` already prints `(Rule ADV-n)` when `rule != "none"` (no change).
   - Prompt: "Cite the rule's ID whenever its condition fits the request. Use none only when no listed
     rule fits." and "If a rule says settings or constants, a module constant follows it: do not push
     'configurable at runtime' over a constant without saying so in the trade-off."
   - `keep_real_advice`: an item with rule none whose `asked` shares a stem with the examples after
     "such as" in a free-text rule's `when` (ADV-5: paths, limits, names) AND whose `suggest` shares a
     stem with the rule's own `suggest` (ADV-5: settings, constants; "configurable" counts through the
     stem "config") is cited as that rule. A names item with an unrelated suggestion stays none. Rules in
     the fixed form keep their own matcher. shortcut comment: examples only, upgrade when a rule needs more.
   - Tests: G25-4 (hardcoded limit, seed rulebook with ADV-5 gives "(Rule ADV-5)"); an unrelated item
     stays "none".
   Proof: same test file, `pytest tests/test_da_advisor*.py`.

3. **A2: Switch works on SUMMARY, AC-n and DD-n.**
   Callers of `new_wording`: `da_understand_answers.py:358`, `da_understand_flow.py:1097`; tests
   `test_da_advice_buttons.py`, `test_da_g13_advice_popup.py` (both use SUMMARY and still must pass).
   Red first: a test with decision DD-1 "Use a fixed 10 MB limit", item about DD-1 asked "hardcoded limit"
   suggest "configurable limit", fake reword returns "" (fake script). Run it, paste the failure here
   (expected: SWITCH_FAILED shown, DD-1 unchanged).
   Fix in `new_wording`: when the plain swap changes nothing and the place is a decision (DD-n), the new
   choice is "<suggestion> (was: <old choice>)" cut to the limit, so details such as "10 MB" are kept.
   Other empty-return paths (call failed, unreadable reply) stay failures and go to step 4.
   Proof: `pytest tests/test_da_g25_switch.py tests/test_da_advice_buttons.py tests/test_da_g13_advice_popup.py`. SUMMARY and AC-n are not changed by this (no safe replacement of a whole
   sentence). Then both paths work: DD-1 updated, AV-1 "switched" recorded, rule check runs again (popup
   path: `_check_rules` after `_apply_advice`; chat path: already in `_switch_advice`).
   Tests: G25-2 on both paths. Existing Switch tests stay green.

4. **A3: no loop** (next run; #180 Q2 answered: Keep, My own answer, I need help; no Switch on retry). Test G25-3 and its proof command live in this step.
   Callers: `UnderstandSession` `da_request_record_models.py:268`, `da_question_popup.py:122`,
   `da_understand_advice.py:66`, `da_understand_answers.py:208`, `da_understand_flow.py:1041/1072/1143`. On a failed Switch: chat line from constants "I could not apply
   '<suggestion>' to <place>: <reason>." replacing `SWITCH_FAILED`; the question comes back once with no
   Recommended option and options Keep, My own answer, I need help; a second failure on the same item
   is not offered again. Needs a failure count on the session (saved value; old sessions default to 0).
   Callers to check then: `SWITCH_FAILED` in the two flows, `tests/test_da_g10_label_scan.py:27`,
   `test_da_advice_buttons.py:90`, `test_da_g13_advice_popup.py:67`, `_advice_question`, `groups`/`open_advice`.
5. **Old-data row, regression, docs** (next run): G12 R1 old-data pack row for an open question saved
   before G25; G25-3 test; G25-6 full pytest in 5 batches, G10 and G12 green; ruff; smoke check.

## Run limits
At most 3 steps per run: this run builds steps 1 to 3; then `chief_tick next` for step 4.
Z1 baseline (5 batches) is run before step 1 and written below.

## Z1 baseline
No baseline was run on the bare `auto/phases-7-10` before step 1 (a full run takes about 1 hour). The
full run after step 5 below has no failures, so there is nothing to separate from an older red test.

## Code review round 1 (19 Dec 2026)
Must fix done: baseline note above; G25-2 on both paths (`tests/test_da_g25_switch.py`, DD-1, AV note,
rule check ran again). Step 0 done (CLAUDE.md Current phase). Red-first output for step 3 was not
pasted: the cause test `test_g25_2_a_decision_that_does_not_hold_the_asked_phrase_still_switches`
was written with the fix in one commit; the cause is in the section above. Not done, on purpose:
the failure line always gives the same reason (the three failure paths cannot be told apart by the
caller; a constant per kind is parked); the old chat Switch path (`_switch_advice`, only for old
button-style sessions) shows the same line and has no retry count; the popup is the real path.

## Results after step 5 (19 Dec 2026)
Step 4 built (retry question without Switch, My own answer, chat line from constants, session field
`advice_failed`). Step 5 built (`tests/test_da_g25_old_data.py`). Full pytest in batches:
- `tests/ops`: 687 passed. `test_da_a*`: 867 passed, 1 skipped.
- `test_da_[b-f]*`: 1036 passed, 2 xpassed. `test_da_[g-q]*` split in `[g-l]` (790 passed) and
  `[m-q]` (147 passed). `test_da_[r-z]*`: 1703 passed.
- Rest of batch 5 (pytest refuses the `[!d]` glob; listed by file): `test_db_tbl_*` 120 passed.
- ruff: all checks passed. Smoke check: passed.
G10 and G12 tests are inside these batches and green. G25-3 is in `tests/test_da_g25_retry.py`.
