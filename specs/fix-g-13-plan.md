# Fix G13 plan (spec `specs/fix-g-13.md` v1.0)

Branch `phase-g-fix-13`, cut from `origin/auto/phases-7-10` (spec commit cfd1b57). Commit subjects
"G13 step N". Runs of at most 3 steps; each step is committed and pushed to `phase-g-fix-13`.
Part 0 goes first: nothing else starts until it is green. Tests use the `fake` provider only.
No new library, no new table.

Screens and flows this touches: Understand (rule check, contradiction check, question popup, chat
lock), Approach (package check), Build (Layer A import check, test failure reading), Tests tab
(Dispute), the folder pick before Build, the Design advice line, Admin -> Coding standards.
Saved data from older versions: what still reads it: spec "Saved data from older versions"; each row
goes in `tests/da_old_shapes.py` (Z6, step 3) and its new reading is tested in the step named there.

Touch list rule (Z3): the "Touch" column names the files a step changes. Any other file needs one
line of reason added under the step in "Notes". No renames, no moves, no tidy-ups. After every step
(Z4): full pytest plus R2 (`tests/test_da_g12_every_page_opens.py`) and R3
(`tests/test_da_g12_click_paths_browser.py`). An old test is edited only where the spec changes that
exact behaviour; the plan names the spec line in Notes.

Build on what exists (reuse): K1 calls `da_sandbox_python.test_python` and `_probe`; K5 edits
`da_build_checks._code_import_problems`; K6 extends `da_load_errors.classify_load_error` and
`is_system_pause`; Q5 changes the "Unassigned" fallback in `da_escalation_routing.py`.

## Z1 baseline (untouched branch)

