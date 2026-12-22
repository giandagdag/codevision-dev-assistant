# Fix G33 plan: read AI replies that think out loud before the JSON

Spec: `specs/fix-g-33.md`. Branch `phase-g-fix-33` (push to `origin phase-g-fix-33`). PR into `auto/phases-7-10`.
Max 3 steps per run; the run stops after step 3 and sets the Next line.

## Design (short)
- `da_reply_reader.py` gets `reply_candidates(text)` (R1) and `pick_json(text, check=None, step="", request_id="")` (R2 + R5).
  `pick_json` returns the parsed data of the first candidate that parses and for which `check(data)` does not raise
  `ValidationError` (no `check` = first candidate that parses). If none passes it returns the data to report on:
  the last-object candidate (candidate 3) if it parsed, else the first candidate that parsed (today's shape message,
  how I read R2 with Z1 to Z5), else the `NOT_JSON` marker. Callers keep their own `model_validate` and problem text,
  so messages and retry notes stay word for word.
- `NOT_JSON` marker: `da_approach_agent.NOT_JSON` stays (re-exported from the reader), Understand's `_NOT_JSON` too.
- Circular import: `da_reply_reader` imports `strip_think_block` from `da_understand_agent`. So `da_understand_agent`
  imports `da_reply_reader` lazily inside `parse_reply`. Other agents import it at the top.
