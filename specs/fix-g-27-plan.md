# Fix G27 plan: Tester severity follows the rule, and the best round is the one kept

Spec: `specs/fix-g-27.md`. Branch `phase-g-fix-27` (cut from `origin/auto/phases-7-10`, G26 is merged
there, merge was "Already up to date"). PR into `auto/phases-7-10`. Z1 to Z5 apply. Commit subjects
"G27 step N". Stage files by name. No `ops/` or `.claude/` change.

## Check of the spec's impact lists against the code (plan step 1 duty)
- `da_tester_review.split_findings` (S1), `build_review_prompt` rule list (S2) exist.
- Tests tab label/counts are worked out from the saved findings and the last review, so S1 changes
  them with no UI code. Build tab files-written list and the code written come from
  `read_latest_code` (da_build_flow.py:586, :689), newest saved row per path wins.
- Report: `da_test_report_view.py:53` reads latest code, reviews and the round.
- Saved values: audit events are free-form dicts (`tx.audit`), so S4 needs no new column.
- No listed item is missing. Unlisted items count as stays.

## Design
(The S3 and S3 display bullets below are replaced by "Gian's answers" at the end; read S3 there.)
- S1: after the three guards in `split_findings`, if `base.cites` is the ID of a rule in `rules`
  and `checked is not None`, `severity = min(severity, rule.severity)` by order fyi < should_fix <
  must_fix. A rule not in the list (AC-n, DD-n, PLAN:path) leaves it as today. If lowered, the
  cap is reported to the caller for the audit: `split_findings` takes an optional out-list
  `capped: list | None = None`; each cap appends `(finding position, rule, from, to)`;
  `_save_review` audits them with the final finding ID after numbering. A pure helper
  `cap_severity(severity, cites, rules) -> str` does the comparison. Callers of `split_findings`:
  da_build_loop.py:1614 (passes the list), tests/test_da_tester_review.py (3),
  test_da_tester_review_agent.py (1), test_da_rule_exceptions_flow.py (1): default `None`, stay
  unchanged.
- S2: `build_review_prompt` rule lines get `[severity]`, and the prompt text gets one sentence.
  Callers: `da_tester_review_agent.py` (via `build_review_prompt`), prompt tests stay green.
- S3: `_keep_best_round(tx)` in `da_build_loop.py`, called from `_close` when `not passed`, kind
  build/rebuild, not check/merge (before the chat text is said). Better key = `(layer_b.passed,
  -open must fix of that round's review)`; a round with no Layer B counts 0 passed. Only a round
  strictly better than the last counted round counts; the earliest of equal bests wins. The
  best round's code = per path, newest saved `code` row with `round <= best`. Those rows are saved
  again as new rows (round = best, `made_by="system"`), so `read_latest_code` and every reader of the
  written code return the best round with no other change. The chat gets the S3 line. The audit
  `best_round_written {round_written, last_round}` is saved in the same transaction.
- S3 display: one helper `written_round(conn, request_id, build) -> (written, last) | None` reads
  that audit event. The Tests tab, label, report and Build tab pick the review and round of the
  written round, and show the line "Round 3 made it worse ... I wrote round 2's code instead."
  Callers that pick "the last review": da_build_flow.py:586 and :689, da_test_report_view.py:54,
  da_tester_flow.py:192 and :276; each is checked in step 4 and changed only if it picks the last.
  Restore (G17) lists rounds, so it stays.

## Plan review round 1: answers (4 Must fix, 3 Should fix)
- **Display callers (Must fix 1).** Changed design: instead of changing about 15 readers of
  `rounds[-1]` / `reviews[-1]` (da_build_flow.py:305, :735-749; da_build_panel.py:288, :330, :358;
  da_refine_actions.py:251, :254; da_handoff_facts.py:116, :136, :180; da_test_report_view.py:67;
  da_tester_flow.py:199-200, :280; da_refine_lanes.py:751; da_refine_fixit.py:89; da_inbox.py:174;
  da_senior_actions.py:91, :128; da_escalation_return.py:82), S3 appends copies of the written round's
  rows as the newest rows: the `RoundRecord` (`referee_only=True`, so it holds a row number but no
  budget, like the existing free rows) and its `ReviewRecord` (same findings, new round number), plus
  the code files. Every reader of "the newest" then sees the written round and none changes:
  **all listed readers stay**, including Accept and Dispute (`review.round == rounds[-1].round` holds
  for the copy). Step 4 proves it with tests on the Tests tab data, report, handoff facts and the
  state buttons. A new line, "Round 3 made it worse...", comes from `written_round` (reads the
  audit) and is drawn on the Tests tab, Build tab and report only.
- **Rebuild conflicts (Must fix 2).** `_keep_best_round` runs first in `_close`, before
  `_find_conflicts`, and updates `self.inp.code`. A rebuild test is added in step 3.