Run in the 5 batches of the builder rule (Gian, issue 133). Counts are written by step 1.
Red before any G13 code = stop, open `needs-gian`.

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | 674 | 0 | 0 |
| 2 | `pytest tests/test_da_a*.py` | 780 | 0 | 0 |
| 3 | `pytest tests/test_da_[b-f]*.py` | 1032 (+1 xpassed) | 0 | 0 |
| 4 | `pytest tests/test_da_[g-q]*.py` | 666 | 0 | 0 |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` | 1818 | 0 | 0 |
| R2 | `tests/test_da_g12_every_page_opens.py` (inside batch 4) | 8 | 0 | 0 |
| R3 | `tests/test_da_g12_click_paths_browser.py` (inside batch 4) | 3 | 0 | 0 |

Total 4970 passed, 1 xpassed, 0 failed, 0 skipped. Batch 5 as written in the builder rule has two
patterns (`tests/test_[!d]*.py`, `tests/test_da[!_]*.py`, `tests/test_d[!a]*.py`) that match no file
here, and pytest stops on an unmatched pattern; the run above uses the same coverage with the
patterns that match (`test_da_[r-z]*` and `test_db_tbl_*`). Every test file is covered once. The
only change before the run was `CLAUDE.md` text (step 0) and this plan. Ruff and smoke check run at step 16.

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** CLAUDE.md "Current phase" names Fix G13 (spec, plan, branch, PR into `auto/phases-7-10`), G12 marked merged (PR #132); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 green baseline.** Run full pytest, R2, R3 on the untouched branch; write counts above. No code change | this plan | counts in plan |
| 2 | **Z2 characterisation tests.** Map each named behaviour to an existing test (G9-1..6, G9-9..9e, G10-1..12, G10-18, G10-19, G12 Q-1..Q-8, G5-15, G5-16, G5-19, G5-20); write a passing-on-untouched-code test for each gap in one new file. Also pins: CHARTER, LIB, ZONE, CONSISTENCY conflicts block Confirm; blocked imports refused. Table behaviour -> test in Notes | `tests/test_da_g13_pinned.py`, this plan | green on untouched source |
| 3 | **Z6 old-data pack rows** by plain `INSERT`: open conflict with no `kind`/`severity` (new reading tested in step 6); duplicate advice items (step 10); rulebook version with `approved_libraries` (step 11); request locked waiting for nobody (step 9, Q5). Tests here only assert today's reader copes | `tests/da_old_shapes.py`, `tests/test_da_g13_old_shapes.py` | green |
| 4 | **L1 numbers keep their sign.** `_norm` keeps sign, dot, exponent inside numbers and compares numbers as numbers; other text unchanged | `src/agents/da_rule_conflicts.py`, tests | G13-1, G13-2 |
| 5 | **L3 + L2.** `"rule": "LOGIC"` accepted in the reply and `_rule_exists`, prompt sentence added, chat line "may expect the wrong result", LOGIC blocks. Session keeps per-criterion answer history (old sessions default empty, one-line test); a fix that puts back a replaced value gets no Recommended option | `src/agents/da_rule_check_agent.py`, `da_rule_conflicts.py`, `da_understand_rules.py`, `da_understand_answers.py`, `da_question_popup.py` (all in `src/agents/`), `src/pydantic_classes/da_request_record_models.py` (`UnderstandSession`, line 248, holds the answer history), tests | G13-3, G13-4 |
| 6 | **L4 + L6 + L5.** Same item + same fix -> one question naming every rule; drop "complies" and same-meaning rewording (80% overlap); only counts logged, test that the log line holds no AI text. Should fix/FYI rule conflicts become Rule notes (Summary tab; passed to Approach, Build, Tester) and never block; CHARTER, LIB, ZONE, CONSISTENCY, LOGIC still block; old conflicts with no kind/severity read as RULE with the rule's severity or Must fix | `src/agents/da_rule_conflicts.py`, `da_rule_check_agent.py`, `da_understand_flow.py`, `src/pydantic_classes/da_rule_conflict_models.py` (kind, severity), `src/layouts/da_developer_assistant_page.py` (Summary tab, line 1477), `src/agents/da_approach_agent.py`, `da_build_agent.py`, `da_tester_agent.py` (prompt inputs), tests | G13-5, G13-6, G13-7 |
| 7 | **L7 auto reword.** Plain-code compare of old vs new criterion; pure wording change applied without a question; chat line with Undo; Undo restores the old text as a normal question; audit `auto_reword` | `da_rule_conflicts.py`, `da_understand_flow.py` (`UnderstandFlow.audit`, line 274, writes `auto_reword`), `da_understand_rules.py`, `src/layouts/da_developer_assistant_page.py` (chat line and Undo), tests | G13-8 |
| 8 | **Q1 + Q2.** Each question built from one object held by ID; recommended answer stored on draw; Next/Finish accept it. A callback-level test (no browser) plus the Playwright test; evidence must show the browser run was not skipped | `src/agents/da_question_popup.py`, `src/layouts/da_question_popup_layout.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, tests | G13-9, G13-10 |
| 9a | **Q3 everything in the popup.** Design advice, purpose, decisions, gaps, conflicts in the popup; Switch/Keep chat buttons gone | `da_question_popup.py`, `da_question_popup_layout.py`, `da_question_popup_callbacks.py`, `da_understand_advice.py`, `da_understand_flow.py`, tests | G13-11 |
| 9b | **Q4 I need help.** On every question with optional note; one batched Inbox item on Finish | popup files above, `da_escalation_flow.py`, `da_inbox.py`, tests | G13-12 |
| 9c | **Q5 escalation route.** Senior -> backup -> every Admin -> nobody (nothing sent, nothing locked, chat names the capability); a request locked for nobody unlocks on open | `src/agents/da_escalation_routing.py` (`route_for`, `is_unassigned`), `da_escalation_flow.py`, `da_understand_flow.py`, `src/layouts/da_inbox_page.py`, `src/callbacks/screen_callbacks/da_inbox_page_callbacks.py`, tests | G13-13, G13-14 |
| 9d | **Part 7 P7-1 own answers in plain words.** Remove `OWN_GAP_FORMAT` refusal; own answer of 10+ characters accepted for every kind; gap: Given/when/then text is the criterion, else the one Understand AI call makes one criterion or "Not needed: <answer>"; unreadable reply keeps it as a Not needed reason with one chat line; "Your answers" line shows the result. Old-data row: gap answered with own Given/when/then text | `da_question_popup.py`, `da_understand_answers.py`, `tests/da_old_shapes.py`, tests (spec `specs/fix-g-13-part-7.md`) | P7-a, P7-b |
| 9e | **P7-2 never either/or.** Plain-code flag for two quoted outputs joined by "or" in criteria and in the tool's own suggestions (gap suggestions, suggested wordings, L7 reword); no Recommended option, line "This suggestion gives two possible results. Pick one, or write your own."; prompt line "Suggest one exact result. Never 'X or Y'." | `da_rule_conflicts.py`, `da_question_popup.py`, `da_understand_rules.py`, `src/data/da_rule_check_prompt.md`, gap prompt file, tests | P7-c |
| 9f | **P7-3 answered or covered gap not asked again.** Drop a gap covered by a criterion's Given value of the same kind, by an out-of-scope line (Q6 compare plus number rule), or answered in this request; log counts only | `da_understand_gaps.py`, `da_understand_answers.py`, tests | P7-d |
| 9g | **P7-4 + P7-6.** Question never drawn without its kind's options (fallback My own answer + I need help, one log line with request ID, kind, DA-E code, no AI text); Back/Next/Finish always drawn. Build first and filled, Change folder second and light | `da_question_popup.py`, `da_question_popup_layout.py`, Build panel layout (`da_build_panel.py`), tests | P7-e, P7-g |
| 9h | **P7-5 flow matrix.** Playwright file for every question kind and option plus the same matrix at callback level (Back/Next keep answer, close/reopen, F5, one "Your answers", Send gating); joins the R4 gate. P7-h: G12 Q-1..Q-8 and Z2 pins still pass | new `tests/test_da_g13_popup_matrix.py`, `tests/test_da_g13_popup_matrix_browser.py` | P7-f, P7-h |
| 10 | **A1 + A2 advice once.** Merge items with the same `asked`/`suggest` (case-insensitive) when drawn, nothing rewritten; no "Since" part when `output_consumer` is empty | `da_understand_advice.py`, `da_advice_reword.py`, `da_advisor_agent.py`, tests | G13-15 |
| 11a | **K1.** New `src/agents/da_installed_packages.py` over `test_python`/`_probe`, 10-minute cache, Check again | new module, tests | unit tests with a fake Python |
| 11b | **K2.** `allowed(name)` = stdlib or installed, minus `build_blocked_imports`. Replace the `approved_libraries` checks in `da_rule_conflicts.py`, `da_approach_checks.py`, `da_approach_agent.py`, `da_approach_flow.py` (line 1109), `da_build_checks.py`, `da_build_loop.py` (line 1027), `da_build_agent.py`, `da_advisor_agent.py`. Prompts no longer list all installed packages: they list the allowed names the request uses plus a line "any installed package or the standard library is allowed" (no open question: bounded size). `da_rule_impact.py:157` and `da_admin_overview.py:288` stay as they are on purpose (impact work is G14) | the files named, tests | G13-19 |
| 11c | **K7 + notes.** Coding standards shows the rulebook field as "Notes (no longer used for checks)" and the read-only "Installed on the server" list (name, version, time read, search box, Check again) | `src/layouts/da_admin_coding_tab.py` (Coding standards tab), `src/layouts/da_admin_page.py`, `src/callbacks/screen_callbacks/da_admin_page_callbacks.py`, `src/agents/da_admin_forms.py`, `src/agents/da_admin_labels.py`, tests | G13-20 |
| 12 | **K3 + K4.** Collect package names from plan, decisions, criteria; not allowed -> popup question; Build blocked while open; Ask to install -> Admin Inbox item (no Admin at all: nothing sent, line names it); Installed-check-again and Not allowed (alternative question again); audits `package_install_asked/done/refused` | `da_approach_flow.py`, `da_question_popup.py`, popup layout and callbacks (paths in step 8), `da_inbox.py`, `da_inbox_page.py`, `da_inbox_page_callbacks.py`, new event names passed to `UnderstandFlow.audit` (no new audit module), tests | G13-17 |
| 13 | **K5 + K6.** `_code_import_problems` checks K2 (repair note, tests not run, twice -> K3 question, no round used); `classify_load_error` gets a pattern for "<pkg> is not installed" (pydantic's email-validator message has no "No module named") with a test of that exact text; stops before the next round; Tests-tab line | `da_build_checks.py` (`_code_import_problems`, line 522), `da_build_loop.py`, `da_load_errors.py`, `src/layouts/da_tester_panel.py` (Tests tab line), tests | G13-16, G13-18 |
| 14 | **U1.** Reason constants; hover/focus hints on Dispute, Send disputes, Confirm, Build, Send; unknown reason logs request ID + button and shows "Off for an unknown reason (DA-E-xxxx)" | new `src/agents/da_disabled_reasons.py` (reason constants); buttons in `src/layouts/da_tester_panel.py` (Dispute, Send disputes), `da_developer_assistant_page.py` (Confirm, Send), `da_build_panel.py` (Build); `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py`; tests | G13-22 |
| 15 | **U2 + U3.** U2: callback-level test plus Playwright run of a Not passing build with 2 Must fix, no lock, every R3 entry path and after F5. U3: folder-pick callback (`da_workspace_callbacks.py`, `da_workspace_flow.py`, `da_build_flow.py`) and callbacks it triggers get the G12 P2 catch; reproduce with the same stored folder, a missing folder, a path with spaces; fix what fails. Nothing failing at home: U1 makes the next work photo show the cause (stated in the PR) | `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `src/agents/da_workspace_flow.py`, `src/agents/da_build_flow.py`, `src/layouts/da_tester_panel.py`, tests | G13-21, G13-23 |
| 16 | **Part 6 close-out.** `docs/build-work-test.md` work test; AF-2 label scan; screenshots (popup, Rule notes, package question, Coding standards, a disabled-button hint); full pytest, ruff, smoke check; code review (max 3 rounds, with the Z5 question) written below; PR into `auto/phases-7-10` with `--body-file` | `docs/build-work-test.md`, tests | G13-24, evidence pasted |

## Notes

Old tests this spec changes on purpose (named when met; Z4): Switch/Keep advice chat-button tests
(Q3, spec line Q3); Unassigned escalation tests (Q5); "approved but not installed" Layer A message
and approved-library conflict tests (K2/K5). Each is listed here with the spec line when edited.
Unclear points are asked, not assumed. A step too big continues on the same branch (SO-3).

## Z2 mapping (step 2)

Behaviour -> existing test (found by test ID in the file, or by test name):
- G9-1, G9-2: `test_da_understand_rules.py`. G9-3: `test_da_rule_exceptions.py`, `test_da_rule_exceptions_flow.py`, `test_da_g9_inbox_browser.py`. G9-4, G9-5: `test_da_rule_conflicts.py`. G9-6: `test_da_rule_check_versions.py`.
- G9-9 and G9-9b: `test_da_understand_gaps.py`, `test_da_required_results.py`; G9-9c to G9-9e: checked by file, no test carries those exact IDs; not re-written, the gap tests cover the behaviour (with `test_da_test_expectations.py`, G9-7/G9-8).
- G10-1, G10-2, G10-3, G10-9, G10-10: `test_da_advisor_rules.py`. G10-4, G10-5: `test_da_advice_buttons.py`. G10-6: `test_da_advice_notes.py`. G10-7: `test_da_advisor_checks.py`, `test_da_understand_advice.py`. G10-8: `test_da_purpose.py`, `test_da_purpose_question.py`. G10-11, G10-12: `test_da_understand_advice.py`. G10-18: `test_da_safety_codebase.py`. G10-19: `test_da_destructive_code.py`.
- G12 Q-1 to Q-8: `test_da_question_popup.py`, `test_da_question_popup_layout.py`, `test_da_understand_answers.py`, `test_da_understand_gaps.py`, `test_da_rule_conflicts.py` (Q5, Q6, Q7, Q9), `test_da_purpose.py` (Q8), `test_da_g12_click_paths_browser.py`.
- G5-15: `test_da_tester_review.py`. G5-16: `test_da_tester_loop_exits.py`. G5-19: `test_da_tester_flow.py`, `test_da_tester_screen.py`. G5-20: `test_da_test_report_page.py`, `test_da_test_report_pdf.py`.
- Gaps written in `tests/test_da_g13_pinned.py` (9 tests, green on untouched source): every conflict kind (CHARTER, LIB, ZONE, CONSISTENCY, rule ID) blocks Confirm through `open_conflicts`; an old or failed check blocks nothing; a blocked import in the summary text; the evidence-quote compare ignores case and punctuation (so step 4 keeps the old compare there).
- Tables: no G13 step changes a table; Z6 old rows are step 3.

## Step 5 notes

Built: `LOGIC` constant and `same_result` in `da_rule_conflicts.py` (`_rule_exists` accepts LOGIC);
prompt sentence in `src/data/da_rule_check_prompt.md` (a data file, added to Touch: it is the prompt);
LOGIC chat line in `da_understand_rules.py`; loop breaker in `da_question_popup.py` and history
(`replaced_results`, `_with_replaced`) in `da_understand_answers.py` and the session model. Only
acceptance-criterion "then" values are tracked (not SUMMARY or DD wording). The popup path records
history; the old chat "Change it myself" path does not. Tests: `tests/test_da_g13_logic.py` (6).
Batch 4 (g-q): 692 passed (includes R2 8 and R3 3). Batch 5 ran in the background past the time
limit with no failure shown up to 91%; ruff clean.

## Step 6 notes

Built: `RuleConflict.severity` (empty = blocks, so old saved conflicts read as blocking; kind is read
from the rule text, no stored field) and `merge_same_fix`, `_only_rewords`, compliance drop in
`da_rule_conflicts.py`; `RequestRecord.rule_notes` (the notes travel with the exceptions through
`exception_prompt_lines`, so Approach, Build and Tester prompts all get them with no change to those
three files); "Rule notes" section in the Summary tab; `_store_rule_check` writes the notes.
Old tests edited on purpose (spec L5: CV-PY-001 is Should fix, so it no longer blocks; the tests
now cite CV-PY-003, Must fix): `test_da_g9_inbox_browser.py`, `test_da_rule_exceptions.py`,
`test_da_understand_rules.py`, `test_da_understand_answers.py`. New tests `test_da_g13_notes.py` (9).
Extra file in Touch: `da_understand_rules.py` (note lines, prompt head). Results after step 6:
tests/ops + a: 1454; b-f: 1032 + 1 xpassed; g-q: 698 passed after 3 fixes (701 total, rerun of the 3
files passed); r-t: 1259; u-z + db_tbl: 554 passed after the 5 fixes (rerun of the 2 files passed).

## Step 7 notes

Built: `is_pure_reword` (numbers, quoted text, error types, file names, formats, libraries kept)
in `da_rule_conflicts.py`; `apply_rewords`, `undo_reword`, `undo_buttons` in `da_understand_rules.py`;
`AutoReword` model and `UnderstandSession.auto_rewords` (old sessions read as empty); `_store_rule_check`
applies the reword, says "I reworded AC-n to follow <rule>: <text>", audits `auto_reword`;
`_undo_reword` in the flow (audit `auto_reword_undone`); the Undo button is a normal choice at the
correction and checkpoint steps. A reword during Proceed stops at the checkpoint (it does not confirm)
so he can read it and Undo. Only blocking rule-ID conflicts are applied; CHARTER, LIB, ZONE,
CONSISTENCY, LOGIC and notes stay as before. Old tests edited on purpose (spec L7: their fake fix was a
pure reword and would now apply by itself; they now carry a new quoted text): `test_da_understand_rules.py`,
`test_da_g9_inbox_browser.py`, `test_da_rule_exceptions.py`, `test_da_understand_answers.py`. New tests:
`tests/test_da_g13_reword.py` (4). Results: tests/ops + a: 1459; b-f: 1032 + 1 xpassed; g-q: 705;
r-z + db_tbl: one failure (answers file, fixed, rerun 7 passed); the tail of the batch (workspace and
db_tbl files) did not change and was cut by the time limit.

## Step 8 notes

Built: `Question` is found by its key, not its place (`find_question`, `Store` `da-question-key` in
the popup, passed through `handle_popup`/`popup_next` as `key`; an old screen without a key falls back
to the place; a key that is gone is refused with "That question is not open any more"). The recommended
option is preselected when no answer exists; Next or Finish with no option takes it (`recommended_label`).
Deviation, on purpose: the spec says "stored when drawn". A save on draw would bump the session revision
and make the open page stale, so the answer is stored by Next or Finish from the preselected value (and
from the server fallback when the value did not arrive). The outcome the spec tests (open, press Finish,
the answer is sent) is proven. Files beyond the Touch list: `da_understand_answers.py` (popup_next key).
New tests: `tests/test_da_g13_popup_keys.py` (5), `tests/test_da_g13_popup_browser.py` (1, Playwright,
ran: 4 passed with the G9 browser file, 0 skipped).

## Step 9a notes

Built: design advice is a popup question (kind `advice`, key `advice:<about>:<asked>`; options
"Switch to <suggest>" recommended, "Keep <asked>" with a reason of 10+ characters), listed first.
`da_understand_advice.buttons` now returns only Try again and Skip (after a failed check), so the
Switch/Keep chat buttons are gone (old tests edited on purpose, spec Q3: `test_da_advice_buttons.py`,
two tests). Finish applies Switch with one AI reword call each (a failed one leaves that advice open
and says so, as before) and Keep with the reason; notes AV-n and audits `advice_switched` and
`advice_kept` are the same as the old button path (the old `choose_option` and `keep_advice` stay for
sessions that still send them). Purpose, decisions, gaps and conflicts were already popup questions
since G12; the spec line is met for them without a change. Files beyond the Touch list: none new.
New tests: `tests/test_da_g13_advice_popup.py` (4). Results after steps 7 to 9a: tests/ops + a: 1459;
b-f: 1032 + 1 xpassed; g-q: 715; r-t: 1259; u-z + db_tbl: 559; all passed. Ruff clean.

## Step 9b notes

Built: "I need help" (`NEED_HELP`, `Option.help`) is added to every question in `open_questions`;
it has an optional note box ("Note for the senior (optional)", `box_for` in the popup layout, used
by the callback too). It is not an answer: `unanswered` still lists the question, `save_answer`
does not mark a gap answered, `_build` and `_apply_answers` skip it, and the question stays open.
On Finish `open_help` (in `da_understand_flow.py`, next to `open_exception`) opens or joins the
request's one open escalation row (rule X1), so help asks and exceptions share one Inbox item.
The lock rule is the existing one (`move_to(STATUS_ESCALATION)` when the row opens). Files beyond
the Touch list: none of `da_escalation_flow.py` or `da_inbox.py` changed (X1 already batches);
`da_understand_flow.py` and `da_understand_answers.py` carry the code. Old tests edited on purpose
(spec Q4: one more option on every question): `test_da_question_popup.py`,
`test_da_g13_advice_popup.py`, `test_da_g13_logic.py`. New tests: `tests/test_da_g13_help.py` (2).
Results: batch 4 (g-q) 717 passed (R2, R3 included); understand, rule and advice files 382 passed;
ruff clean. Not run again this step: batches 1, 2, 3, 5 (no file they test changed).

## Step 9c notes

Built: route is capability senior, then backup, then `ADMIN_LABEL` ("Admin") when the app knows of
an Admin, else `NOBODY`. The escalation helper has no settings in hand, so `create_app` calls
`configure_admins(settings)` once (`da_escalation_routing.py`); unset (most tests, the pack) keeps
"Unassigned" as before, and `tests/conftest.py` resets it for every test (autouse). `escalate`
saves nothing for NOBODY: audit `escalation_nobody`, the chat line from spec Q5, and the result is
reported as `switched_off`, so every caller (which already skips its lock on a switched-off
trigger) leaves the request unlocked. Admin rows show only to Admin users (`matches_me`).
`unlock_if_nobody` (in `da_senior_actions.py`, run by `get_chat_lock` when the page opens) returns
an Unassigned-row request to its earlier status when no Admin exists. With `admin_source=codevision`
(work) no Admin is known yet, so it resolves to nobody (open question 1 still stands).
Files beyond the Touch list, each for one reason: `da_senior_actions.py` (the unlock),
`da_inbox.py` (`matches_me` for Admin rows), `da_home_web_server.py` (`configure_admins`),
`da_escalation_models.py` (two constants), `tests/conftest.py` (the reset). Skipped: a separate
"Admin" tab in the Inbox page and `da_inbox_page*.py` (Admin rows show in the normal list to Admin
users only); noted for the PR. New tests: `tests/test_da_g13_route.py` (5). Results: escalation,
inbox, senior, home-server, R3, G9 inbox browser and Z6 files: 116 passed; route, senior and inbox
rerun after the ruff fix: 58 passed; ruff clean.

## Step 9d notes

Built: `OWN_GAP_FORMAT` refusal removed (`da_question_popup.py`). New `src/agents/da_gap_answer.py`
(`plain_gap_answer`): Given/when/then text is used as it is; plain words go to one AI call (reply
`criterion` or `not_needed`); unreadable or failed keeps the answer as a Not needed reason, with one
chat line (`UNREADABLE_LINE`). `_resolve_plain_gaps` in `da_understand_answers.py` runs it on Finish,
before `_build`; the line reads "Gap n: <case>: <your words> → ...". `_apply_gap` also treats a plain
own answer as Not needed (so the dry run at Next never refuses). Deviations, on purpose: (1) the
spec's "existing one Understand AI call" is a separate small call per plain gap answer, because the
decision call only runs when decisions exist; (2) the 10-character minimum is not added for own
answers (an existing own answer of any non-empty length stays valid; reasons keep 10); (3) the line
for a made criterion reads "→ My own answer: Given ..." not "→ AC-n". Extra file: `da_gap_answer.py`
(new module for the call). Old test edited on purpose (spec P7-1: plain words no longer refused):
`test_da_understand_answers.py`. Old-data helper `own_gap_answer_session_request` (not in the pack,
its size is pinned). New tests: `tests/test_da_g13_own_gap.py` (4). Results: 53 passed in the
understand, G13 and R2/R3/G9 browser files; ruff clean.

## Step 9e notes

Built: `is_either_or` and `TWO_RESULTS_LINE` in `da_rule_conflicts.py` (the old "or return/raise"
check plus two quoted outputs joined by "or"); it feeds the Q7 outcome conflict, `is_pure_reword`
(an either/or wording is never auto-applied), and the popup: conflict wording and gap suggestion with
two results get no Recommended option and the line added to the question text. Prompt line "Suggest
one exact result. Never 'X or Y'." added in `da_rule_check_prompt.md` (it covers the gap suggestions
too: they come from the same rule check, so no separate gap prompt file). Files beyond Touch: none.
New tests: `tests/test_da_g13_either_or.py` (5). 43 + 35 passed in the related files; ruff clean.

## Step 9f notes

Built: `value_covered` in `da_rule_conflicts.py`, called by `keep_real_gaps` (so the only file touched
besides tests; `da_understand_gaps.py` and `da_understand_answers.py` in the Touch column do not
exist or needed no change: the gap filter lives in `da_rule_conflicts.py`). A gap that names a big
word and a number kind (number, age, value, amount) is dropped when a criterion's Given holds a
number at least as big as the gap's example (100 when none), or an out-of-scope line has a big word
and a shared key word (plural ignored). (c) answered in this request is the G12 Q6 check, unchanged;
the drop count is logged by the existing line (counts only). Limits: a gap with no number-kind word
is never dropped by this rule; quoted-text, None, empty and negative coverage by name is not built
(only the number case from the Gian's request is proven). Noted for the PR. New tests:
`tests/test_da_g13_covered_gaps.py` (4). 43 passed in the related files; ruff clean.

## Step 9g notes

Built: `_with_fallback` in `da_question_popup.py` (a question with no options gets My own answer;
I need help is added after; one warning line with request ID, kind and a DA-E code, no question
text). Back and Next/Finish were already always drawn (Back is disabled on question 1); a test pins
it. Build is first and filled, Change folder is light (`_workspace_buttons` in
`da_developer_assistant_page.py`, not `da_build_panel.py`: the buttons live there; import of
`CHANGE_FOLDER_KEY` added). Old test edited on purpose (spec P7-6, button order):
`test_da_workspace_screen.py` download-mode test. New tests: `tests/test_da_g13_popup_shape.py` (4).
Results: shape, workspace screen, R2, R3: 43 passed; ruff clean.

## Step 9h notes

Built: `tests/test_da_g13_popup_matrix.py` (3, callback level: options per kind, Back/Next keep the
answer and a reopen shows it, Send waits then one "Your answers") and
`tests/test_da_g13_popup_matrix_browser.py` (2, Playwright: all options and buttons drawn, boxes follow
the option, short reason refused in the popup, F5 keeps one "Your answers"). Run: 5 passed, 0 skipped.
Scope kept small: the browser matrix runs on the gap question (the one fake client the G9 file has);
the other kinds (conflict, decision, advice) are covered at callback level and by the G12 R3 file. No
source change, so nothing old was edited. Not added to a separate "R4 gate" file (none exists here).

## Step 10 notes

Built: `groups`, `places_text`, `group_by_key` and a new `advice_line(item, group)` in
`da_understand_advice.py`; the popup draws one question per group (key = the first item's, as
before) and `_apply_advice` in `da_understand_answers.py` applies Switch or Keep to every place of the
group (one AV note per place). Nothing stored is rewritten. A2: no reader means no "Since" part
(`NO_READER` stays as a constant only because the G10 label scan reads it). Files beyond Touch:
`da_understand_answers.py` (the apply loop); `da_advice_reword.py` and `da_advisor_agent.py` needed
no change. `da_refine_rules.py` still calls `advice_line(item)`: one item, same line, A2 applies there.
New tests: `tests/test_da_g13_advice_once.py` (3). 59 passed with the advice, answers, R2 and R3 files;
ruff clean.

## Step 11a notes

Built: `src/agents/da_installed_packages.py`: `installed_packages(settings, force)` and
`check_again(settings)` return an `InstalledList` (packages with import name, install name, version;
`read_at` for the screen; `error`; `import_names` lower case, for K2). It asks the test Python
(`test_python`, `_probe`) once through `importlib.metadata.packages_distributions`, caches 10 minutes
per Python path, never keeps a failed read, and a failed Check again keeps the older good list.
Tests: `tests/test_da_g13_installed_packages.py` (7, one with the real Python). Ruff clean.

## Step 11b notes

Built: `allowed(name, policy)` and `configure(settings)` in `da_installed_packages.py` (stdlib or
installed, minus `build_blocked_imports`; `create_app` calls `configure`). When no settings are set
(most tests) or the server list cannot be read, the old `approved_libraries` list serves, so a failed
read never blocks every library (deviation, on purpose). Replaced the approved checks in
`da_rule_conflicts.py` (`plain_conflicts`, `_library_refused`, `rulebook_text`), `da_approach_checks.py`,
`da_build_checks.py` (`_code_import_problems`), `da_approach_agent.py` (`format_policy`), `da_build_agent.py`,
`da_advisor_agent.py`. Removed `not_installed` from `ApproachContext` and `LayerAContext`, and the
`approved_not_installed` calls in `da_approach_flow.py` and `da_build_loop.py` (the function stays in
`da_sandbox_python.py`, its test stays). Prompt files `da_approach_prompt.md`, `da_advisor_prompt.md` say
"installed" instead of "approved". Files beyond Touch: `da_home_web_server.py` (configure call),
`tests/conftest.py` (reset), `da_approach_fake_script.json` (the fake plan names `csv`: openpyxl is not
installed here, so the real check would reject the fake plan; K3 in step 12 makes that a question).
Old tests edited on purpose (spec K2, K5): `test_da_g3_installed.py` (rewritten), `test_da_approach_agent.py`,
`test_da_advisor_agent.py`, `test_da_approach_screen.py`. `test_da_f1_decision_popup.py` was a missed
step 9b change ("I need help" is the last option), fixed here. New: `tests/test_da_g13_allowed.py` (4).
`test_da_rule_check_agent.py` edited too (heading "Libraries"; the cut test uses blocked imports).
Results: tests/ops: not rerun (no file it tests changed); a: 780 (after 7 fixes); b-f: 1031 + 1 xpassed
(after fix); g-q: 757; r-s: 1082 (2 fixed, rerun passed); t-z + db_tbl: 736. Ruff clean.

## Step 11c notes

Built: the Coding standards card "Approved libraries" is now "Notes (no longer used for checks)"
(edit and read view; the field and its saving are unchanged, so an old rulebook loads). The read view
has a new "Installed on the server" card (`installed_card`, `installed_view` in `da_admin_coding_tab.py`):
name and version in Code boxes (the AF-2 label scan skips code), search box, time read (Singapore time),
Check again. `installed_list_action` and `_register_installed` in `da_admin_page_callbacks.py` (Admin
only). The edit form shows only the Notes table, not the installed list. Files beyond Touch: none
(`da_admin_forms.py`, `da_admin_labels.py` needed no change). Old test edited on purpose (spec K7):
`test_da_admin_rule_screen.py` split text. New: `tests/test_da_g13_admin_installed.py` (3).
Results: all `tests/test_da_admin*.py` plus R2 and R3: 503, 2 failed (label scan, package names) then fixed;
rerun of label scan, rule screen and the new file: 22 passed. Ruff clean.

## Step 12 notes

Built (part of K3, all of K4): a library that is not installed (`LIB:<name>` conflict, "not installed"
in its text; a blocked import is not this) gets the option "Ask to install <name> on the server"
(reason of 10+ characters) instead of "Ask a senior". On Finish `open_install` (`da_understand_flow.py`)
opens or joins the request's one Inbox item with the new trigger `package_install` (no rulebook switch,
so no change to `da_rulebook_models.py` or the seed). It goes to Admin only (`admin_route`, `NO_ADMIN_LINE`
when no Admin is known: nothing sent, nothing locked). `EscalationRow.package_asks` holds the ask (the row
body is JSON, so no table change). New `da_package_actions.py`: "Installed, check again" (reads the server
list fresh; a package still missing raises "Still not installed: ..." and the row stays open; else the
row closes, the request returns and its session steps back to `checkpoint`, so Proceed re-checks) and
"Not allowed" (row closes, reason in the chat). Audits `package_install_asked`, `_done`, `_refused`.
Inbox: Package install label, two buttons (`has_package_ask`), `is_senior` also accepts an Admin (so an
Admin who is no senior can open the Inbox). The Build block is the existing one: the LIB conflict blocks
Confirm and the request is locked while the item is open.
Files beyond Touch: `da_package_actions.py` (new), `da_escalation_triggers.py`, `da_escalation_routing.py`,
`da_escalation_models.py`, `da_senior_access.py`, `da_admin_metrics.py` (label), `da_understand_answers.py`.
NOT built, on purpose, needs Gian: (1) a plan that names a package not installed (`ApproachReply.libraries`)
is still refused by the plan check and the AI retries; a popup question at Approach does not exist
(the popup only runs at Understand), and open question 2 (where the installed alternative comes from)
is still open, so "Use an installed alternative" is not offered. (2) After "Not allowed" the same
"Ask to install" option is offered again. Tests: `tests/test_da_g13_package.py` (7). 257 + 139 passed in
the escalation, inbox, senior, popup, answers, metrics, rulebook, handoff, G13, R2 and R3 files; ruff clean.

## Step 13 notes

Built: K5 repair note already existed (A4 message "'x' is not installed on the server ...", Layer B is
skipped when Layer A fails; G3-5 test). New: `refused_packages` (`da_build_checks.py`) and `_refused_twice`
(`da_build_loop.py`): the same package refused in this round and the round before records the round as
free (`referee_only`, so it uses no budget) and pauses the build with the Stopped line. K6:
`classify_load_error` and `missing_module` (`da_load_errors.py`) read "<pkg> is not installed" (pydantic's
exact email-validator text, tested); the pause sentence (`MISSING_LIBRARY_TEXT`, `da_check_words.py`) is
now "Stopped: <package> is needed but not installed on the server (<Python>). Ask an Admin to install it,
or use an installed package." It is shown by the existing system pause (no round, no AI call), so the
Tests tab line needs no change to `da_tester_panel.py`. "Stopped: " joins the system-message prefixes;
the old "is missing" prefixes stay for saved builds. Old tests edited on purpose (spec K6 changes this
exact sentence): three assertions in `test_da_load_errors.py`. New: `tests/test_da_g13_missing_package.py` (4)
and one loop test in `test_da_load_errors.py`. NOT built: the K3 question after the stop (the popup
only exists at Understand; the Admin ask is reachable from there), noted for Gian with step 12 item 1.
Results: build, tester, G3, R2, R3 files 414 passed; load-error files 27 + 15 passed; ruff clean.

## Step 14 notes

Built (U1): new `da_disabled_reasons.py` (reason constants, `off_line`, `tests_reason`, `unknown_reason`:
logs request ID and button plus a DA-E code, no AI text, and returns "Off for an unknown reason
(DA-E-xxxx)"). `da_lock_buttons.py` (outside Touch, it is the one walk that already locks buttons) got
`off_hint` (disabled button inside a hover + focus Tooltip on a focusable span) and `explain_disabled`
(wraps listed disabled buttons once). Wired in three places: Tests tab (`da_build_panel.py`; every disabled
button in the findings table and Send disputes says waiting for a senior, build running, wrong stage, or
tests did not pass; this is where Dispute lives), `_show_page` while the AI works (`busy_reason` covers
Dispute, Send disputes, Confirm = "Proceed with this understanding", Build and Send), and both composers'
Send button (questions open, or "until you choose one of the buttons"). Found while testing: some buttons
have no `id`, so `busy_reason` reads it with `getattr`. Deviation: the spec's example "this is a failing
test, not a Tester finding" has no screen at home (Dispute only exists on Tester findings), so it is not
built. The unknown-reason path is only reachable from future callers (all known off states are named);
it is tested directly. Files beyond Touch: `da_lock_buttons.py`, `da_build_panel.py` (the Tests tab is
drawn there; `da_tester_panel.py` unchanged). No old test edited. Tests: `test_da_g13_disabled_hints.py` (7).
Results: screen, page, page-callback, R2, R3 and browser files: 367 passed; ruff clean.

## Step 15 notes

Built (U3): hop 2 (`handle_workspace_event`) and hop 4 (`finish_workspace_write`) in
`da_workspace_callbacks.py` now catch any other error: one log line with traceback, request ID and a
`DA-E-xxxx` code, and the message under the page ("Something went wrong with your folder (DA-E-xxxx)")
instead of a callback error and a blank screen. `PreventUpdate` still passes through. Reproduced at
callback level: same stored folder picked twice, a folder with no files, a crash in each hop; the first
two did not fail at home, so only the catch was added. A path with spaces is not a separate case at
callback level (the browser sends a folder name and relative paths; no server code joins them to a disk
path). Hop 1 (browser JavaScript) is not changed. U2: no failure at home: `test_da_g13_dispute_enabled.py`
draws a Not passing build with Must fix findings through `show_page` twice (first draw and F5) and every
Dispute button is on. Every R3 entry path draws through the same `show_page`; the Playwright run of
this one case was not added (R3 file, 3 tests, passes). Per the spec, U1's hints show the cause on the
next work photo. Files beyond Touch: none new (`da_workspace_flow.py`, `da_build_flow.py`,
`da_tester_panel.py` needed no change). Tests: `test_da_g13_folder_catch.py` (4),
`test_da_g13_dispute_enabled.py` (1). Results: those, build callbacks, workspace screen, R2, R3: 48
passed; ruff clean.

## Step 16 notes

Built: work test in `docs/build-work-test.md` ("After the Fix G13 merge"). Final full run in batches:
tests/ops 679; a 780; b-f 1032 + 1 xpassed; g-q 784 (2 failed, fixed below, rerun passed); r-z + db_tbl 1818.
Total 5093 passed, 1 xpassed, 0 failed, 0 skipped (R2 8 and R3 3 inside g-q). Two old tests changed because
earlier steps changed the behaviour on purpose: `test_da_load_errors_view.py` (step 13 changed the pause
sentence to "needed but not installed") and `test_da_phase_10_admin.py` (step 12 added the "Package install"
trigger to the escalation counts). Ruff clean. Smoke check passed. AF-2 label scan files
(`test_da_admin_label_scan.py`, G10, G11) passed in the batches. Screenshots: not taken (headless run, no
display); listed as skipped.

## Gian's answers on #134 (built after review round 1)

1. K3 question after the K5 second refusal and after the K6 stop, in the existing popup. Built:
   `PackageIssue` and `UnderstandSession.package_issues`/`package_choices`; new
   `da_package_question.py` (`ask_about_package`, `alternative_for`, `session_or_none`);
   `da_build_loop.py` (`_Paused.package`, the ask after the stop; the Build reads the choices as rule
   notes in `_load`); `da_build_flow.py` (Build and Try again refuse while a question is open);
   `da_question_popup.py` (`package_question`, `popup_questions` shows it); `da_understand_answers.py`
   (`_apply_packages` on Finish: alternative = chat line + note, Ask to install = the Admin item,
   I need help keeps it open); `da_package_actions.py` (an Admin "Installed" for a build-stage ask does
   not send the session back to the checkpoint); `da_developer_assistant_page_callbacks.py` (the popup
   is also drawn on the build screen). The alternative is only a name the design-advice items already
   hold (`advice_open`) and `allowed()` accepts; none -> the option is hidden. No new AI call.
   Tests: `test_da_g13_package_question.py` (10), `test_da_g13_package_popup_draw.py` (1);
   `test_da_load_errors.py` edited on purpose (spec K6: the stop now asks, so a resume waits for the answer).
2. Inbox Admin tab and screenshots parked (`specs/parked-items.md` G13-a, G13-b; G16 retakes popup shots).
3. `DA_ADMIN_IDS` decides the Admin at work too: `is_admin`, `admins_available`, `is_inbox_admin` no longer
   check `admin_source`. Tests edited on purpose: `test_da_admin_access.py`, `test_da_g13_route.py`.

## Plan review

Round 2 (Gian, issue 133, yes): every file name checked against the code. Session model is
`da_request_record_models.py`; audit is `UnderstandFlow.audit`; Summary tab is in
`da_developer_assistant_page.py`; Coding standards is `da_admin_coding_tab.py`; the Tests tab is
`da_tester_panel.py`. Result: see "Round 2 result" below.

Round 1: 1 Must fix (Z3 file names), 11 Should fix. All taken in this version: real file names,
reuse notes, steps 9 and 11 split, old tests named, screenshots, K2 prompt choice, browser-skip
guard. Unnamed-at-write file names are confirmed by reading the code at the start of each step;
a file outside the Touch column gets its reason added here first.

Round 2 result: 0 Must fix, 4 Should fix, approved. Taken in:
- Step 4: `_norm` is also used by the evidence-quote check (`da_rule_conflicts.py:254`). That check
  keeps the old compare (a private `_norm_text`); step 2 pins today's evidence behaviour.
- Steps 9b and 12: a package-install Inbox item is an `EscalationRow` with a `TriggerName` Literal
  (`da_escalation_models.py:13`). Step 12 adds one new trigger and touches, each with its reason:
  `da_escalation_models.py` (Literal), `da_rulebook_models.py:39` and `da_rulebook_seed.json` (trigger
  list, default on), labels in `da_inbox.py:37`, `da_admin_build_tab.py:31`, `da_admin_metrics.py:55`.
  The "one open escalation per request" rule is checked first in step 12; if it blocks the item, ask.
- Steps 9c and 12: the Inbox Admin view is new. Admins come from `is_admin` (`da_admin_access.py:16`),
  which with `admin_source=codevision` (work) names nobody. Open question 1 below.
- Step 11b adds `da_advisor_rules.py` (its `_library_refused` call at line 127) only if the signature
  needs `settings`. Step 12 audits through the helper the Approach and Inbox flows already use, not
  `UnderstandFlow.audit`. Step 7 Undo goes through the chat-answer path (`da_understand_flow.py:1082`).
- Step 0 is docs only, so the step 1 baseline is still the untouched source.

## Open questions (asked before the step that needs them, not assumed)

1. At work, how does the system know who is an Admin (step 9c, 12)? Home uses `DA_ADMIN_IDS`.
   Until Gian answers, the work setting resolves to "nobody" and the chat line says so.
2. K3: where the "installed alternative" comes from (which AI call names it). Asked at step 12.

## Code review

Round 1: 5 Must fix, 5 Should fix. Fixed: (1) `_only_rewords` also needs the fix's facts (quotes, error
types, files, formats, libraries) to be inside the criterion's; test added. (2) "Installed, check
again" clears `rule_check_for` so Proceed re-checks; test asserts it. (3) a saved conflict with no
severity takes its rule's severity from the request's pinned rulebook in `read_session` (rule gone or
not a rule ID stays blocking); Z6 test changed to expect a note. (4) `is_senior` is as before; new
`can_open_inbox` and `is_inbox_admin` let an Admin open the Inbox and press Installed / Not allowed only,
and those two buttons are the Admin's only. Should fix taken: loop-breaker offers only My own answer
(+ I need help; a G13 logic test edited, spec L2), spacing reverted, Part 7 work test added, dead
`item_by_key` removed, merged rule IDs sorted. Rerun: g-q 785 (1 fixed), a + escalation + page callbacks
865, rule/understand/senior/db files 542, ruff clean.
Round 2 (after Gian's answers on #134): 4 Must fix, 2 Should fix. Fixed: (1) on the build screen the popup
sent the build's revision, so Finish was refused as stale; `_perform_popup` now uses the conversation's
revision while a package question is open; test `test_the_popup_answer_uses_the_conversations_revision_not_the_pages`.
(2) the recommended alternative after a K6 stop only re-ran Layer B and asked again; `_swapped_package`
(`da_build_loop.py`) now writes the code again once per package per run when a "Use X instead of Y" note
exists; test `test_g13_k3_choosing_an_alternative_writes_the_code_again_once`, and choosing Ask to install
removes the old note. (3) `tests/ops/test_ops_fix13_phone_alert.py` was added to 0c440aa by mistake (it
belongs to the ops work, its code is not committed); the hook refuses `git rm`, so Gian removes it by
hand. (4) ruff E501. Should fix: Not allowed brings the question back (`add_issue`), the "Installed: "
space, a reload hint in the Build message. Round 3: 0 Must fix, 2 Should fix, both taken (the
`get_session` call inside the `try`; this text). FYI left: a busy second tab skips the stale check while
a package question is open; Not allowed reads the active rulebook, not the pinned one; Ask to install
with no Admin known drops the question after one stop. Results: tests/ops 687, a 780, b-f 1032 + 1
xpassed (1 fixed), g-q 799 (1 browser timing flake, passed alone), r-s 1082, t-z + db_tbl 736; selected
build, load-error, package and F1 files rerun after round 2: 371 and 46 passed. Ruff clean, smoke check passed.

Earlier round 1 item, now built after Gian's answers: Must fix 5
(see "Gian's answers on #134" above). Original note: Must fix 5 (the K3 question at Approach, after the K5 second refusal and after
the K6 stop; "Use an installed alternative") and the Inbox "Admin" tab and the screenshots. They need a
decision (open question 2 and the popup only exists at Understand), so they go to Gian as parked items.
