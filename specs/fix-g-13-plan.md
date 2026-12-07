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

Filled in by step 1: full pytest counts, R2 counts, R3 counts. Red before any G13 code = stop,
open `needs-gian`.

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** CLAUDE.md "Current phase" names Fix G13 (spec, plan, branch, PR into `auto/phases-7-10`), G12 marked merged (PR #132); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 green baseline.** Run full pytest, R2, R3 on the untouched branch; write counts above. No code change | this plan | counts in plan |
| 2 | **Z2 characterisation tests.** Map each named behaviour to an existing test (G9-1..6, G9-9..9e, G10-1..12, G10-18, G10-19, G12 Q-1..Q-8, G5-15, G5-16, G5-19, G5-20); write a passing-on-untouched-code test for each gap in one new file. Also pins: CHARTER, LIB, ZONE, CONSISTENCY conflicts block Confirm; blocked imports refused. Table behaviour -> test in Notes | `tests/test_da_g13_pinned.py`, this plan | green on untouched source |
| 3 | **Z6 old-data pack rows** by plain `INSERT`: open conflict with no `kind`/`severity` (new reading tested in step 6); duplicate advice items (step 10); rulebook version with `approved_libraries` (step 11); request locked waiting for nobody (step 9, Q5). Tests here only assert today's reader copes | `tests/da_old_shapes.py`, `tests/test_da_g13_old_shapes.py` | green |
| 4 | **L1 numbers keep their sign.** `_norm` keeps sign, dot, exponent inside numbers and compares numbers as numbers; other text unchanged | `src/agents/da_rule_conflicts.py`, tests | G13-1, G13-2 |
| 5 | **L3 + L2.** `"rule": "LOGIC"` accepted in the reply and `_rule_exists`, prompt sentence added, chat line "may expect the wrong result", LOGIC blocks. Session keeps per-criterion answer history (old sessions default empty, one-line test); a fix that puts back a replaced value gets no Recommended option | `src/agents/da_rule_check_agent.py`, `da_rule_conflicts.py`, `da_understand_rules.py`, `da_understand_answers.py`, `da_question_popup.py`, `src/pydantic_classes/da_understand_models.py` (if the session model holds it), tests | G13-3, G13-4 |
| 6 | **L4 + L6 + L5.** Same item + same fix -> one question naming every rule; drop "complies" and same-meaning rewording (80% overlap); only counts logged, test that the log line holds no AI text. Should fix/FYI rule conflicts become Rule notes (Summary tab; passed to Approach, Build, Tester) and never block; CHARTER, LIB, ZONE, CONSISTENCY, LOGIC still block; old conflicts with no kind/severity read as RULE with the rule's severity or Must fix | `da_rule_conflicts.py`, `da_rule_check_agent.py`, `da_understand_flow.py`, Summary layout, Approach/Build/Tester prompt inputs, tests | G13-5, G13-6, G13-7 |
| 7 | **L7 auto reword.** Plain-code compare of old vs new criterion; pure wording change applied without a question; chat line with Undo; Undo restores the old text as a normal question; audit `auto_reword` | `da_rule_conflicts.py`, `da_understand_flow.py`, `da_understand_rules.py`, chat layout, tests | G13-8 |
| 8 | **Q1 + Q2.** Each question built from one object held by ID; recommended answer stored on draw; Next/Finish accept it. A callback-level test (no browser) plus the Playwright test; evidence must show the browser run was not skipped | `da_question_popup.py`, `da_question_popup_layout.py`, `da_question_popup_callbacks.py`, tests | G13-9, G13-10 |
| 9a | **Q3 everything in the popup.** Design advice, purpose, decisions, gaps, conflicts in the popup; Switch/Keep chat buttons gone | `da_question_popup.py`, `da_question_popup_layout.py`, `da_question_popup_callbacks.py`, `da_understand_advice.py`, `da_understand_flow.py`, tests | G13-11 |
| 9b | **Q4 I need help.** On every question with optional note; one batched Inbox item on Finish | popup files above, `da_escalation_flow.py`, `da_inbox.py`, tests | G13-12 |
| 9c | **Q5 escalation route.** Senior -> backup -> every Admin -> nobody (nothing sent, nothing locked, chat names the capability); a request locked for nobody unlocks on open | `da_escalation_routing.py`, `da_escalation_flow.py`, `da_inbox_page.py`, `da_inbox_page_callbacks.py`, `da_understand_flow.py`, tests | G13-13, G13-14 |
| 10 | **A1 + A2 advice once.** Merge items with the same `asked`/`suggest` (case-insensitive) when drawn, nothing rewritten; no "Since" part when `output_consumer` is empty | `da_understand_advice.py`, `da_advice_reword.py`, `da_advisor_agent.py`, tests | G13-15 |
| 11a | **K1.** New `src/agents/da_installed_packages.py` over `test_python`/`_probe`, 10-minute cache, Check again | new module, tests | unit tests with a fake Python |
| 11b | **K2.** `allowed(name)` = stdlib or installed, minus `build_blocked_imports`. Replace the `approved_libraries` checks in `da_rule_conflicts.py`, `da_approach_checks.py`, `da_approach_agent.py`, `da_approach_flow.py` (line 1109), `da_build_checks.py`, `da_build_loop.py` (line 1027), `da_build_agent.py`, `da_advisor_agent.py`. Prompts no longer list all installed packages: they list the allowed names the request uses plus a line "any installed package or the standard library is allowed" (no open question: bounded size). `da_rule_impact.py:157` and `da_admin_overview.py:288` stay as they are on purpose (impact work is G14) | the files named, tests | G13-19 |
| 11c | **K7 + notes.** Coding standards shows the rulebook field as "Notes (no longer used for checks)" and the read-only "Installed on the server" list (name, version, time read, search box, Check again) | `da_admin_page.py`, `da_admin_page_callbacks.py`, `da_admin_forms.py`, label constants, tests | G13-20 |
| 12 | **K3 + K4.** Collect package names from plan, decisions, criteria; not allowed -> popup question; Build blocked while open; Ask to install -> Admin Inbox item (no Admin at all: nothing sent, line names it); Installed-check-again and Not allowed (alternative question again); audits `package_install_asked/done/refused` | `da_approach_flow.py`, `da_question_popup.py`, popup layout/callbacks, `da_inbox.py`, `da_inbox_page.py`, `da_inbox_page_callbacks.py`, audit constants, tests | G13-17 |
| 13 | **K5 + K6.** `_code_import_problems` checks K2 (repair note, tests not run, twice -> K3 question, no round used); `classify_load_error` gets a pattern for "<pkg> is not installed" (pydantic's email-validator message has no "No module named") with a test of that exact text; stops before the next round; Tests-tab line | `da_build_checks.py`, `da_build_loop.py`, `da_load_errors.py`, Tests tab layout, tests | G13-16, G13-18 |
| 14 | **U1.** Reason constants; hover/focus hints on Dispute, Send disputes, Confirm, Build, Send; unknown reason logs request ID + button and shows "Off for an unknown reason (DA-E-xxxx)" | layouts and callbacks owning those buttons, a constants module, tests | G13-22 |
| 15 | **U2 + U3.** U2: callback-level test plus Playwright run of a Not passing build with 2 Must fix, no lock, every R3 entry path and after F5. U3: folder-pick callback (`da_workspace_callbacks.py`, `da_workspace_flow.py`, `da_build_flow.py`) and callbacks it triggers get the G12 P2 catch; reproduce with the same stored folder, a missing folder, a path with spaces; fix what fails. Nothing failing at home: U1 makes the next work photo show the cause (stated in the PR) | files named, tests | G13-21, G13-23 |
| 16 | **Part 6 close-out.** `docs/build-work-test.md` work test; AF-2 label scan; screenshots (popup, Rule notes, package question, Coding standards, a disabled-button hint); full pytest, ruff, smoke check; code review (max 3 rounds, with the Z5 question) written below; PR into `auto/phases-7-10` with `--body-file` | `docs/build-work-test.md`, tests | G13-24, evidence pasted |

## Notes

Old tests this spec changes on purpose (named when met; Z4): Switch/Keep advice chat-button tests
(Q3, spec line Q3); Unassigned escalation tests (Q5); "approved but not installed" Layer A message
and approved-library conflict tests (K2/K5). Each is listed here with the spec line when edited.
Unclear points are asked, not assumed. A step too big continues on the same branch (SO-3).

## Plan review

Round 1: 1 Must fix (Z3 file names), 11 Should fix. All taken in this version: real file names,
reuse notes, steps 9 and 11 split, old tests named, screenshots, K2 prompt choice, browser-skip
guard. Unnamed-at-write file names are confirmed by reading the code at the start of each step;
a file outside the Touch column gets its reason added here first.

## Code review

(to be filled)