- **Restore (Must fix 3).** The picker lists builds, not rounds. Asked in issue #187, needs-gian.
  Steps 1 to 3 do not wait; step 4 builds as option A (picker unchanged, noted in the PR body).
- **Step 0 (Must fix 4).** Added: Current phase line for G27, G24 dropped (rule 9).
- **Only budget-end closes (Should fix 1).** `_keep_best_round` is called from `_finish_failed`
  with no `stalled` text and from the Layer C close when the budget is used up. The stall, exit and
  repeated-Must-fix stops write the last round as today (listed in the PR body as not covered).
- **made_by (Should fix 2).** Copied rows keep the best round's own `made_by`.
- **Tests (Should fix 3).** Step 4 names red-first tests for the "worse round" line on both tabs and
  for a request with no `best_round_written` event (shows the last round, no line).
- FYI: `test_da_tester_review.py` has 2 calls, not 3. Out-list positions get the `len(plain)`
  offset when mapped to the final finding ID.

## Gian's answers (#187 option A, #188 option A): this section replaces the S3 text above
- **Restore (#187 A).** Picker stays as is (last 5 builds, G17). The worse round stays in the
  database but cannot be restored from the screen. PR body says so. The spec line "still lists
  every tested round" was a spec error (spec edit noted in the PR body, not made here).
- **Round number (#188 A).** The best-round copy keeps the round number that was written (Round 2).
  Nothing is renumbered. The Build tab, Tests tab, label and PDF report show "Round 2".
- **One place for the decision.** `_keep_best_round(tx)` in `da_build_loop.py` is the only code
  that decides; it is called from `_close` (before `_find_conflicts`, so a rebuild checks the best
  code) only when `not passed`, kind build/rebuild, not check/merge, and only for budget-end closes
  (`_finish_failed` with no `stalled`, and the Layer C budget-used-up close). Better key =
  `(layer_b.passed, -open must fix of that round's review)`; no Layer B counts 0; only strictly
  better than the earlier best counts, so the earliest of equal bests wins.
- **Requirement tests only.** The key counts only requirement tests (case IDs starting with "T",
  as `report_summary_line` does, da_test_report.py:59), not the Phase 9 safety-net tests. Referee-only
  free rows are not candidates (only rounds from the loop's own budget).
- **What is copied (appended as the newest rows, round = best round).** (a) code files, per path the
  newest `code` row with `round <= best`, same `made_by` as the original (so
  `read_latest_code` returns the best code); (b) the best round's test report row
  (`da_test_reports`, newest by seq wins). **The review is NOT copied** (plan review round 3: a copy
  would make `_fixed_counts`, da_handoff_facts.py:173-189, count round 3's findings as fixed, and
  `earlier = reviews[:-1]`, da_tester_flow.py:224, would list round 3 and round 2 twice). Instead
  `read_reviews` (db_tbl_da_tester.py:200) drops reviews whose round is after the written round,
  with the same check as `read_rounds`, so `review.round == rounds[-1].round` holds for Accept/Dispute.
- **One shared check.** `written_round_limit(conn, request_id, build) -> int | None` in
  `db_tbl_da_audit.py` reads the newest `best_round_written` event of the request for that build
  (parses `details` in Python, no `json_extract`). It first checks `sqlite_master` for
  `da_audit_events` and returns None when the table is missing (a fresh database). `read_rounds`
  and `read_reviews` call it. Existing tests with no audit table stay green (None = no filter).
- **Rounds table (found while re-reading the code).** `da_build_rounds` has primary key
  (request, build, round), so a second "Round 2" row cannot be inserted, and `read_rounds` sorts
  by round so round 3 would still be last. Decision: no round row is copied. `read_rounds` (one
  function, db_tbl_da_build.py:421) drops the rounds after the written round when that build has a
  `best_round_written` audit event (details carry `build_number`). All readers of `rounds[-1]`
  then see Round 2 with no reader change. Round 3's row stays in the database.
  Callers of `read_rounds` (all stay, no code change; the values they show change, on purpose, to
  Round 2, and the PR body names them): da_smoke_check.py:937; da_build_flow.py:304 (Get help
  reason lines), :703; da_build_loop.py:472 (runs before close, no event yet), :1477 (G23 E1
  "not counted" check now looks at Round 2, which had tests, so the build is counted: intended);
  da_handoff_facts.py:87 (summary line says Round 2's result), :114; da_refine_actions.py:249;
  da_refine_actual.py:39, da_refine_describe.py:46, da_refine_edit.py:212 (read Round 2, which has
  no failure report: the same as a passing last round today, checked in step 4);
  da_tester_flow.py:194, :279. Callers of `read_reviews`: da_build_loop.py:476 and :1529 (inside the
  build, no event yet, or after the close: `_finding_gone` is for fix runs, not budget-end closes),
  da_escalation_return.py:78, da_handoff_facts.py:133, da_inbox.py:171, da_refine_actions.py:250,
  da_refine_fixit.py:86, da_refine_lanes.py:743, da_senior_actions.py:88 and :125,
  da_tester_flow.py:192 and :276, da_test_report_view.py:54: all stay. Step 4 has one test per
  group (handoff, Tests tab, report, refine, escalation) on the 6/10/6 request.
  **This differs from the literal "copy the round row" in #188 only because the key forbids it;
  Gian's result (every screen shows Round 2) is the same. Plan reviewer: please confirm.**
- **How `_close` knows (plan review round 4 Must fix).** `_close` gets a new parameter
  `keep_best: bool = False`. Callers of `_close` (da_build_loop.py): :1420 (check failed) stays;
  :1432 passes `keep_best=not stalled`; :1782 (no test for a criterion) stays; :1788 (check-run
  Must fix) stays; :1793 (repeated Must fix) stays; :1799 (Layer C budget used up) passes
  `keep_best=True`; :1806 and :1809 (passed) stay. So only 1432 without a stall and 1799 can keep an
  earlier round, and the other 6 callers behave as today. `_keep_best_round` runs only when
  `keep_best and not passed and kind in (build, rebuild) and not merge and not check`. Metrics
  (db_tbl_da_metrics.py:43) still count the hidden round 3: fine for statistics.
- Older bullet "Display callers (Must fix 1)" above (copy of the round row and review, "all
  listed readers stay") is replaced by "Gian's answers"; step 3 follows "Gian's answers" by name.
  Red first: the 4a filter tests and the 4b line tests are run and shown failing before the code.
  A one-line note is posted on #188 before the build (the round row is filtered, not copied).
- **Audit.** `best_round_written {build_number, round_written, last_round}` and the S3 chat line
  ("Round 3 made it worse (6 of 10 passed). I wrote round 2's code instead (10 of 10 passed,
  4 Must fix).") in the same transaction. The later-worse-round line on the Tests tab, Build tab
  and report is drawn by one helper `worse_round_line(conn, request_id, build)` reading that audit.

## Steps
0. **Current phase** line for G27 in CLAUDE.md; drop G24 (keep G26, G25).
1. **S1 cap + S4 `tester_severity_capped`.** Red first: tests for G27-1, G27-2, G27-3 fail today.
   `cap_severity`, the out-list, the audit in `_save_review` (da_build_loop.py:1725). Old-data row:
   findings already saved are not touched (no code reads them again).
2. **S2 prompt.** Severity shown per rule, the "never higher" sentence. Test on the prompt text.
3. **S3 keep the best round (write side).** Red first: G27-4 (6, 10, 6) writes round 3 today; G27-5
   (6, 8, 10) stays as is. `_keep_best_round` (copies per the answers section), chat line, audit
   `best_round_written`. Includes a rebuild test and a no-copy test for stalled stops.
4a. **Filter.** `written_round_limit`, `read_rounds` and `read_reviews` filters, tests that each
   caller group shows Round 2 (and Round 3 hidden), no-audit-table database unchanged.
4b. **Screens.** `worse_round_line` helper; Tests tab, report and PDF, Build tab draw the line;
   old-data pack row; full pytest in 5 batches, ruff, smoke check. G27-4 label/report. Old-data pack row (a pre-G27 Must fix on a rule now FYI
   stays as saved). Then full pytest in 5 batches, ruff, smoke check (G27-6).

## Progress
Plan review round 5: APPROVED (0 Must fix, 3 Should fix). Built-in answers: ties keep the last round
(`better_round` needs a strictly better key), `_save_review` callers: da_build_loop.py:1626 (only one).
- Step 0, 1 done (commit "G27 step 1"): red first showed `TypeError ... takes 7 positional arguments`
  (4 failed), then 4 passed. Two older tests that expected Must fix on seed CV-PY-001 (should_fix) now
  expect should_fix (test_da_tester_review.py:241, test_da_rule_exceptions_flow.py:39).
- Step 2 done: rule line ends "(severity: X)"; sentence added to da_tester_review_prompt.md.
- Step 3 done: `da_best_round.py` (pure decision, 7 tests), `_keep_best_round` and `_close(keep_best=)`
  in da_build_loop.py (callers: _finish_failed passes `not stalled`; Layer C budget close passes True;
  the other 6 unchanged). Copies code rows and the test report row; audit `best_round_written`; chat line.
  GAP: no end-to-end loop test of the copy (the fake provider has no switch for a 6/10/6 script); the
  rebuild test and a no-copy-on-stall test: the stall path is covered by the existing always_fail test
  (3 rounds, no event). Next run: add an end-to-end test in step 4 if a switch can be made cheaply.
- Step 4a done: red first = ImportError `written_round_limit` (test_da_g27_filter.py, 3 tests), then 3
  passed. `written_round_limit` in db_tbl_da_audit.py; `read_rounds` and `read_reviews` drop rounds after
  it. 31 passed in the 4 nearest test files, ruff clean. Caller groups (handoff, refine, escalation)
  read through the same two functions; per-group screen tests are left for 4b.
- Step 4b done: red first = ImportError `worse_round_line` (test_da_g27_line.py), then 2 passed. The
  line text is saved in the `best_round_written` audit details (`line`) and read by `worse_round_line`.
  Drawn on the Tests tab (TesterView.worse_line, da_tester_panel.py) and in the report header and PDF.
  Build tab: it already shows the same line as a chat message from the close, so no second drawing.
  Full run in batches: tests/ops 727 pass; da_a 925 pass 1 skip; da_[b-f] 1036 pass 2 xpass;
  da_[g-q] 1182 pass; da_[r-z] 1703 pass; test_db_* 120 pass (the other two globs of batch 5 match no
  file). Ruff clean, smoke check passed.
  Not done: an end-to-end loop test of the 6/10/6 copy (GAP above), and the old-data pack row (nothing
  re-reads saved findings, so a pre-G27 row stays as saved by construction).
- Code review round 1: 3 Must fix, all fixed. (1) `test_da_g27_close.py`: three failing rounds with
  stall checks off and `better_round` set to 2 run the real `_keep_best_round` (audit, chat line,
  rounds 1 and 2 only, Tests tab and report show round 2 and the line, code is round 2's); and
  the best = last case writes nothing. (2) Build tab draws `tester.worse_line` (da_build_panel.py).
  (3) `test_da_g27_old_data.py`: a saved Must fix on CV-PY-001 reads back as Must fix.
  Open Should fix, not done: a test of the `tester_severity_capped` audit finding ID offset; a test
  that G27-1 ends Ready for your review; a file first added in round 3 stays in the written code
  (mixed round 2 and 3 code): goes to the PR body as a known gap.
- Code review round 2: 3 round-1 Must fix met; 1 new Must fix (no batch counts after the fixes),
  now done on d64edbc: tests/ops 727 pass; da_a 925 pass 1 skip; da_[b-f] 1036 pass 2 xpass;
  da_[g-q] 1185 pass (1 browser test passed on retry: test_f1_the_gap_buttons_work_on_the_screen);
  da_[r-z] 1703 pass; test_db_* 120 pass. Ruff clean. Open Should fix: old-data row is a test, not a
  helper in da_old_shapes.py.
- Round 3 fixes (SO-4, the four Should fix): (1) `test_da_g27_audit.py`: the capped finding's audit
  names its final ID F-3 (two plain findings first) and the build ends "Ready for your review" (also
  covers G27-1 label). (2) A file first added after the written round: `read_latest_code` skips rounds
  after `written_round_limit`, and `_keep_best_round` drops such paths from `inp.code`; test in
  `test_da_g27_close.py`. Red first, shown after the fact with the filter switched off:
  `AssertionError: assert 'src/only_in_round_3.py' not in {...}` (1 failed, 2 passed); with the
  filter back: 3 passed. (3) `old_must_fix_on_fyi_rule_request` in `tests/da_old_shapes.py` (not in the pack,
  its size is pinned); `test_da_g27_old_data.py` uses it.
- Code review round 3 (last): 1 Must fix (no batch counts in the plan, done here), 3 Should fix.
  Batches on 26e1e25: tests/ops 727 pass; da_a 925 pass 1 skip; da_[b-f] 1036 pass 2 xpass;
  da_[g-q] 1187 pass; da_[r-z] + test_db_* 1823 pass (the two other globs of batch 5 match no file;
  `tests/test_[!d]*.py` is refused by pytest). Ruff clean. Smoke check passed.
  Known gaps for the PR body: (a) no test where a round-3-only file is saved before the close and
  `inp.code` / the rebuild conflict check leave it out (the line in `_keep_best_round` is untested);
  (b) the old-data row is a helper outside the pack because the pack size is pinned; Gian to accept.
- Issue 191 (Gian chose B): both known gaps closed. The old-data row `must_fix_on_fyi_rule` is now in
  the pack (`_requests_of_the_pack`; the pin is `len(pack) >= 14`, so it fits). New test
  `test_g27_a_round_3_only_file_leaves_the_loops_code_at_the_close` covers the dropped-path line in
  `_keep_best_round`. Passed: g27 close and old-data, g12 every-page, g15 colours (15), the three
  pack browser files (15). Ruff clean.
- Remaining (old text, done): 4b (worse_round_line on
  Tests tab, Build tab, report; old-data pack row; full 5 batches, ruff, smoke check).
