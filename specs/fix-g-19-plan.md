# Fix G19 plan: a plan is never thrown away over a list that is too long

Spec: `specs/fix-g-19.md`. Branch `phase-g-fix-19`, cut from `origin/auto/phases-7-10` at 881c479
(G18 merged, PR #153). G13 Part 0 (Z1 to Z5) applies word for word.

## What I found in the code (cause, confirmed)

- `da_approach_cut.cut_reply` cuts text only. List limits come from `Field(max_length=...)` in
  `da_approach_models.py` (`REUSE_COUNT_LIMIT` 3, `FILE_COUNT_LIMIT` 12, `NEEDS_PEOPLE_LIMIT` 5,
  `REUSE_DECISION_LIMIT` 10, `DESIGN_CHOICE_LIMIT` 3, `LIBRARY_COUNT_LIMIT` 12, options 2 to 3).
- `da_approach_reasons._FIELDS` has no `reuses`, `component`, `component_reason`, `hit_id`, `labels`,
  `changes_criteria`, `full_text`; the fallback is "a field". The same sentences are the retry note
  (`retry_note` in `da_approach_agent.py`), and `_plain_message` never says the limit.
- The prompt (`src/data/da_approach_prompt.md`) states no list limits.
- The app's hit check (`da_approach_checks.py:177`) already names a made-up hit number (L4): no change.
- The audit for a good plan is written in three places: `_version_details` in `da_approach_flow.py`
  (proposed, settled and changed, lines 284, 877, 979), and two own dicts: `approach_refined` in
  `da_refine_approach.py:112` and `approach_revised` in `da_refine_revision.py:187` (plan review
  Must fix 1). All three get `reuses_trimmed` through one helper `trimmed_audit(plan)` in
  `da_approach_cut.py` (returns `{}` when nothing was trimmed).

## Design (small)

- New app-set field `ApproachReply.reuses_trimmed: dict[str, list[int]]` (file path -> numbers cut
  for the cap), default empty. Like `full_text`, `cut_reply` first removes any value the AI sent and
  fills it itself. Old saved plans load unchanged (default). `_previous_section` excludes it so the
  AI never sees it. Chosen over a new return value because `parse_reply` and its tests keep their
  signature.
- `cut_reply` calls two new helpers in `da_approach_cut.py`: `_drop_repeats(data)` first (so the
  `purpose_N` / `need_reason_N` keys in `full_text` still match the final list positions), then
  `_clean_reuses(data)` after the per-file copy. Both leave anything that is not the expected shape
  untouched for the shape check.
- Repeat keys: libraries = name casefolded; reuse_decisions = (hit_id, decision); needs_people = path;
  files = (path, action). First wins, order kept. Non-list or non-dict items are left alone.
- `reuses` rule: keep `int` (not `bool`) and whole floats (`1.0` becomes `1`); drop everything else
  (strings such as "2" and "x", true/false, 1.5); drop repeats; keep the first
  `REUSE_COUNT_LIMIT`; record the ones cut for the cap. Numbers not in Discover are kept (L4).
- The sentence prefix "The reply has the wrong shape: " stays (`da_problem_kinds.problem_kind` sorts
  by it); tests G19-6 and G19-7 check the spec sentence appears inside the message. "Too long list"
  is told from "too long text" by the Pydantic error type `too_long` (not `string_too_long`) with
  `ctx["max_length"]`, not by message text.
- `reuses_trimmed` keys are the AI's raw paths (cleaning runs before `normalise_reply_paths`); the
  audit shows what the AI sent. A `reuses` that is not a list (null, "1,2") is still refused by the
  shape check, now with plain words; noted in the parked items (L8 section) as a known edge.
- The new prompt line says the policy limits above (code files soft limit, design choices per
  proposal) are the ones to aim for and the new numbers are hard stops.
- Messages: `_FIELDS` gets every field name of the reply models; fallback "a field" becomes "an
  unknown entry" (the AI's extra field names are not in the model). A too-long list reads "has more
  than N entries" using `ctx["max_length"]` from Pydantic; other messages unchanged. Wording of the
  seven spec words (L5) is used exactly.
- Prompt: new `{{list_limits}}` placeholder inside the Rules list, filled in `build_prompt` from the
  constants by a function `list_limits_text()` placed next to the constants' user (`da_approach_agent.py`).

## Touch list (Z3)

| Step | Files changed |
|---|---|
| 1 | `CLAUDE.md` (current phase line only, stays under 6,000 bytes), `specs/fix-g-19-plan.md`, new `tests/test_da_approach_g19_characterisation.py` |
| 2 | `src/agents/da_approach_reasons.py`, `tests/test_da_approach_g19_messages.py` (new) |
| 3 | `src/agents/da_approach_cut.py`, `src/pydantic_classes/da_approach_models.py` (one field), `src/agents/da_approach_agent.py` (`_previous_section` skip), `src/agents/da_approach_flow.py` (`_version_details`), `src/agents/da_refine_approach.py` and `src/agents/da_refine_revision.py` (one audit line each), `tests/test_da_approach_g19_lists.py` (new) |
| 4 | `src/data/da_approach_prompt.md`, `src/agents/da_approach_agent.py` (`build_prompt`, new `list_limits_text`), `src/pydantic_classes/da_approach_models.py` (named constants `OPTION_COUNT_MIN = 2`, `OPTION_COUNT_MAX = 3`, used by `DesignChoice`, so G19-8 can compare), `tests/test_da_approach_g19_prompt.py` (new) |
| 5 | `tests/test_da_approach_g19_flow.py` (new, scripted fake reply end to end). Source only if the test shows a gap |
| 6 | `specs/parked-items.md` (L8 rows, read-only survey), the plan |
| 7 | `docs/build-work-test.md` (the G19 work-test lines), plan results, code review fixes |

Any other file needs one line of reason here first. No renames, no tidy-ups.

## Steps

1. **Housekeeping, Z1 baseline, Z2 characterisation.** Update "Current phase" in CLAUDE.md to G19.
   Run the five Z1 batches on the untouched branch and write the counts under Results (red before
   any G19 code = stop, `needs-gian`). Write characterisation tests that pass on today's code:
   `cut_reply` (text cut, `full_text`, options become labels, AI `labels` removed, input not mutated,
   non-dict returned as is), `parse_reply` (good plan, not JSON, over-long text accepted, 4 reuses
   refused with today's words), `plain_shape_problems` (today's sentences for options, files list,
   missing summary). Where a test pins today's "A field" or "has too many entries" wording it is
   marked `# G19 changes this on purpose (L5)`. The "4 reuses refused" test is marked
   `# G19 changes this on purpose (L1, G19-1/G19-2)` and is changed in step 3, not step 2.
2. **L5/L6 messages.** `_FIELDS` complete, "has more than N entries" with the limit, fallback words.
   Tests G19-6 (13 files, plan refused, retry note says the same), G19-7 (parametrised over the
   fields of `ApproachReply`, `PlannedFile`, `NeedsPerson`, `ReuseDecision`, `DesignChoice`), and the
   limit text for each list. Characterisation tests pinned as changed on purpose are updated in this
   step, naming spec lines L5 and G19-11.
3. **L1/L2/L3/L4 cleaning and audit.** `_drop_repeats`, `_clean_reuses`, `reuses_trimmed` field,
   audit details. Tests G19-1 to G19-5, G19-3 (hit 9 still named by the existing check, no shape
   error), reuses not a list is untouched, mutation of the input never happens, `full_text` keys still
   line up after a repeat file is dropped, `reuses_trimmed` is saved in the audit for the proposal, and `trimmed_audit` is used by the refine and revision audit lines (a test per lane, or a unit test of the helper plus a grep-style test that all three audit sites call it),
   `_previous_section` does not leak it.
4. **L7 prompt limits.** `{{list_limits}}` in the Rules list from the constants. Test G19-8: parse the
   rendered prompt and compare each number with its constant; a test that fails if a constant
   changes and the prompt does not follow.
5. **G19-9 end to end.** Scripted fake reply with 5 `reuses` on file 1 and 3 hits through
   `start_approach`: reaches review (or choices); no "couldn't make a plan"; audit has
   `reuses_trimmed`. Same reply with `[1, 9]` (hit 9 made up): first call is refused with the hit-9
   sentence and the retry note carries it (G19-3 at flow level).
6. **L8 survey, read-only.** Read the places where a model reply is validated with list limits:
   Understand (`da_understand_agent`, `da_understand_checks`), the Tester test plan
   (`TestPlanReply.cases` max 30, `da_tester_agent`), Refine (`da_refine_checks`), Enhance
   (`da_enhance_agent`), plus Discover (`da_discover_agent`) and Build as extras. For each: does a
   too-long or repeated list reject the whole reply? One row per place in `specs/parked-items.md`
   (G19-10), with what was found. No code change outside Approach.
7. **Proof and code review.** Five batches, ruff, smoke check; G19-11 list; work-test lines in
   `docs/build-work-test.md`; code review (max 3 rounds) with the Z5 question word for word:
   "Does this change the behaviour of anything this spec does not name?" (any yes is a Must fix).

Z4: after steps 2 to 5 the five batches run again (counts under Results). A step that turns an old
test red is fixed or undone in the same step; an old test is edited only where this spec changes that
exact behaviour (L5 wording), and the plan names the spec line.

Runs are limited to 3 steps each: this run builds steps 1 to 3 at most, then sets the next text.

## Open questions

None. (Unknown AI field names keep their rejection; only the wording "a field" changes.)

## Results

**Step 1, Z1 baseline on the untouched branch (14 Dec, laptop, before any G19 code):**

| Batch | Pass | Fail | Skip / xpass |
|---|---|---|---|
| 1 `tests/ops` | 687 | 0 | 0 |
| 2 `test_da_a*` | 867 | 0 | 1 skip |
| 3 `test_da_[b-f]*` | 1036 | 0 | 2 xpass |
| 4 `test_da_[g-q]*` | 988 | 0 | 0 |
| 5 `test_da_[r-z]*` plus `test_db_tbl_da_*` (the other glob parts match no file; pytest refuses `[!d]` in a path) | 1823 | 0 | 0 |

**Steps 2 and 3, Z4 (one full run after step 3, covering both; step 2 alone ran the 118 approach and
rejected-reply tests, green. This is a deviation from "after every step" to save about 65 minutes):**

| Batch | Pass | Fail | Skip / xpass |
|---|---|---|---|
| 1 `tests/ops` | 687 | 0 | 0 |
| 2 `test_da_a*` | 913 | 1 | 1 skip. The failure is `test_g1_8_capability_map_pictures` (the P46 watch item): it passed alone in 42 s straight after. Issue #155 opened as the watch row asks |
| 3 `test_da_[b-f]*` | 1036 | 0 | 2 xpass |
| 4 `test_da_[g-q]*` | 988 | 0 | 0 |
| 5 `test_da_[r-z]*` plus `test_db_tbl_da_*` | 1823 | 0 | 0 |

New tests: 9 characterisation, 24 messages (G19-6, G19-7), 14 lists (G19-1 to G19-5, audit in the
three places). Ruff: All checks passed. Changed on purpose: the "4 reuses refused" characterisation
test (L1, G19-1/G19-2, step 3) and the two wording tests (L5, step 2).

**Step 5 (15 Dec):** `tests/test_da_approach_g19_flow.py`, 2 passed, no source change needed. The scripted
Discover of the fake provider already has a hit 9, so the made-up hit in the G19-3 flow test is 99 (the spec's
"hit 9" is only an example). Z4 batches for steps 4 and 5 run once before code review (step 7).

**Step 7 proof, final run (15 Dec, after steps 4 to 6, before code review):**

| Batch | Pass | Fail | Skip / xpass |
|---|---|---|---|
| 1 `tests/ops` | 687 | 0 | 0 |
| 2 `test_da_a*` | 925 | 0 | 1 skip |
| 3 `test_da_[b-f]*` | 1036 | 0 | 2 xpass |
| 4 `test_da_[g-q]*` | 988 | 0 | 0 |
| 5 `test_da_[r-z]*` plus `test_db_tbl_da_*` | 1823 | 0 | 0 |

Ruff: All checks passed. Smoke check: passed (42 lines). Step 6 survey: rows G19-a to G19-f in
`specs/parked-items.md` (no source change). Work-test lines: `docs/build-work-test.md`. G19-11: the
characterisation tests pass, with the changes named under steps 2 and 3.

Step 1 characterisation: `tests/test_da_approach_g19_characterisation.py`, 9 passed on today's code
(it pins the exact "A field of file 1 has too many entries." sentence, which confirms the cause).