- Candidates 3 and 4 are top-level objects only: scan from the left; a balanced `{...}` that parses as a dict is
  recorded and the scan jumps past it; a balanced slice that is not a dict is jumped past too (nothing inside it is
  top-level); an unbalanced `{` ends the scan (cut-off reply keeps today's "not valid JSON", T4).
  `read_json_object` additionally keeps its old first-to-last scan as a last safety net, so nothing that parsed before
  stops parsing (comment says so).
- `load_json(text, check=None)` (Approach; used by Tester, Tester review, Refine, Enhance, Build) calls `pick_json`.
  The Tester's `_parse_plan` and `_parse_case` pass a `check` that runs their model validation (R2: Tester shape check).
- Round-2 review items (applied, not re-reviewed): `load_json(text, check=None, step="", request_id="")` passes step
  and request ID on to `pick_json` (Approach passes `context.record.request_id`, step "approach"; the Tester passes
  `record.request_id`, steps "tester plan" and "tester case"); each strict reader passes its own check
  (`ApproachReply` after `cut_reply`, `InterpreterReply`, `DiscoveryReply`, the Tester check runs
  `_split_not_covered` first, then `TestPlanReply`/`TestCaseDraftReply`); T7 covers Approach and the Tester; the
  assumptions check needs the `assumptions` key; one characterisation case for Discover's new whole-reply try. Open
  reading for Gian (PR body): when nothing passes and no candidate 3 exists, I report today's shape message from the
  first parsed candidate (Z1 to Z5) instead of "not valid JSON".
- Understand assumptions check: a dict whose `assumptions` items all validate as `AssumedCase`.
- R4 not applied when the text holds `<<<<<<< FIND` (edit-block replies unchanged, also for `parse_edit_blocks`).
- Log line (R5): `logger.info("%s: request %s: read the JSON after %d characters of other text", step, id, n)`.
  No reply text.

## Steps
1. **CLAUDE.md "Current phase"** updated (G33 in progress; A16 in progress stays one line; keep at most the 2 newest
   merged fixes: G29, G28). Then **characterisation tests first** (`tests/test_da_g33_characterise.py`): for Understand
   `parse_reply`, `ask_assumptions`, Approach `load_json` and `parse_reply`, Discover `parse_reply`, `read_json_object`,
   `clean_code_reply`: plain JSON, fenced JSON, `<think>` block, closing tag with no opening tag, cut-off reply, plus a
   two-object reply for `read_json_object` (records today's first-object result so R3 is a visible, deliberate change;
   its callers listed in step 2 are checked against it). They pass on today's code, no source change.
   Commit "G33 step 1", push.
2. **Shared reader** in `da_reply_reader.py`: `reply_candidates`, `pick_json`, R3 `read_json_object` change, plus
   `tests/test_da_reply_candidates.py` (R1 order, duplicates, non-objects, braces in strings, T2 last-first, T5, T7).
   Callers of `read_json_object`, all change behaviour only for multi-object replies (R3), covered by step 1 fixtures
   and their own existing tests: `da_advice_reword.py:60`, `da_admin_tagger.py:102`, `da_advisor_agent.py:73`,
   `da_capability_suggest.py:61,141,168`, `da_gap_answer.py:43`, `da_rule_check_agent.py:79`,
   `da_rule_impact_ai.py:67`, `da_safety_check.py:97`. If one existing test shows a caller relies on the first
   object: stop and write it here. Red first: new tests fail before the code exists. Commit, push.
3. **Wire the strict readers** (R2, R5). Callers/edits: Understand `parse_reply` (`da_understand_agent.py:158` loop
   calls it; its `_load_json` becomes unused and is removed); `da_understand_assume.py:48`; Approach `parse_reply`
   (`da_approach_agent.py:399`) and `load_json(text, check=None)` whose callers keep the one-argument call:
   `da_build_agent.py:508`, `da_enhance_agent.py:241,314`, `da_refine_agent.py:193,289`,
   `da_tester_review_agent.py:126` (no change needed, same function), `da_tester_agent.py:238,252` (pass `check`);
   Discover `parse_reply` (new optional `request_id=""`; caller in `da_discover_agent.py` ~line 140 passes
   `record.request_id`; tests calling it with two arguments stay valid). Tests T1, T2, T4, T7 per reader including the
   Tester plan. Red first: GLM-style reply test fails on today's code (pasted in Evidence). Commit, push.
4. **Build code reply** (R4): `clean_code_reply` takes the last fenced block when text sits around it, unless the text
   holds an edit block. Callers: `da_build_checks.py:755` (`parse_edit_blocks`, edit-block text excluded, test with an
   edit block next to a fence), `da_build_agent.py:531,573`, `da_code_tests.py:227`, `da_code_judge.py:49` (only
   reads when the reply starts with a fence; a reply that starts with a fence and has text after it now returns the
   last fence's content: add a test; a judge JSON reply that is one fence is unchanged). T6. Commit, push.
5. Full pytest in 5 batches (including the G12 safety net tests), ruff, smoke check, code review (max 3 rounds),
   PR body, PR.

This run builds steps 1 to 3 and stops (small-run rule), Next = "builder continue Phase G33 from step 4".

## Evidence
- Step 1: `tests/test_da_g33_characterise.py` 37 passed on today's code; ruff clean. Commit ab3a550.
- Step 2: red first: `pytest tests/test_da_reply_candidates.py` failed at import
  (`cannot import name 'NOT_JSON' from 'agents.da_reply_reader'`). After the code: 62 passed
  (new file plus characterisation). The R3 two-object characterisation test was edited on purpose
  (first object before, last object now). No caller of `read_json_object` relies on the first
  object: 227 passed (safety net, admin tagger, advisor, rule check, rule impact AI, G4 suggest)
  and 41 passed (G25 switch, G13 own gap, G6 suggest, review, naming, cards). Ruff clean.
- Step 3: wired Understand, Understand assumptions, Approach (`load_json(text, check, step,
  request_id)`), Discover (new `request_id=""`) and the Tester plan and case. Removed the now unused
  `_load_json`, `_NOT_JSON` (Understand), `_load` (assumptions) and `_FENCED_REPLY` copies in
  Approach and Discover. New `tests/test_da_g33_readers.py`: 22 passed (T1, T2, T4, T7 for every
  reader). Existing suites: 501 passed (understand, discover, tester) and 775 passed (approach,
  enhance, refine, build agent). Ruff clean.
  Red first: NOT shown for step 3. `git stash` (to run the new tests on the old source) was refused
  in dont-ask mode, and I did not work around it. The reader's own tests were shown red in step 2
  (import error), and the GLM-style case cannot parse on the old code by construction (the old
  readers only tried the whole reply and the think-stripped reply).

- Step 4: `clean_code_reply` takes the last fenced block when text sits around it, unless the text holds
  `<<<<<<< FIND` (new `_CODE_FENCE_ANY` in `da_build_checks.py`; today's whole-reply fence match runs first).
  3 new tests in `tests/test_da_build_checks.py` (T6, fence with text after it for the judge, edit block next
  to a fence). Red first not shown for step 4 (tests were written after the code in this run). Passed:
  build checks, characterise 119; code judge, code tests, build checks 101; build agent 27. Ruff clean.

- Step 5 (tests): batch 1 `tests/ops` 727 passed. Batch 2 `[a]` 928 passed, 1 skipped. Batch 3 `[b-f]` 1039
  passed, 2 xpassed. Batch 4 `[g-q]` 1549 passed, 1 skipped, **1 failed**:
  `test_da_g23_approach_decisions.py::test_an_old_request_can_accept_approach` (`'RequestRecord' object has no
  attribute 'request_id'` at `da_tester_agent.py:247`). Cause: that test's `_record` helper uses
  `model_construct` without `request_id`; the Tester now reads `record.request_id` for the log line (it already
  did for `_log_rejected`). Real records always have it. Fixed the helper (`request_id` added); file re-run:
  9 passed. Batch 5 split because the shell does not expand `[!d]`: `[r-z]` 1728 passed; `test_db_tbl_da_*`
  120 passed (no `test_[!d]*`, `test_d[!a]*` other than db_tbl, or `test_da[!_]*` files exist). Ruff clean.
  Smoke check passed.

## Code review rounds
Round 1: PASS, 0 Must fix. Should fix: (1) Markdown/fence-holding unwrapped file in R4: parked as G33-a in
`specs/parked-items.md`, the spec fixes R4 as written. (2) Step 4 red-first: not shown, because `git stash` is refused
here; by reading the old code, `clean_code_reply` only matched a whole-reply fence, so the T6 and judge tests
return the full text with fences on it and fail. (3) PR body carries the open reading for Gian. FYI items parked
in G33-a.
