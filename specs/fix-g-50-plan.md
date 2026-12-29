# Fix G50 plan: "Allow folder access", clear and steady

Spec: `specs/fix-g-50.md` (v1.0, approved 28 Dec 2026). Branch `phase-g-fix-50`, cut from `origin/main` at c83872e (the merge of G49, PR #248).
Commit subjects "G50 step N". The PR goes into `main`; the chief merges. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #248 (`phase-g-fix-49`). `ops/ci_failures.py phase-g-fix-49` at c49dac6: pull_request run 52446539970 success, push run 52446530264 success, no failure lines. No laptop baseline is needed.

**Section 3 of the spec against the code.** Every listed item exists:
- Bar under the chat: `_build_bar` in `da_developer_assistant_page.py:1044`; the line "being written" is `BUILD_NOTES["b_done"]` at line 181.
- Folder bar: `_workspace_buttons`, line 1149. Handed to a senior: the `escalated` branch of `_approach_composer`, line 964.
- Header chip: `workspace_chip` in `da_workspace_panel.py:105`.
- Chat line: `da_build_loop.py:1892` and `:2191`. Red line: `NOT_CONNECTED` in `da_workspace_callbacks.py:54`.

## Design

**P1, no blinking.**
- `CHIP_BODY` asks the browser at every redraw, as today, and writes the answer on the `<html>` element: `data-da-folder` = `ok` or `needs`, only when it changed. It no longer sends styles through Dash.
- Its only Output is the style of the tick (`WS_PERM_OK_ID`), and it always returns `no_update`. The number of callbacks stays the same, and it does not share an Output with `AUTO_WRITE_BODY` (F7). The tick is on the page whenever the button can be needed, so Dash drops the callback on pages without a folder, as today.
- `da_workspace.js` adds a few CSS lines to the page once, when it is loaded. No `assets` folder and no change of the page frame are needed. The rules work only while the answer is `needs`:

| Class | Without an answer, or `ok` | `needs` |
|---|---|---|
| `da-folder-ok` (tick, line "being written") | shown | hidden |
| `da-folder-needs` (button, "Needs your OK", lines of P3 and P4) | hidden by the server's own `display: none` | shown (`!important` wins over it) |
| `da-folder-light` (Ready for handoff at P3) | filled | light, by the colour variables of the button |

The small function that sets the answer lives in `da_workspace.js`. `write()` uses it too: when it returns `not_connected`, the answer becomes `needs` at once. No redraw follows such a write, so without this the red line would name a button that is hidden (plan review M1). This also covers Restore.

So "no answer yet" is drawn as granted, also in the short time before the script has run.

**P2.** One label constant in `da_workspace_panel.py`. `_workspace_buttons` uses `_hidden_reconnect`, which has the same condition, so the button is made in one place. "The key `reconnect` stays" is the key of the button (`RECONNECT_KEY`, its id). The table in `da_busy_text.py` is looked up by the button's label in small letters, so its entry must be called "allow folder access"; under the old name the wait text of P2 would never show.

**P3 and P4** in `_build_bar`. P3 is `build.auto_write` (step `b_done`, not written) in picker mode. P4 is `build.polling`, not a check run, and only when the button itself is drawn, so never in download mode. At P3 the button is filled and the first one in the bar. At every other step it is light and in today's place, near the end. The colour of Ready for handoff at P3 follows the answer of the browser (class `da-folder-light`).

**P5.** One constant for the sentence, used by `_passed_text` and by the check run that takes it out, so that the two places cannot differ again (F6).

**P7 and P8.** Only the click on this button changes, in `reconnect()` of `da_workspace.js`, and only when `ctx.build_step` is there and is not `start`. It gives two new event kinds: `not_allowed` and `wrong_folder`. The server answers each with its red line and no redraw; nothing is saved. The picker for a forgotten folder compares the name first, before it asks for permission or remembers anything. The right folder gives the event `reconnected`, as for a remembered folder, and the redraw starts the automatic write. A question for permission that ends in an error counts as Block.
Re-scan and "Re-scan and build again" with Block keep today's red line: the spec marks them as "stays".
A browser without a folder picker keeps today's answer; the spec does not name it.

**P9.** `reconnect()` clears `window.__daAutoWrite` on success.

**Known limit, as for every red line today:** while a build runs, the page is drawn again every 3 seconds, and that clears the red line. The button and the line of P4 stay. After the build the red line stays. This goes into the PR.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `_hidden_reconnect` | `da_developer_assistant_page.py:966, 1084` | 966 no (name and steady only); 1084 yes, step 2 |
| `_build_bar`, `_workspace_buttons` | `da_developer_assistant_page.py:951, 958`; tests `test_da_g13_popup_shape.py:47`, `test_da_g22_folder_buttons.py:27` | no: same arguments. `_workspace_buttons` keeps its order. In `_build_bar` the button moves to the first place at P3 only |
| `write()` | `da_workspace_callbacks.py:66` (`WRITE_BODY`); test `test_da_workspace_browser.py:44` | no: the report it returns stays the same |
| `workspace_chip` | `da_developer_assistant_page.py:851` | no |
| `CHIP_BODY` | `da_workspace_callbacks.py:414` | yes, its Outputs, step 1 |
| `NOT_CONNECTED` | `da_workspace_callbacks.py:299, 316`; test `test_da_refine_bridge.py:166` | no: they read the constant. The constant of the same name in `da_sonar_client.py` is another one |
| `reconnect()` | `da_workspace.js:286`; test `test_da_workspace_browser.py:308` | no: that test has no `build_step`, which counts as "no build" |
| `_dispatch` | `da_workspace_callbacks.py:121` | no: two new kinds, the others as they are |
| `_passed_text` | `da_build_loop.py:1891, 1895` | 1892 yes, step 2 |
| `BUSY_LINES` | `da_busy_text.py`, `test_da_busy_text.py` | no test names the entry |
| `APP_VERSION` | `da_scorecard_job.py`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87` | no: they read the constant |

## Tests

`tests/test_da_g50_folder_access.py`, in a real browser with a stand-in for Chrome's permission box (it counts every question). The build is started and finished by the test on the server, so the moments are fixed. The button is found by its id in the frame check, so that the red run shows the gap and not only the old name.

| Test | How |
|---|---|
| G50-1 | Each animation frame is recorded over at least 2 redraws and the end of the build: the button is visible in all of them. The line of P4 is there while it runs (step 2) |
| G50-2, G50-3 | After the build, with nothing open: the line, the colours as drawn, the order; then press and allow |
| G50-4 | During and after the build: no button, no extra line, the files are written, and the counters of `requestPermission` and `showDirectoryPicker` are 0 |
| G50-5 | The same two counters are 0 without a click, with a remembered and with a forgotten folder |
| G50-6 | Block, then Allow. The same with a closed picker |
| G50-7 | A forgotten folder: the right one, another name, and the unnamed top folder that counts as "folder" |
| G50-8 | The chat of a passed build and of a check run; no line of P4 while a check run runs, and none in download mode |
| G50-9 | Permission is lost between the question of the automatic write and the write itself: the button must become visible, and pressing it writes the files |
| G50-10 | No text in `src/` says "Reconnect" (comments do not count), and the wait text belongs to the new name |

**Red first.** The tests of a step are run before its code, and the result goes under Results.

**Existing tests that change on purpose:** the list in section 5 of the spec, and no others.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | this plan, `CLAUDE.md`, `src/agents/da_app_version.py`, `src/web/da_workspace.js`, `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `src/layouts/da_workspace_panel.py`, `src/layouts/da_developer_assistant_page.py`, `src/layouts/da_busy_text.py`, `tests/test_da_g50_folder_access.py` (new), `tests/test_da_build_callbacks.py`, `tests/test_da_build_screen.py`, `tests/test_da_workspace_e2e.py`, `tests/test_da_workspace_screen.py`, `tests/test_da_g17_screens.py` |
| 2 | this plan, `src/web/da_workspace.js`, `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `src/layouts/da_workspace_panel.py`, `src/layouts/da_developer_assistant_page.py`, `src/agents/da_build_loop.py`, `tests/test_da_g50_folder_access.py` |
| 3 | this plan, `README.md`, `docs/workspace-work-test.md`, `docs/handoff-work-test.md` |
| Close-out | this plan, findings of the review |

**Not in any commit:** `docs/*.png` that browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`.

## Steps

1. **Current phase, P1 and P2.** The Current phase lines and `APP_VERSION` "G50" go here and not in step 3: the house rules want Current phase first, and `test_da_g41_set.py` wants the two to agree. Proof: G50-1 (without the line), G50-5, G50-10, and `test_da_workspace_*`, `test_da_build_*`, `test_da_busy_text.py`, `test_da_g13_popup_shape.py`, `test_da_g17_*`, `test_da_g22_*`, `test_da_g41_set.py`, `tests/ops/test_ops_status.py`.
2. **P3 to P9.** Proof: the other G50 tests, the same files as step 1, and `test_da_handoff_*`, `test_da_refine_*`, `test_da_tester_*`.
3. **P10**, the three documents. Proof: no "Reconnect" is left in them.

After each step: its tests, `ruff check .`, the smoke check, commit, push.

Close-out, no build step: the 5 test batches (run 1), ruff, smoke check, green GitHub run, `git diff --stat origin/main...HEAD`, code review (max 3 rounds, with the question of Z5), run 2 if source or tests changed, the PR with the limit of spec section 7.

## Seen, not changed

- `da_build_flow.py:1093` holds "The build is finished and is being written to your folder." It is the refusal for a button that does not belong to the step. The screen has no such button at `b_done`, and an old window is refused earlier with another text. The spec does not list it.
- The button allows the folder this browser remembers, also when that is the folder of another request. That is so today; the checks before each file still stop a wrong write.

## Results

**Plan review round 1 (29 Dec):** 1 Must fix, 2 Should fix, 4 FYI.
- Must fix: a write that comes back as not connected must show the button again (P9, G50-9).
- Should fix: P4 only where the button is drawn; the place and colour of the button at P3 were not written down.
- FYI: G50-4 checks the whole sentence of the spec, an error counts as Block, and the comments about the old way of hiding change in step 1. The 3 second limit of the red line goes into the PR.

**A review without a fix (29 Dec).** The command that should have written these fixes into this file was refused by the safety hook, and the second review was started at the same time. So it read the old file and found the same 1 Must fix and 2 Should fix again, plus 2 FYI (name the event of a right pick; "there and not `start`"). It does not count as the fix round, because nothing had been fixed. The one fix round was made after it, and holds all points of both reviews.

**Plan review of the fixed plan (29 Dec):** APPROVE, 0 Must fix, 0 Should fix, 5 FYI. The reviewer agrees that the cap is not passed. The FYI name more things to check in G50-3, G50-6 and G50-7 (done in step 2), and one more test that uses `WRITE_BODY` (`test_da_workspace_screen.py:435`, no change needed). The reading of "the key `reconnect` stays" goes into the PR.

**Step 1 (29 Dec, laptop).**
- Red first, the new tests before the code: **4 failed, 2 passed**. G50-1: "17 of 715 frames: [[False, False, True], ...]", so the button and "Needs your OK" were gone and the tick stood there instead. The other three failed on the old name. G50-5 passed from the start: it proves that something stays the same.
- After the code: 6 passed. In between, the test of the state with permission failed because of the test itself: it opened the request with a new page load, and the stand-in then forgot the folder. It now changes the address without a page load.
- The test files of the callers: 256 and 60 passed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 2 (29 Dec, laptop).**
- Red first, the new tests before the code: **8 failed, 7 passed**. G50-1: the line of P4 was not there. G50-2, 3, 6, 7: the line of P3 never came. G50-9: the button stayed hidden after the red line, as the plan review said. G50-8: the chat still said "Writing your code files now." Passed from the start, because they prove that something stays the same: G50-4, G50-5, download mode, and the tests of step 1.
- After the code, G50-2 failed twice because of the test itself. First, Ready for handoff was not offered: before the write the app takes a file that the plan changes for his own edit, so at P3 this button is there only for a plan that adds files. The test now sets that. Second, the button stood under the mouse after the press, in its hover colour; the test now moves the mouse away. Then all 15 passed.
- The test files of the callers: 301 and 98 passed. No existing test changed in this step. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 3 (29 Dec, laptop).** The three documents have the new name; a search finds no "Reconnect" in `README.md`, `docs/` and `src/`. Only text changed, so the smoke check of step 2 still counts. The tests that read the documents: 30 passed.

**Full run 1 (29 Dec, laptop, commit 5e8c8e7).** The batches are split as in G49.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/ops` | 774 | 0 | 0 |
| `test_da_a*` | 931 | 0 | 1 |
| `test_da_[b-f]*` | 1070 | 0 | 0 |
| `test_da_g[1-2]*` | 827 | 0 | 0 |
| `test_da_g3*` | 965 | 0 | 71 |
| `test_da_g4*` | 1243 | 0 | 0 |
| `test_da_g[5-9]*`, `test_da_g[_a-z]*`, `test_da_[h-q]*` | 560 | 0 | 0 |
| `test_da_[r-s]*` | 1109 | 0 | 0 |
| `test_da_[t-z]*` | 621 | 0 | 0 |
| `test_db*` (no other names exist) | 120 | 0 | 0 |
| **Total** | **8220** | **0** | **72** |

That is the 8205 of G49 and the 15 new tests. GitHub at 5e8c8e7: push run 52463317984, success.

**Code review round 1 (29 Dec, ef0ab68):** PASS, 0 Must fix, 0 Should fix, 5 FYI. The reviewer ran 10 test files: 268 passed. Z5: no change in behaviour that the spec does not name; the reviewer names one side effect, that a Restore without permission now shows the button at once, which the design above says.
Four FYI are written down as G50-a in `specs/parked-items.md` (not on the touch list; the house rules keep deferrals there). The fifth, one long comment line in `da_workspace.js:253`, stays, because it is within the limit and a change in `src/` would need a second full run for a comment.

No change in `src/` or `tests/` after run 1 (5e8c8e7), so run 1 counts and there is no run 2.
