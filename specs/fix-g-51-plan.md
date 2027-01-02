# Fix G51 plan: no wrong "Switch" offer, and no outdated "Phase" texts

Spec: `specs/fix-g-51.md` (v1.0, 2 Jan 2027). Branch `phase-g-fix-51`, cut from `origin/main` at d4e664b (the merge of G50, PR #249).
Built in a cloud workspace, because Gian's laptop is off. Commit subjects "G51 step N". The PR goes into `main`, and Gian merges it himself. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start.** The last merged PR is #249 (`phase-g-fix-50`) at d44dc10: pull_request run 52480250752 success, push run 52480238370 success. In this workspace, before any change: `ruff check .` says "All checks passed!" and the smoke check says "Smoke check passed."

**The lists of the spec against the code.** Every listed item exists, at the lines the spec names:
- The offer line: `da_enhance_flow.py:724`. The two buttons: `_switch_offer_buttons`, `da_developer_assistant_page.py:359`, drawn when `switch_offer` is True.
- T1 to T10: all found with a search for "Phase" and a number, and for "later phase".
- Health numbers, Escalations line: `da_admin_metrics.py:301`.
- T10: `BUILD_LABEL` of `da_workspace_flow.py` is used nowhere. `da_build_flow.py:133` and `da_developer_assistant_page.py:177` each have their own constant of the same name, which stay.

An `ast` search of the whole of `src/` finds 15 texts a person can read with "Phase" and a number, or "later phase": the 14 of T1 to T3 and T5 to T10, and "Coming in a later phase" on the card "Review my code", which stays. So the table of the spec is complete.

## Design

**Part 1.** One small helper in `da_enhance_flow.py`, `_is_enhance_request(settings, request_id)`: True when `read_enhance_state` finds a state. `maybe_offer_switch` returns None for such a request (P1), before it searches. `has_open_offer` is False for it (P2). `submit_form` does not change (P3).

A request that came from card 1 through "Switch to Enhance or fix" gets its Enhance state in that same click. It was never offered a second time, because its history already holds the first offer. So nothing changes for it.

**Part 2.** Only the words change, as in the table of the spec. No shared constant for the sentence of T1: each file keeps its own line, as today (Z3, no tidy-ups).

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `maybe_offer_switch` | `da_understand_flow.py:448`; `da_smoke_check.py:612`; tests `test_da_enhance_flow_find.py:367, 397, 409`, `test_da_b1_no_index.py:41` | no: same arguments and same result type. The smoke check and the tests use card 1 requests |
| `has_open_offer` | `da_developer_assistant_page_callbacks.py:685, 699`; tests `test_da_enhance_switch_screen.py:49, 79, 90` | no: the page draws the buttons only when it is True |
| `HELP_LINE` in `da_enhance_help.py` and `da_refine_help.py` | the same two files | no: they read the constant |
| `NO_CRITERION_MESSAGE` | read by name in `src/` and `tests/` | no |
| `_wrong_status_message`, `_scan_text`, `compute_warnings`, `_escalations` line | their own flows | no: the same type of answer, other words |
| `BUILD_LABEL` in `da_workspace_flow.py` | nowhere | goes |
| `APP_VERSION` | `da_scorecard_job.py:157`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87` | no: they read the constant |

## Tests

New file `tests/test_da_g51_offer_and_texts.py`. Made-up data, the fake AI, no browser.

| Test | How |
|---|---|
| G51-1 | A "Change an existing program" request goes through find, confirm, freshness and the form, with a search index that does find the program by name. After Submit: no `switch_offered` event, `has_open_offer` is False, no offer line in the chat |
| G51-2 | The same request gets a `switch_offered` event as the old version saved it. The page as the callback draws it has neither button. The saved event is still there |
| G51-3 | A card 1 request that names the program: the event is there once and the page as the callback draws it has both buttons. This also proves that the check of G51-2 can see buttons. The existing tests of the buttons stay unchanged |
| G51-4 | `ast` over every `.py` file in `src/`: no string constant, docstrings left out, says "Phase" and a number. It also looks for "later phase" (T5, T6 and T8 use these words). One text is allowed, with its reason next to it: "Coming in a later phase" |

**Z2, today's behaviour pinned first.** The card 1 offer is already held by `test_da_enhance_flow_find.py` (9-2, 9-3, 9-4) and `test_da_enhance_switch_screen.py`. G51-3 is green before the change and must stay green.

**Red first.** The tests of a step run before its code. The result goes under Results.

**Existing tests that change on purpose:** the list in the spec (T3, T7, T9 and `HOME_SUBTITLE`), and no others. The test of the app version reads both places, so it needs no edit.

## Touch list (Z3)

| Step | Files |
|---|---|
| 0 | `specs/fix-g-51.md`, this plan |
| 1 | this plan, `src/agents/da_enhance_flow.py`, `tests/test_da_g51_offer_and_texts.py` (new) |
| 2 | this plan, `CLAUDE.md`, `src/agents/`: `da_app_version.py`, `da_approach_flow.py`, `da_build_flow.py`, `da_enhance_help.py`, `da_refine_help.py`, `da_workspace_flow.py`, `da_discover_flow.py`, `da_approach_checks.py`, `da_understand_flow.py`, `da_admin_metrics.py`; `src/layouts/da_developer_assistant_page.py`; `tests/`: `test_da_g51_offer_and_texts.py`, `test_da_approach_checks.py`, `test_da_workspace_flow_rescan.py`, `test_da_phase_10_admin.py`, `test_da_request_header_browser.py` |
| Close-out | this plan, two pictures for the PR in `docs/` (`g51-home-1366.png`, `g51-after-form-1366.png`), findings of the review |

## Steps

1. **Part 1** with G51-1 to G51-3. Proof: the new file, `test_da_enhance_*`, `test_da_b1_no_index.py`, `test_da_understand*`.
2. **Part 2** with G51-4, the changed tests, `APP_VERSION` "G51" and "Current phase". "Current phase" comes here and not first, because the spec puts it here and `test_da_g41_set.py` wants the two to agree. Proof: the new file, the changed tests, and the test files of every changed module.

After each step: its tests, `ruff check .`, the smoke check, commit, push.

Close-out, no build step: the pictures, `git diff --stat origin/main...HEAD`, code review (max 3 rounds, with the question of Z5), the PR. The full run is the GitHub run of the push (spec, table "build in the cloud"); there are no laptop batches. The PR is opened with the GitHub API, because `ops/chief_tick.py pr` belongs to the laptop.

## Seen, not changed

- A page that was opened before the update still has the two buttons. A press on "No, this is new" there still saves the untrue chat line, because `decline_switch` checks the saved history only. The spec does not name it. Opening the page again removes the buttons.
- `README.md` (lines 69, 132, 343, 372, 522, 530), `docs/tester-work-test.md:68` and `docs/workspace-work-test.md:101` still say that something "comes in Phase N". The spec is about `src/` only.
- Docstrings and comments still name phases. Nobody reads them on a screen.

## Results
