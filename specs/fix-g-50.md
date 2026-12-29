# Fix G50: "Allow folder access", clear and steady

Version 1.0 **APPROVED to build: Gian's ask of 28 Dec 2026 18:30 SGT** (from his work with G45). Detailed ask, so no
Assumptions questions. Points marked **(chat)** were added by Claude chat after reading the code and trying it in a
cloud copy, and told to Gian the same day.

**Lane: full, small (3 steps).** Gian asked for the quick fix lane. `CLAUDE.md` keeps that lane for screen-only work in
at most 3 files, without callbacks. This changes a callback, the browser script and a text of the build loop, in about
7 app files. It says to use the full steps then, and Gian was told why.
**Branch `phase-g-fix-50`, cut from the newest `origin/main` after G49 is merged.** Builder: commit this spec as
`specs/fix-g-50.md` first. Plan with `## Steps`, plan review, small steps, code review (max 3 rounds, results in the
plan), ruff, smoke check. Commit subjects "G50 step N". PR into `main`; the chief merges.
Z2, Z3 and Z5 of G13 Part 0 apply. Tests run as in `builder.md`, "Full test run in batches" (twice per fix).

**Protected folders:** no step changes `ops/` or `.claude/`. **No new library. Public repo rule:** made-up data only.

## 0. Goal

When Chrome needs a new permission for the folder, the button stays still, its name says what it does, and the screen
says what to press. The screen never says that files are being written when nothing is written.

## 1. Facts (read and tried 28 Dec at 2db88d5, in a real browser)

| # | Fact |
|---|---|
| F1 | During a build the page is drawn again every 3 seconds. Each time the button was gone for about 0.1 second, and for 0.2 second when the build ended. The server draws it hidden and `CHIP_BODY` shows it only after the browser has answered |
| F2 | After the build: "Your code files are being written to your folder", nothing written, "Reconnect" in light blue. Pressing it and allowing did write the files. So the write itself works |
| F3 | **(chat)** Pressing the button and choosing **Block** gives the red line "The workspace can only be used when the request is READY TO BUILD." It does not say what to do |
| F4 | **(chat)** When the browser no longer remembers the folder (site data cleared, or another browser), the button opens the folder picker. After the right folder is picked, the same red line comes and nothing is written |
| F5 | **(chat)** Trial of P1 to P8 (Ready for handoff was not on the trial screen): the button stayed visible without one gap through the redraws and the end of the build. Allow wrote the files, Block gave a clear line, and a forgotten folder could be picked and was written |
| F6 | **(chat)** `da_build_loop.py` takes the sentence "Writing your code files now." out again for a check run, by searching for that exact text. If only one of the two places changes, a check run says something untrue |
| F7 | **(chat)** Two callbacks with the same input and the same `allow_duplicate` output stop the page from loading. This happened in the trial when `CHIP_BODY` got the sink store that `AUTO_WRITE_BODY` already uses |

## 2. Pieces

| # | Piece |
|---|---|
| P1 | **No blinking.** The browser keeps the last answer about the permission outside the part of the page that is drawn again. Suggested, and used in the trial: `CHIP_BODY` puts it on the `<html>` element (`data-da-folder` = `ok` or `needs`), and a few CSS lines show or hide by class. Then a redraw needs no script to look right. The page still asks the browser at every redraw, and changes only when the answer changes. No answer yet: draw as "granted". The header chip ("Needs your OK" and the tick) uses the same answer |
| P2 | **Name.** "Reconnect" becomes "Allow folder access" at both places in `da_developer_assistant_page.py`. `NOT_CONNECTED`: "Your folder is not connected right now. Press Allow folder access, then the write runs." **(chat)** The wait text in `da_busy_text.py`, "Reconnecting to your folder", becomes "Connecting to your folder". The key `reconnect` stays |
| P3 | **Build finished (`b_done`, not written, picker mode), no permission.** The line above the buttons says "The build is finished. Press Allow folder access so I can write the files." Allow folder access is the filled button and **(chat)** comes first. Ready for handoff, when it is there, is light and still works. As soon as the files are written, it is filled as today |
| P4 | **Build running, no permission.** The button is light, with one short line: "Chrome needs your permission again before the files can be written." **(chat)** Not during a check run, because that writes nothing to the folder |
| P5 | **Chat line.** "Writing your code files now." becomes "The files are written when your folder is connected.", at both places in `da_build_loop.py` (F6): a check run still says "Nothing was written." |
| P6 | **Granted:** no extra line, no button, the same text as today. `requestPermission` and the folder picker run only inside a click |
| P7 | **(chat) Block or a closed picker, once a build has started:** nothing changes, the button stays, and the red line says "The browser did not allow the folder. Nothing was written. Press Allow folder access and choose Allow." |
| P8 | **(chat) No remembered folder, once a build has started:** the button opens the picker. A folder with the name of this request's folder is remembered, and the automatic write runs. Another name: "That is not the folder of this request. Nothing was written.", and it is not remembered. The checks before each file stay as they are. An empty folder name counts as "folder", as in `collectFacts` |
| P9 | **(chat)** A successful press clears `window.__daAutoWrite`, so a write that was tried without permission before is tried again |
| P10 | The texts with "Reconnect" in `README.md`, `docs/workspace-work-test.md` and `docs/handoff-work-test.md` get the new name. Old files in `specs/` stay |

