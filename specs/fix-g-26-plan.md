# Fix G26 plan: code tests missing, and never silent

Spec: `specs/fix-g-26.md`. Branch `phase-g-fix-26`, PR into `auto/phases-7-10`. Z1 to Z5 apply.
Commit subjects "G26 step N". Stage files by name.

## Check of the spec's impact lists against the code (plan step 1 duty)
- Tests tab: checks table (`da_tester_panel._checks_table`), summary line
  (`da_test_report.report_summary_line`), code rows (`da_build_panel.py:160`) all exist.
- PDF: section 2 (`da_test_report.build_report` + `da_test_report_pdf.report_pdf`), checks table exist.
- Chat: build note "Code tests could not be written this round" exists (`da_build_loop.py:935`).
- Saved values: `da_test_reports` body is `RoundRecord.model_dump(include=...)`; `write_code_tests` exists.
- No listed item is missing. Unlisted items count as stays.

## Open question (issue #182, needs-gian)
The spec's B3 needs the plain reason saved, but "Saved values" lists no new value. Proposal A
(builder proceeds with it unless Gian says otherwise): `RoundRecord.code_tests_note: str = ""`,
a new column `da_build_rounds.code_tests_note` (added like `referee_only`, old rows read "") and
the same field in the `da_test_reports` body. WAITING #182: steps 2 to 4 (anything that saves
or shows the reason). Steps 0, 1 and 5 do not wait.
Old rounds: layer_b passed, no code tests, note "" gives "reason not recorded: build before G26".
Layer B not ok gives "Code tests run only after the requirement tests pass."

## Known mismatch (not fixed, mention in the PR)
The Tests tab banner reason line (`reason_line`, spec: stays) still names a check as failed when
all its findings are FYI, while the table says "Passed, 4 FYI". Ask Gian in the PR body.

## Steps
0. **Current phase** line for G26 in CLAUDE.md; drop G23, keep G25 and G24 (rule 9: the fix in
   progress plus the two newest merged).
1. **B2 comment form.** Red first: B1-shape test (15 methods with `# Targets:` comments) fails today.
   Callers of `_ask` (da_build_agent.py:508, 530, 562, da_code_judge.py:63, da_code_tests.py:153):
   add optional `retry_example=""` (default, none of the others change). Add
   `_move_targets_comments(code)` in `da_code_tests.py`, run in `check()` before
   `find_code_test_problems`: use `tokenize` to find `# Targets:` comments inside a `test_cN_`
   method and move them to the docstring's last line (create a docstring if none). The contract
   file rule is unchanged. Log with `logger.info("Build cleanup: ...")` like da_build_agent.py:524.
   Prompt: "Put Targets inside the docstring, not as a comment." Retry note: one full example method.
   Tests: G26-1 (accepted, runs, evidence present), G26-2 (file outside contract refused),
   cleanup logged not a problem.
