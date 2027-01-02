# Fix G51 plan: no wrong "Switch" offer, and no outdated "Phase" texts

Spec: `specs/fix-g-51.md` (v1.0, 2 Jan 2027, with Part 0 that Gian added the same day). Branch `phase-g-fix-51`, cut from `origin/main` at d4e664b (the merge of G50, PR #249).
Built in a cloud workspace, because Gian's laptop is off. Commit subjects "G51 step N". The PR goes into `main`, and Gian merges it himself. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start.** The last merged PR is #249 (`phase-g-fix-50`) at d44dc10: pull_request run 52480250752 success, push run 52480238370 success. Both ran on 29 December. Since 1 January three tests are red on the same code (Part 0). In this workspace, before any change: `ruff check .` says "All checks passed!" and the smoke check says "Smoke check passed."

**The lists of the spec against the code.** Every listed item exists, at the lines the spec names:
- The offer line: `da_enhance_flow.py:724`. The two buttons: `_switch_offer_buttons`, `da_developer_assistant_page.py:359`, drawn when `switch_offer` is True.
- T1 to T10: all found with a search for "Phase" and a number, and for "later phase".
- Health numbers, Escalations line: `da_admin_metrics.py:301`.
- T3 is a warning of the plan, shown in "Libraries and zones" on the Approach tab (`da_approach_panel.py`), not a chat line. The words change as the spec says.
- T10: `BUILD_LABEL` of `da_workspace_flow.py` is used nowhere. `da_build_flow.py:133` and `da_developer_assistant_page.py:177` each have their own constant of the same name, which stay.

An `ast` search of the whole of `src/` finds 15 texts a person can read with "Phase" and a number, or "later phase": the 14 of T1 to T3 and T5 to T10, and "Coming in a later phase" on the card "Review my code", which stays. So the table of the spec is complete for these two wordings. Three texts with "in this phase" were found later, see "Seen, not changed".

## Design

**Part 0.** The app makes the year of a request ID from the clock in Singapore time (`_next_request_id` in `db_tbl_da_requests.py:241`). The three tests read the year the same way, with the app's own `SINGAPORE_TIME`, in one small helper, `request_year()` in the new file `tests/da_year.py`. So they also agree with the app in the 8 hours in which GitHub (UTC) still has the old year. Nothing in `src/` changes.

For Y2 the whole suite, browser tests included, runs once in the cloud on the untouched code of d4e664b. Every failure is looked at: a typed year is fixed in step 1, and a failure of the cloud workspace itself is left alone, as the spec says. The GitHub run of step 1 is the second check.

Five more test files do not fail, but look for the folder of a 2026 request while the request is now one of 2027, so they no longer prove what they say (plan review round 2). They get the same helper. Other typed 2026 values are fixed samples that do not depend on today, and stay.

Failures of the cloud workspace, left alone and checked on the GitHub run (from the spec): `test_da_g37_packages.py` (2), `test_da_g39_admin_line.py`, `test_da_g39_build_tab.py::test_t7` and `::test_c6`, `test_da_g41_tab.py`, `test_da_g42_tab.py`, `test_da_enhance_e2e.py::test_9_50`.

**Part 1.** One small helper in `da_enhance_flow.py`, `_is_enhance_request(settings, request_id)`: True when `read_enhance_state` finds a state. `maybe_offer_switch` returns None for such a request (P1), before it searches. `has_open_offer` is False for it (P2). `submit_form` does not change (P3).

A request that came from card 1 through "Switch to Enhance or fix" gets its Enhance state in that same click. It was never offered a second time, because its history already holds the first offer. So nothing changes for it.

**Part 2.** Only the words change, as in the table of the spec. No shared constant for the sentence of T1: each file keeps its own line, as today (Z3, no tidy-ups).

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `tests/test_da_smoke_check.py` and the five files of Part 0 | only the constants inside each file change; nothing imports them | no |
| `maybe_offer_switch` | `da_understand_flow.py:448`; `da_smoke_check.py:612`; tests `test_da_enhance_flow_find.py:367, 397, 409`, `test_da_b1_no_index.py:41` | no: same arguments and same result type. The smoke check and the tests use card 1 requests |
| `has_open_offer` | `da_developer_assistant_page_callbacks.py:685, 699`; tests `test_da_enhance_switch_screen.py:49, 79, 90` | no: the page draws the buttons only when it is True |
| `HELP_LINE` (T1) | `da_enhance_help.py:70`, `da_refine_help.py:116`; tests `test_da_enhance_help.py`, `test_da_refine_help.py`, `test_da_refine_revision.py:314, 345`, `test_da_enhance_flow_find.py:352`. `da_refine_questions.py:34` has its own constant of that name, which stays | no: they read the constant |
| `da_build_flow.escalate` (T1) | `da_build_flow.py:325` (Get help), `da_tester_flow.py:165` (Dispute, so its chat line changes too); tests `test_da_build_flow_exits.py:215, 230`, `test_da_build_flow_start.py:101`, `test_da_load_errors_view.py:122`, `test_da_build_loop.py:399`, `test_da_load_errors.py:273`, `test_da_handoff_flow.py:195`, `test_da_tester_*` | no |
| `da_workspace_flow.request_help` (T1) | `da_developer_assistant_page_callbacks.py:1192`; tests `test_da_workspace_flow_exits.py:89, 101, 117, 137`, `test_da_workspace_flow_write.py:161` | no |
| `da_approach_flow.request_help` (T1) | `da_developer_assistant_page_callbacks.py:1229`; tests `test_da_approach_flow_gate.py:68, 103, 117, 154`, `test_da_approach_flow_tests.py:261`, `test_da_approach_flow_choices.py:234`, `test_da_approach_screen.py:333`, `test_da_admin_metrics.py:289` | no |
| `escalate_discovery` (T2) | `da_developer_assistant_page_callbacks.py:1258`; tests `test_da_discover_flow_finish.py:75, 90, 111, 140, 152, 161, 190`, `test_da_approach_screen.py:348`, `test_da_developer_assistant_page.py:421` | no: line 83 of the first test looks for "senior developer will pick this up", which stays |
| `compute_warnings` (T3) | `da_approach_flow.py:1471`; tests `test_da_approach_checks.py:242` to `306`, `test_da_g30_approach.py:41`, `test_da_enhance_discover.py:185, 199`, `test_da_approach_flow_start.py:124`, `test_da_approach_screen.py:95, 102` | only the test at 242 (on the list of the spec). `da_approach_panel.py:111, 284` look for the start of the warning, "Not found in Discover", which stays |
| `render_home` (T4) | `da_developer_assistant_page_callbacks.py:787, 788`; tests `test_da_developer_assistant_page.py:40, 56, 66` | no |
| `da_approach_flow._ask_for_help` (T5) | `da_approach_flow.py:331, 438, 481` | no |
| `da_understand_flow._record_decision` (T5) | `da_understand_flow.py:1406` | no |
| `NO_CRITERION_MESSAGE` of `da_approach_checks.py` (T6) | `da_approach_flow.py:34, 1276`; tests `test_da_approach_checks.py:402`, `test_da_approach_flow_tests.py:173`. `da_understand_rules.py:51` has its own constant of that name, which stays | no |
| `_scan_text` (T7) | `da_workspace_flow.py:289`; test `test_da_workspace_flow_rescan.py:52` | only the test (on the list of the spec) |
| `_wrong_status_message` (T8) | `da_build_flow.py:1064` | no |
| `_escalations` (T9) | `da_admin_metrics.py:156`; test `test_da_phase_10_admin.py:124` | only the test (on the list of the spec) |
| `BUILD_LABEL` in `da_workspace_flow.py` | nowhere | goes |
| `APP_VERSION` | `da_scorecard_job.py:157`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87` | no: they read the constant |

## Tests

New file `tests/test_da_g51_offer_and_texts.py`. Made-up data, the fake AI, no browser.

| Test | How |
|---|---|
| G51-1 | A "Change an existing program" request goes through find, confirm, freshness and the form, with a search index that does find the program by name. After Submit: no `switch_offered` event, `has_open_offer` is False, no offer line in the chat |
| G51-2 | The same request gets a `switch_offered` event as the old version saved it. The page as the callback draws it has neither button. The saved event is still there |
| G51-3 | A card 1 request that names the program: the event is there once and the page as the callback draws it has both buttons. This also proves that the check of G51-2 can see buttons. The existing tests of the buttons stay unchanged |
| T4 | Home says "Start a new change, or change an existing program." Added while building: `HOME_SUBTITLE` is only used to prove that the line is absent on a request page |
| G51-4 | `ast` over every `.py` file in `src/`: no string constant, docstrings left out, says "Phase" and a number. It also looks for "later phase" (T5, T6 and T8 use these words). One text is allowed, with its reason next to it: "Coming in a later phase". Only `.py` files: `da_workspace.js` and the two JSON scripts of the fake AI name phases in comments and notes only, which no screen shows |

**Z2, today's behaviour pinned first.** The card 1 offer is already held by `test_da_enhance_flow_find.py` (9-2, 9-3, 9-4) and `test_da_enhance_switch_screen.py`. G51-3 is green before the change and must stay green.

**Red first.** The tests of a step run before its code. The result goes under Results.

**Existing tests that change on purpose:** in step 1 the files of Part 0; in step 3 the list in the spec (T3, T7, T9 and `HOME_SUBTITLE`), and no others. The test of the app version reads both places, so it needs no edit.

## Touch list (Z3)

| Step | Files |
|---|---|
| 0 | `specs/fix-g-51.md`, this plan |
| 1 | this plan, `tests/da_year.py` (new), `tests/`: `test_da_smoke_check.py`, `test_da_approach_screen.py`, `test_da_workspace_flow_check.py`, `test_da_workspace_flow_fallback.py`, `test_da_workspace_flow_rescan.py`, `test_da_workspace_e2e.py`, and any other test with a typed year that the full run finds (named under Results) |
| 2 | this plan, `src/agents/da_enhance_flow.py`, `tests/test_da_g51_offer_and_texts.py` (new) |
| 3 | this plan, `CLAUDE.md`, `src/agents/`: `da_app_version.py`, `da_approach_flow.py`, `da_build_flow.py`, `da_enhance_help.py`, `da_refine_help.py`, `da_workspace_flow.py`, `da_discover_flow.py`, `da_approach_checks.py`, `da_understand_flow.py`, `da_admin_metrics.py`; `src/layouts/da_developer_assistant_page.py`; `tests/`: `test_da_g51_offer_and_texts.py`, `test_da_approach_checks.py`, `test_da_workspace_flow_rescan.py`, `test_da_phase_10_admin.py`, `test_da_request_header_browser.py` |
| Close-out | this plan, two pictures for the PR in `docs/` (`g51-home-1366.png`, `g51-after-form-1366.png`), findings of the review |

## Steps

1. **Part 0**, in its own commit, before anything else. Red: the 3 tests, today. Proof: the same file green, and no typed year left that depends on today's date.
2. **Part 1** with G51-1 to G51-3. Proof: the new file, `test_da_enhance_*`, `test_da_b1_no_index.py`, `test_da_understand*`.
3. **Part 2** with G51-4, the changed tests, `APP_VERSION` "G51" and "Current phase". "Current phase" comes here and not first, because the spec puts it here and `test_da_g41_set.py` wants the two to agree. The lines are then: G51 in progress, G50 merged (PR #249), G49 merged (PR #248); G48 goes. Proof: the new file, the changed tests, `test_da_g41_set.py`, `tests/ops/test_ops_status.py`, and the test files of every changed module and caller.

After each step: its tests, `ruff check .`, the smoke check, commit, push.

Close-out, no build step: the pictures, `git diff --stat origin/main...HEAD`, code review (max 3 rounds, with the question of Z5), the PR. The full run is the GitHub run of the push (spec, table "build in the cloud"); there are no laptop batches. The PR is opened with the GitHub API, because `ops/chief_tick.py pr` belongs to the laptop.

## Seen, not changed

- A page that was opened before the update still has the two buttons. A press on "No, this is new" there still saves the untrue chat line, because `decline_switch` checks the saved history only. The spec does not name it. Opening the page again removes the buttons.
- `README.md` (lines 69, 132, 343, 372, 522, 530), `docs/tester-work-test.md:68` and `docs/workspace-work-test.md:101` still say that something "comes in Phase N". The spec is about `src/` only.
- Three texts still say "It cannot be changed in this phase.": `da_developer_assistant_page.py:1479`, `da_understand_flow.py:1807`, `da_approach_flow.py:1390` (found by the code review). The spec does not list them and gives no new words, so Gian decides.
- Docstrings and comments still name phases. Nobody reads them on a screen.

## Results

**Plan review round 1 (2 Jan):** CHANGES NEEDED, 1 Must fix, 0 Should fix, 5 FYI.
- Must fix: the table of callers missed the functions that hold the texts, and some rows had no line numbers. All were searched again and added. None of them needs a change, apart from the tests that the spec names.
- FYI, all taken over: the place of T3, the lines of "Current phase", `test_ops_status.py` in the proof, why G51-4 reads `.py` files only, and the old open page (under "Seen, not changed", and it goes into the PR).

**New Part 0 (2 Jan).** Gian added Part 0 to the spec while round 2 of the plan review was running. That review was stopped without a verdict. Round 2 below covers the corrected plan and the new step.

**Plan review round 2 (2 Jan):** APPROVE, 0 Must fix, 2 Should fix, 2 FYI, all worked in. Should fix: five test files that stay green but look for a 2026 folder (now in step 1), and test files missing from the table of callers (added). FYI: which existing tests change in which step, and the names of the failures that belong to the cloud workspace.

**Step 1 (2 Jan, cloud).**
- Red first, on unchanged code: `test_da_smoke_check.py` **3 failed, 13 passed**. Example: the test wants "6. Request CVDA-2026-0001 is pinned to v1", the app says CVDA-2027-0001.
- After the change: the six changed test files together 81 passed. `ruff check .`: all checks passed.

- Y2, GitHub: push run 53242033472 at 66f9f60, success. That is the whole suite with the browser tests, so no other test of this kind is red.
- Y2, cloud: the whole suite on the untouched code of d4e664b: 8248 passed, 37 failed, 9 skipped. The 3 year tests are the only ones with a typed year. 33 want a browser without console errors, and the cloud workspace blocks the icon website. The last is `test_da_g39_build_tab.py::test_c6_an_ordinary_memory_error_says_the_same`; its cause was not looked into. All 34 pass on GitHub.

**Step 2 (2 Jan, cloud).**
- Red first: **2 failed, 1 passed**. G51-1: one `switch_offered` event was saved. G51-2: two events instead of the one old one. G51-3 passed from the start: it proves that something stays the same.
- With P1 only: **1 failed, 2 passed**. G51-2: `has_open_offer` was still True for the old offer, so P2 is needed on its own. With P2: 3 passed.
- The test files of the callers: 587 passed, 2 failed. Both are in `test_da_g38_enhance_browser.py` and want no console error, but the cloud workspace blocks the icon website (`ERR_TUNNEL_CONNECTION_FAILED`). On GitHub they pass: push run 53242220775 at d9dc577, success. `ruff check .`: all checks passed. Smoke check: "Smoke check passed.", and its line 30 still offers the switch to a card 1 request.

**Step 3 (2 Jan, cloud).**
- Red first: **4 failed, 66 passed**. G51-4 found the old texts, and the tests of T3, T7 and T9 still got the old words.
- After the change: the new file, the changed tests, `test_da_g41_set.py` and `tests/ops/test_ops_status.py`: 229 passed.
- The test files of every changed module and caller, without the browser and e2e files: **2757 passed, 1 failed**. The one is `test_da_g41_tab.py::test_the_clicks_work_in_a_browser`, on the list of the spec: the cloud workspace blocks the icon website (`ERR_TUNNEL_CONNECTION_FAILED`). To be checked on the GitHub run.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- Pictures of the real page, with made-up data: `docs/g51-home-1366.png` and `docs/g51-after-form-1366.png`. They have no icons, for the same reason as above.

**Code review round 1 (2 Jan, 737b7f2):** PASS, 0 Must fix, 2 Should fix, 4 FYI. Z5: no change in behaviour that the spec does not name.
- Should fix, both in this plan only: the results of Y2 were missing, and the three texts with "in this phase" had to be named. Both done.
- FYI: the old open page and the documents (already under "Seen, not changed"), the pattern of G51-4 does not look for "in this phase", and the form answers in the test do not name the program (it comes from the find step). No change.
- No source or test changed after the review. The GitHub run of the last push and of the PR is the full run that counts; its result goes into the PR.
