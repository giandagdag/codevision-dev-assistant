# Fix G37 plan: Admin opens fast, one tab at a time

Spec: `specs/fix-g-37.md` (v1.0). Branch `phase-g-fix-37`, cut from `origin/main` at fa9065e (G36 is merged,
PR #220). PR goes into `main`. Seven steps, commit subjects "G37 step N". A builder run does at most three
steps. Z1 to Z5 of G13 Part 0 apply.

## Checks at branch start

**Z1, green before the start.** The source of this branch is the merged G36 code. Its last full batches (on
2bb52be) gave 6293 passed, 2 skipped, 2 xpassed, 0 failed, ruff clean, smoke check passed. After that only one lost
space in a message (`da_understand_flow.py`), two browser test files and text files changed (`git diff --stat 2bb52be
HEAD`), and both CI runs of PR #220 passed on that last code. Per batch: ops 735; `a*` 928 (1 skipped); `[b-f]*` 1068
(2 xpassed); `[g-q]*` 1714 (1 skipped); `[r-s]*` 1107; `[t-z]*` 621; `test_d[!a]*` 120. The G12 safety net is
`test_da_safety_net_*.py`, in the `[r-s]` batch.

**Panel check against the code.** Every listed item exists:
- Frame (`da_admin_page.py:199-258`): title, version label, 9 tabs in the order of `ADMIN_TABS`, purpose lines
  (`TAB_PURPOSE`), body boxes `adm-body-<tab>`, address and remembered tab (`da_admin_address.py`,
  `TAB_MEMORY_ID`). Also there and not listed, so they stay: the job watcher, the version store and the download.
- Coding standards: the Installed packages card is titled "Installed on the server"
  (`da_admin_coding_tab.py:147`), with a search box (not listed, stays) and "Check again".
- Repository and index: the "Tests run with" line is in the closed "Server settings" card
  (`da_admin_overview.py:351`, `da_admin_repo_tab.py:130`).
Nothing listed is missing.

**Z2, what already pins today's behaviour.** `test_da_admin_*.py` (all), `test_da_g5_watcher.py`,
`test_da_g5_job_bar.py`, `test_da_g5_locked_buttons.py`, `test_da_g9_step16.py`, `test_da_g9_step17.py`,
`test_da_g13_admin_installed.py`, `test_da_g13_installed_packages.py`, `test_da_g29_admin_gates.py`,
`test_da_g29_users_tab.py`, `test_da_g12_every_page_opens.py`, `test_da_sandbox_python.py`. `test_da_admin_tab_address_browser.py`
and `test_da_admin_screens_browser.py` open the Admin tabs in a browser. Step 2 adds browser pins for the callbacks in
the spec's table that no browser test covers today (bars, locks, redraw after a job, Users list, header version).

## What Dash does with a missing item (read in the installed Dash 3.4.0, `dash_renderer.dev.js`)

- All outputs of a callback missing: the callback is dropped without an error (`pruneCallbacks`, line 78445).
- All inputs missing: not run, no error (`fillVals`, line 76098).
- Some outputs, some inputs or a State missing: a console error and the callback does not run (lines 76108, 76625).
- `Input(..., allow_optional=True)`: a missing input arrives as null, no error (line 76055).

So a callback is safe when all its fixed items are in **one** tab. That is why most of the table needs only a split.

| Callback | Solution (B5) |
|---|---|
| `TABS_TO_ADDRESS_JS` | The view input gets `allow_optional=True`. No catalog yet: the address has only the tab. When the catalog is built, its view switch appears and the callback adds the view |
| `on_bars` | Keeps only the two bars (both in the catalog). The stall check moves to `on_watch`, which runs on every poll whatever is open (B6) |
| `on_lock` | One callback per group of buttons that is always drawn together: (delta, full, use build), (try), (re-check), (suggest). It also runs when the buttons appear, so a tab built during a job has the right locks at once |
| `on_job_ended` | Split in two: Overview, and the catalog lists. The Overview one does nothing while Overview is not built (B7). The catalog one is dropped by Dash while the catalog is not built |
| Users list | No change needed: all its outputs are in the Users tab, and it runs when the tab appears. The browser test proves it |
| `refresh_header_version` | No change needed: all nine body boxes exist from the start (B2) |
| `refresh_on_open`, `refresh_overview_on_open` | Get the list of tabs not built yet, and do nothing on the first open (B3: not twice) |
| `on_open_or_job_end` in `da_admin_arch_callbacks.py:52` (not in the table, found by the plan review) | It runs again when a tab with an architecture report line is built. It then fills only a line that is still empty, so the "started" note on the other tab stays. A job that ends still rewrites all lines |
| `tick_missing_backup`, `open_review_queue` (not in the table, found by reading) | Unchanged for a built catalog. For the first click see choice 3 |

`on_lock` today also fails as a whole whenever one of its buttons is not drawn (Re-check and Suggest are drawn only
sometimes). G37-4 asks for right locks on every tab, and the split per group solves that too.

## Choices this plan makes where the spec leaves room

1. **How the page knows a tab is not built.** The body holds a small "Opening..." box with the id
   `{"type": "adm-opening", "tab": <tab>}`. Whatever is drawn later replaces it, so there is no second list that could
   get out of step.
2. **One callback builds all tabs** (nine body outputs, only the opened tab gets a value). Dash ignores the older
   answer when the same callback runs again, so a late answer can never replace a form that is open (B9). A person who
   clicks away before the answer comes gets that tab built at his next click.
3. **Links that also choose a view or a filter (B8).** `open_tab` also writes the clicked link's name in a store in the
   page frame. The store is an input of the build callback, and its value counts only when it changed in the same
   click, so an old link can never steer a later plain click. The Review queue link builds the catalog on the queue view, and "Assign" (missing
   backup) builds it with that chip on. `catalog_view` already has `missing_backup`; `tab_content` passes it on.
4. **`admin_page` still draws every tab when no `only` is given.** Old tests (label scan, header, rule screen) check
   all tabs through it, and test T3 uses it as "the content as before G37".
5. **History opened from an address** keeps today's first look (the timeline with no version picked), and by click it
   keeps today's look (the newest older version picked).
6. **Log lines.** One line for each open or build. The package list and the Python version are filled in a call of
   their own (Part C), so a slow read there writes its own line for that tab. Without it, Gian could not see the slow part.
7. **A rule draft's banner** does not show at the first draw of a tab today, only after a click in the tab. G37 keeps
   that (G37-2: same content as before) and does not change it.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, new `src/agents/da_admin_timing.py`, `da_admin_page_callbacks.py`, `da_admin_modules.py`, `da_installed_packages.py`, new `tests/test_da_g37_timing.py` |
| 2 | new `tests/da_admin_live.py` (shared server fixture), new `tests/test_da_g37_pins_browser.py` |
| 3 | `da_admin_page_callbacks.py`, `tests/test_da_g5_watcher.py`, `tests/test_da_g29_admin_gates.py`, new `tests/test_da_g37_callbacks.py` |
| 4 | `da_admin_page.py`, `da_admin_page_callbacks.py`, `da_admin_arch_callbacks.py`, `tests/test_da_g29_admin_gates.py`, `tests/test_da_admin_header.py`, `tests/test_da_admin_repo_screen.py`, `tests/test_da_admin_tab_address_browser.py`, `tests/test_da_admin_screens_browser.py`, new `tests/test_da_g37_tabs.py`, new `tests/test_da_g37_browser.py` |
| 5 | `da_sandbox_python.py`, `da_installed_packages.py`, `da_admin_overview.py`, `da_admin_coding_tab.py`, `da_admin_repo_tab.py`, `da_admin_page.py`, `da_admin_page_callbacks.py`, `tests/test_da_g29_admin_gates.py`, new `tests/test_da_g37_packages.py` |
| 6 | `da_admin_modules.py`, new `tests/test_da_g37_module_paths.py` |
| 7 | `specs/parked-items.md`, new `docs/g37-*.png` |

This plan changes in every step. **Not in any commit:** `docs/g16-card-*.png` and `docs/g36-full-list-1366.png` (browser
tests rewrite them), `ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. Part A: one log line with names and seconds
1. `CLAUDE.md` Current phase: G37 in progress; G36 (PR #220) and G35 (PR #218) as the merged ones; G34 goes.
2. `da_admin_timing.py`: `tab_log(tab)` times the whole and writes the line when it ends; `part(name)` adds the seconds of one
   part to the line that is open, and does nothing when none is open. It uses a `ContextVar`, so two people
   opening Admin at the same moment do not mix their numbers.
3. `admin_content` opens the line after the Admin check. The parts: timeline, queue, overview, health, settings around the
   calls there; "module list" inside `module_paths`; "package list" inside `installed_packages`.

Example: `Admin tab overview: total 3.21 s (timeline 0.02 s, queue 0.05 s, package list 3.01 s)`.

Callers: `admin_content`: `da_admin_page_callbacks.py:1253`, `test_da_admin_page.py:62, :70, :80, :84`,
`test_da_admin_header.py:29`, `test_da_admin_repo_screen.py:94`, `test_da_admin_overview_screen.py:27-101`,
`test_da_g12_every_page_opens.py:41`, `test_da_g29_server_wiring.py:127`. No change (same arguments and answer).
`module_paths` (`da_admin_page.py:336, :342`, `da_admin_catalog_tab.py:560`, `da_admin_page_callbacks.py:604, :1429, :1451,
:1534, :1550`, `da_tagger_try.py:42`, `da_discover_flow.py:455`, `da_capability_suggest_job.py:64`,
`da_admin_tagger_job.py:39`, `da_admin_suggest.py:46`, tests `test_da_admin_modules.py:38, :49`) and `installed_packages`
(`da_admin_page.py:911`, `da_admin_page_callbacks.py:1316`, `da_installed_packages.py:85, :95`, tests
`test_da_g13_installed_packages.py`): no change, same arguments and answer; outside Admin no line is open.

Tests: T11 (the exact shape of the line; no path, person or rule text), nothing is logged for a refused person, and
parts outside an open line are ignored.

### Step 2. Pins: today's behaviour of the callbacks in the table
Browser tests with made-up data that pass on the source as it is after step 1:
1. The address follows the tab and the catalog view.
2. The bars show on the catalog while a job runs and go when it ends.
3. The rebuild buttons lock while a job runs, with every lock button drawn (a card with no capability gives Re-check, an
   empty offer gives Suggest), and free when it ends.
4. A job that ends redraws Overview and the catalog lists, and keeps the typed search.
5. The Users list fills when the tab opens. 6. A save shows the new version in the header.
7. Version history shows a version saved on another tab. 8. "Open Review queue" opens the queue view, and "Assign" ticks the
   chip. 9. The stall check runs on a poll while Overview is open.

No existing function changes in this step. `tests/da_admin_live.py` holds the server, a fake running job and a way to
make the page poll now, for the pins and for step 4. Polls: the tests patch the two poll times to be short.

### Step 3. Part B, first half: the callbacks no longer need every tab
All tabs are still drawn, so the pins of step 2 must stay green.
1. `TABS_TO_ADDRESS_JS`: `allow_optional=True` on the view input. The script needs no change: an unknown view is left out.
2. `check_stall` moves from `on_bars` to `on_watch`; the comment in `on_banner_line` follows.
3. `on_lock` becomes four callbacks from `LOCK_GROUPS` (name and button pairs), with
   `prevent_initial_call="initial_duplicate"`.
4. `redraw_after_job` becomes `redraw_overview_after_job(settings, data, waiting)` and
   `redraw_catalog_after_job(settings, data, search, missing_backup, rq_values)`; both start with one shared
   check "has a job just ended".

Callers: `redraw_after_job`: `da_admin_page_callbacks.py:1957`, `test_da_g5_watcher.py:50, :67`,
`test_da_g29_admin_gates.py:71`. All change; the tests check the same facts on the two new functions (spec B5 and B7).
`LOCKED_BUTTONS`: `da_admin_page_callbacks.py:1834, :1904` only, both change. `LOCK_NAMES`: `da_admin_job_bar.py:50`,
`test_da_g5_locked_buttons.py:41`, and the callback file; the constant stays, a new test checks that the groups hold exactly
these names. `locks_now`: `:1912`, `test_da_g5_locked_buttons.py:49, :53, :96`, no change (it takes any number of buttons).
`bars_now`: `:1853, :1891`, `test_da_g5_job_bar.py:54, :58`, no change. `check_stall`: `:630, :1890`,
`da_admin_draft_callbacks.py:93`; only `:1890` moves. `watch_job`: `:1881`, `test_da_g5_watcher.py:31`, no change.
`TABS_TO_ADDRESS_JS`: `:1264` only.

Tests: the groups hold all lock names once; the two redraw functions; a developer is refused by both; the stall check
runs in the watcher callback. Red first: a browser test that locks the rebuild buttons while Re-check is not drawn (fails
today).

### Step 4. Part B, second half: a tab is built when it opens
Two commits: the build itself, then the links, the browser tests and the old tests named below.
1. `admin_page(..., only=None)`: with a tab name, the other bodies hold the "Opening..." box. New
   `goto` store in the frame.
2. `_tab_parts(settings, tab, view)` in the callback file gets the data of one tab only. `admin_content` uses it for the opened
   tab. `open_tab_body(settings, tab, waiting, goto)` does the same for a click: nothing when the tab is built
   already, the Admin check (B4), the log line, then the body.
3. The build callback (choice 2), `open_tab` with the extra store, `refresh_on_open` and `refresh_overview_on_open` with
   the waiting list.
4. The architecture report line (see the table above).
5. Old tests that the new "Opening..." boxes would weaken or make random (spec B2 and B3 change exactly this):
   `test_da_admin_header.py:27` and `test_da_admin_repo_screen.py:93` open each tab by its address, so they still
   check nine real tabs; the two browser files wait until the "Opening..." box is gone, not a fixed half second.

Callers: `admin_page`: `da_admin_page_callbacks.py:414` (changes), `test_da_admin_label_scan.py:97`,
`test_da_admin_header.py:18, :40`, `test_da_admin_page.py:49, :145`, `test_da_admin_rule_screen.py:80`,
`test_da_g5_watcher.py:36` (no change, the new argument has a default). `_tab_body`: `da_admin_page.py:236` (changes),
`test_da_admin_card.py:40, :49` (no change). `_tab_content_body`: `da_admin_page.py:283`, no change. `tab_content` gets
`missing_backup=False`: `da_admin_page.py:301` (changes), `da_admin_page_callbacks.py:640, :822` and the tests that call it by
name (no change, default). `admin_content`: as in step 1; the other tests with a plain `/admin` read only Overview
and the frame, so they stay green. `on_open_or_job_end` is a callback with no other caller; `last_run_note`:
`da_admin_arch_callbacks.py:58`, `test_da_arch_report.py:103`, no change. `overview_content`: `:1352` and the new build. `history_content`: `:1155-1230, :1683` and the new
build, no change. `refresh_overview`: `:1399`, `redraw_overview_after_job`, tests, no change to the function.
`tab_and_view`: `:410`, `test_da_g29_users_tab.py:42`, no change.

Tests: T1 (counted with fakes; the package list and Python version part is completed in step 5), T3 (each of the nine tabs, by
address and by click, against `admin_page` with everything drawn; Version history by click against
`history_content`), T4, T5, T6, T7, T8, T9, "Opening..." in the other
bodies, no second refresh at the first open, and the pins of step 2 again.

### Step 5. Part C: the package list never holds up the page
1. `test_python_if_known(settings)` in `da_sandbox_python.py`: the answer when no other Python has to start for it, else None.
   `installed_if_known(settings)` in `da_installed_packages.py`: the kept list, an error known at once, or None.
2. `installed_card(None)` shows "Reading the installed packages...". The existing `installed_list` callback also runs when the
   card appears. One callback for filling, searching and "Check again" means a late first answer cannot replace a
   filtered list.
3. `server_settings_view(settings, wait=True)`; the Admin page passes `wait=False` and gets "Reading the Python version..."
   when it is not known. `repo_view` gives that line an id only then, and a callback that starts from the id fills it.
4. A lock in `_version_of` and in `installed_packages` (C4). A kept list is given without waiting for the lock. Whoever
   waited uses the answer that came in the meantime, also when that answer is an error. "Check again" always reads.

Callers: `installed_card`: `da_admin_page.py:911` (changes). `server_settings_view`: `da_admin_page_callbacks.py:421, :628`
(change), `test_da_admin_repo.py:42, :67`, `test_da_g3_screens.py:62-67`, `test_da_g4_screens.py:17-25`,
`test_da_sonar_client.py:123` (no change, default). `installed_packages`: as in step 1, no change. `_version_of`:
`da_sandbox_python.py:72` only. `test_python`: `da_sandbox.py:65`, `da_build_loop.py:864, :1165, :1352`,
`da_build_flow.py:659`, `da_admin_overview.py:326`, `da_installed_packages.py:51`, `da_sandbox_python.py:136`: no change.
`repo_view`: `da_admin_page.py:333`, `test_da_admin_index.py:27, :74, :75, :86`, no change. `installed_list_action`: `:1336`,
`test_da_g13_admin_installed.py:38, :41, :48`, `test_da_g29_admin_gates.py:57`: no change.

Tests: T2 (the 3 second list, wide margin), the rest of T1, C2, C3, C4 with two threads, and T9 for the new call.

### Step 6. Part D: read the index once
`module_paths` keeps one answer with the path, time and size of the index file, and gives each caller its own copy of the
list. The kept answer is replaced in one assignment, because background jobs call this from their own threads. No index file, or a file that cannot be read: as today, nothing is kept.

Callers: as in step 1, no change. Tests: T10, a damaged file, and changing the returned list does not change the kept one.

### Step 7. The finish
Screenshots at 1366 px (`docs/g37-*.png`), parked items, full batches, ruff, smoke check, code review with the Z5
question, PR.

## Known limits and notes (for the PR body)
- Found, not fixed (Z5): when Overview is refreshed at a later open, its two columns become one, because
  `refresh_overview` returns the inside of the grid without the grid itself (`da_admin_page_callbacks.py:1355`). It is the
  same today. To be parked as G37-a. The first open shows the two columns.
- A job that ends while the catalog is being **edited** does not redraw the catalog lists and gives a console error, as today
  (the read-only list is not on the screen then). Save or Cancel draws them fresh.

## Results
- **Plan review round 1: APPROVED, 0 Must fix, 4 Should fix, 4 FYI.** All taken: the architecture report line is in the
  table (step 4), Version history by click is compared with `history_content` (T3), four old test files are on the
  touch list of step 4 with the reason, an old link value cannot steer a later click (choice 3), step 4 is two
  commits, the comment about the stall check moves with it, and the kept index answer is replaced in one assignment.
- **Step 1 checks:** `tests/test_da_g37_timing.py` is new (T11, 4 tests); it is new behaviour, so there is no red-first run.
  With the Admin page, overview, header, modules, installed packages, tab file and every-page tests: 76 passed. Ruff clean.
- **Step 2, pins:** `tests/test_da_g37_pins_browser.py`, 7 browser tests, all pass with every tab still drawn. Two needed a
  better made-up case first (a search word that fits one capability only, and a capability without a backup senior), and
  one ended its made-up job before the page had seen it run, so it now waits for some polls. No source file changed.
- **Step 3 red first** (`tests/test_da_g37_callbacks.py`, source of step 2): 6 failed. The browser test shows a real problem
  of today: with no Re-check button on the page, "Use build" stays on while a job runs (`Locator expected to be disabled.
  Actual value: enabled`). The other five fail because the new names do not exist yet. **Green after the change:** the
  6 tests pass, and the 7 pins of step 2 stay green.
- **Step 3, how it was built where the plan left room.** The id type of the "Opening..." box (`OPENING_TYPE`) is already in
  `da_admin_page.py`, one file more than the touch list, because the Overview redraw after a job reads it.
  No such box is drawn before step 4, so the list of waiting tabs is empty until then.
- **Step 3 checks:** the new tests, the pins, the watcher, locked buttons, job bar, Admin gates and tab address
  tests: 85 passed. Builder's mistake: the step 3 commit (c63f38d) still had one comment line that was too long for ruff,
  while this line said "Ruff clean". The next commit wraps that comment, and ruff is clean there.
- **Full batches on c63f38d (steps 1 to 3, 23 Dec):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped;
  `test_da_[b-f]*` 1068 passed, 2 xpassed; `test_da_[g-q]*` 1732 passed, 1 skipped; `test_da_[r-s]*` 1107 passed (the G12
  safety net is here); `test_da_[t-z]*` with `test_d[!a]*` 741 passed. Total: 6311 passed, 2 skipped, 2 xpassed, 0
  failed. Smoke check passed. After that only the comment above changed.
- **Step 4 checks:** new `tests/test_da_g37_tabs.py` (T1, T3, B3, B8) and `tests/test_da_g37_browser.py` (T4 to T8, B3),
  T9 as a new line in `tests/test_da_g29_admin_gates.py`. This is new behaviour, so there is no red-first run. First run
  of the 13 test files around it: 167 passed, 1 failed. The failure was the pin for the locked buttons: it looked for the rebuild
  buttons without opening Repository and index, which is no longer drawn then (B1). The pin now opens that tab while
  the job runs, so it also proves that a tab built during a job has the right locks (G37-4). After that: the new browser
  tests and the pins 19 passed, and the seven files that open Admin in a browser 48 passed. Ruff clean.
- **Step 4, how it was built where the plan left room.** The helper is called `_tab_data` (the plan said `_tab_parts`), because
  "part" is already the word of the log line. Version history gets its rows in its two callers, since its first look
  differs between the address and a click (choice 5). `wait_built` in `tests/da_admin_live.py` is the shared wait.
- **Step 5 checks:** new `tests/test_da_g37_packages.py` (T1 for every tab, T2, C2, C3, C4 with two threads, the log line of a
  slow read), T9 as one more line in the Admin gates. First run of the 16 test files around it: 173 passed, 1 failed
  (`test_check_again_forgets_the_cache`). Cause: whoever waited for a read compared clock times, and an earlier test there
  moves the clock 10 minutes ahead. The code now counts the reads and uses no clock for this. After that: 35 passed in
  the five files that touch the list, ruff clean.
- **Step 5, how it was built where the plan left room.** `test_python_if_known` is called `python_if_known`, because pytest takes
  every imported name that starts with `test_` for a test. The spec's names "Installed packages card" and "Tests run
  with" are "Installed on the server" and the line in the closed "Server settings" card, as noted at the branch start.
- **Step 6 checks:** new `tests/test_da_g37_module_paths.py` (T10, another index folder, a damaged or missing index, a caller
  that changes its list). With the module, Admin page and other G37 unit tests: 71 passed. Ruff clean after one line that
  was too long. The full batches were not run again after step 3; step 7 runs them.
- **Step 7, full batches on 6c9d99b (steps 1 to 6, 23 Dec):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped;
  `test_da_[b-f]*` 1068 passed, 2 xpassed; `test_da_[g-q]*` 1787 passed, 1 skipped; `test_da_[r-s]*` 1107 passed (the G12
  safety net is here); `test_da_[t-z]*` with `test_d[!a]*` 741 passed. Total: 6366 passed, 2 skipped, 2 xpassed, 0
  failed. Ruff clean, smoke check passed. Batch 5 was split in two by letter range, for the time limit.
- **Step 7, screenshots** (made-up data, 1366 px wide): `docs/g37-overview-1366.png`, `docs/g37-coding-reading-1366.png` (the
  rules show while the list is still being read), `docs/g37-coding-filled-1366.png`, `docs/g37-repo-1366.png`. They were taken once
  by a script that is not in git, so a test run does not write over them. The Overview problem is parked as G37-a.
- **Code review round 1: PASS, 0 Must fix, 0 Should fix, 3 FYI.** Z5 question: the reviewer found no working function that
  broke, on any Admin tab or outside Admin. The FYI items: (1) a job that ends in the moment the catalog is being built
  for the first time: parked as G37-b; (2) the "started" note of the architecture report was not tested in a browser:
  done, `test_b5_a_started_report_note_stays_...` in `tests/test_da_g37_browser.py`. Its first run failed because the
  made-up rulebook had no architecture rules, and then Project charter has no report line; the test now saves the demo
  rules first; (3) a lost space after `=` in `da_admin_coding_tab.py`: put back.
- **After the review:** `tests/test_da_g37_browser.py` 13 passed, `tests/test_da_admin_coding_tab.py` 9 passed, ruff clean.
  In `src/` only that one space changed after the full batches, so they were not run again.
- **Seen in the new log line** (made-up data, this laptop, cold start): the package list took 3.27 s of a 4.26 s open.
  That fits the spec's code facts; Parts B and C take it out of the first open.