2. **Save the reason (WAITING #182).** `code_tests_reason(problems)` in `da_code_tests.py`
   (from `problem_kind`). Field, column, insert/read, body include. Callers: `insert_round`
   (db_tbl_da_build.py:392) and the reader (:490) change; `_record_round` (da_build_loop.py:645,
   775, 829, 833, 837, 1324, 1351) gets an optional `code_tests_note=""` so only :837 changes;
   `_code_tests` (:836) returns a third value (note), changed. Tests: round trip, old row reads "".
3. **Chat and summary line (WAITING #182).** Chat note at da_build_loop.py:935 gets the reason and
   "The build stands on the requirement tests." `report_summary_line` callers: da_build_flow.py:776
   (Tests tab), da_handoff_facts.py:87 (handoff text carries the same sentence; no test expects
   otherwise: checked by running tests), tests/test_da_tests_tab_report.py:52 stays green.
   Old-data pack row for a round with 0 code tests. G26-3 (chat, tab), G26-4.
4. **Report and PDF (WAITING #182).** `build_report` gets `code_note=""` (callers
   da_test_report_view.py:95 changes; tests/test_da_d1_review_fixes.py:64,
   tests/test_da_load_errors_report.py:16, tests/test_da_test_report.py:21 use defaults and stay).
   Section 2 gets `note` and no table when it has no rows and a note; the PDF writes the note
   as a paragraph. Tests tab code rows (`da_build_panel.py:160`) no empty table. G26-3 (PDF).
5. **B4 result word.** Red first: a check with 4 FYI shows "Failed (4)" today. Callers:
   da_tester_panel.py:131 (`_checks_table`), da_test_report_view.py:85 (`checks` data),
   da_test_report_pdf.py:50 (`report_pdf`). The state stays "failed" in the data (the label logic
   reads it); the word is worked out when drawn from the kept findings (one helper used by the
   tab and the report view). G26-5. Then full pytest in 5 batches, ruff, smoke check (G26-6).

## Plan review: round 2 approved (0 Must fix). Applied Should fix items
- Step 1: `check()` returns the moved text, so the saved source holds Targets in docstrings; the G26-1 test asserts it and `targets_of` finds them.
- Step 4: G26-4 is also tested on the report section 2 and the PDF.
- Merge-check rounds (da_build_loop.py:1324, 1351) pass Layer B without code tests: added to issue #182 as a wording question; until answered they show the "reason not recorded" text only if Layer B passed and note is "".
- PR body: "Passed, 4 FYI" keeps the state colour (red) as the spec says value only; reason_line mismatch.

## Progress
- Step 0 done. Step 1 done: red (5 of 7 new tests failed, `write_code_tests` refused the comment form twice), then 21 pass with `tests/test_da_code_tests.py`.
- Step 5 (B4) built early because steps 2 to 4 wait on #182: red was ImportError on `check_result_text`; now `tests/test_da_g26_check_word.py` 4 pass, plus g5_b3_b4, tests_tab_report, test_report, d1_review_fixes, load_errors_report green. Helper `check_result_text` in `da_tester_review.py`; tab, report view ("text" key) and PDF use it.
- Steps 2 to 4 remain, WAITING #182. Full pytest batches run before code review.

- Steps 2 to 4 built with option A (no answer on #182): `code_tests_note` field, column, body include, `code_tests_reason`, chat note, summary line, report section note, PDF paragraph. Tests in `tests/test_da_g26_code_note.py`.
- Batch 5 split: the `[!d]` glob is refused by pytest, so it ran as `tests/test_da_[r-z]*.py` plus the 8 `tests/test_db_tbl_da_*.py` files (no other file matches).

## Code review
- Round 1: 3 Must fix (spec sentences, old-data row, weak tests) all fixed. Round 2: PASS, 0 Must fix. Should fix items done after round 2 (SO-4): def-line comment, code-test problem kinds, PDF check-word test, G26-4 on report and PDF, BUILD_STANDS space.
- Not done (for the PR body): the old-data row holds `code_tests_note: ""` where a real old body has no key, and it is not in `build_old_data_pack` (needs monkeypatch); the Tests tab `_checks_table` wiring of "Passed, N FYI" has no test of its own; the re-run note wording "could not be written this round: this round only ran the requirement tests again" waits on #182; the `reason_line` banner mismatch for FYI-only checks (ask Gian).
- The 5 batches below ran before the review fixes; after them the related tests (build loop, D1, G12, report, handoff, referee, merge: 92; G26 files and problem kinds: 49) and ruff were rerun, not the whole suite.

## Final run (19 Dec, #182 answered: option A confirmed)
Old-data row added to `tests/test_da_g12_old_data.py` (reason not recorded: build before G26). Full suite rerun after it, all green: 687 / 867+1 skip / 1036+2 xpass / 950 / 1823. Ruff clean, smoke check passed.

## Test results (earlier run)
1. tests/ops: 687 pass. 2. test_da_a*: 867 pass, 1 skip. 3. test_da_[b-f]*: 1036 pass, 2 xpass.
4. test_da_[g-q]*: 940 pass. 5. test_da_[r-z]*: 1703 pass, plus test_db_tbl_da_*: 120 pass.
Ruff clean. Smoke check passed (42 items).