Before a build has started (`ws_ready`), the button only gets its new name and P1. Block and a forgotten folder work
there as today.

## 3. Screens and flows this touches

**Bar under the chat, once a build has started**

| Item | Mark |
|---|---|
| Reconnect | changes: name, steady; filled and first at P3 |
| Line "The build is finished. Your code files are being written to your folder" | stays with permission; without it: P3 |
| Line "Chrome needs your permission again before the files can be written." | new (P4) |
| Ready for handoff | changes: light only at P3 |
| Status box, Cancel build, Resume build, Re-scan, Run tests, Restore, Get help, Download ZIP, all other lines | stays |

**Folder bar before the build (`ws_ready`)**

| Item | Mark |
|---|---|
| Reconnect | changes: name, steady |
| Build, Pick a different folder, Use /name, Choose workspace folder, Change the approach, Get help | stays |

**Request handed to a senior:** Reconnect changes (name, steady); everything else stays.

**Header chip**

| Item | Mark |
|---|---|
| Folder name, tick, "Needs your OK" | stays; the last two become steady |

**Chat and red line**

| Item | Mark |
|---|---|
| "Writing your code files now." | changes (value only): P5 |
| "Your folder is not connected right now. ..." | changes (value only): P2 |
| Lines of P7 and P8 | new |

**Build tab:** stays, with "Built, not written yet. Open this request with your workspace allowed."

Builder, plan step 1: check these lists against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## 4. Saved data from older versions: what still reads it

Not touched. No table or saved value changes. Chat lines already saved keep the old sentence. A build from before G50
that is finished but not written gets the new line and button when it is opened. The remembered folder stays valid.

## 5. Tests (red first, real browser, `tests/test_da_g50_folder_access.py`)

- **G50-1** Given no permission during a build, when the page is drawn again at least twice and the build ends, then the
  button is visible in every frame. Check each animation frame in the page, not only before and after: today's gap is
  0.1 second. The line of P4 is there while it runs.
- **G50-2** Given no permission after a build, then the line of P3 shows, "being written" does not, and Allow folder
  access is the filled button. With nothing open, Ready for handoff is there and light.
- **G50-3** Given G50-2, when the button is pressed and allowed, then the write runs, "The code files are in your folder"
  shows, the button is gone, and Ready for handoff is filled.
- **G50-4** Given permission, then during and after the build there is no button and no extra line, the files are
  written, and the permission box was never asked for.
- **G50-5** Given no permission and no click, when the page is opened, drawn again and the build ends, then
  `requestPermission` and `showDirectoryPicker` were called 0 times.
- **G50-6** Given Block or a closed picker, then the line of P7 shows, the button stays and nothing is saved. A second
  press with Allow writes the files.
- **G50-7** Given a forgotten folder, when the right one is picked, then the files are written. Given another name, then
  the line of P8 shows, nothing is written and that folder is not remembered.
- **G50-8** Given a passed build, then the chat has the new sentence. Given a check run, then it has "Nothing was
  written.", not the new sentence, and no line of P4.
- **G50-9** Given a write that came back as not connected, when the button is pressed and allowed, then it is written.
- **G50-10** Given `src/`, then no text on a screen says "Reconnect".

**Existing tests that change on purpose, and no others** (tried: 675 related tests):
- Name or way of hiding: `test_6_23_with_no_folder_allowed_nothing_is_saved_and_the_page_says_reconnect`,
  `test_after_the_build_the_poll_is_off_and_the_page_asks_for_the_automatic_write`,
  `test_5_31_p30_reconnect_is_hidden_until_the_browser_needs_your_ok_and_survives_redraws`,
  `test_5_31_a_ready_workspace_has_a_status_only_chip_the_build_tab_and_the_approach_note`.
- `test_register_attaches_the_workspace_hops`: only if the number of callbacks changes.
- These stay green but prove nothing with the old name, so give them the new one:
  `test_5_31_reconnect_is_drawn_only_at_ws_ready` and the filter in `test_da_g17_screens.py`.
- A test that compares the app version or the "Current phase" lines.

## 6. Steps (suggested)

1. P1, P2 with G50-1 (without the line), G50-5 and G50-10.
2. P3 to P9 with the other tests.
3. P10. `APP_VERSION` to "G50" and "Current phase" in `CLAUDE.md`. Checks, code review, PR.

## 7. Acceptance

- G50-1 to G50-10 pass on the laptop and on GitHub. Full tests green, ruff clean, smoke check passes.
- The PR says: the tests play Chrome's permission box. Only the check at work proves it with the real one.

## 8. Work test by Gian (after the merge)

1. Open an old request and press Build. Chrome asks for the folder here, because that is a click: allow it.
2. While the build runs, close every CodeVision tab, then open the request again. Do not press the button yet.
3. During the build: "Allow folder access" does not blink, and one short line says why it is there.
4. After the build: the line says to press Allow folder access, and that button is the filled one.
5. Press it and allow. "The code files are in your folder" shows, and the files are there.
6. Build another request and leave the tab open: no button and no extra line.

No button at step 3? Then Chrome kept the permission (for example after "Allow on every visit"). Reset it with the icon
left of the address, and repeat from step 1.

## 9. Not in this fix

- Making Chrome keep the permission longer. Chrome decides that.
- Download mode: its texts stay. The new chat sentence also shows there.
- Restore: after Allow folder access, Restore must still be pressed again, as today.
- The word "Chrome" in the line of P4 also shows in Edge.
