# Fix G37: Admin opens fast, one tab at a time

Version 1.0 APPROVED, 22 Dec 2026 SGT. From Gian's work test of 22 Dec, finding 6 (a detailed finding,
so no Assumptions questions). Points marked **(chat)** were added by Claude chat.

**Lane: full.** **Queued after Fix G36.** Branch `phase-g-fix-37`, cut from the newest `origin/main`.
Builder: commit this spec as `specs/fix-g-37.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff,
smoke check, screenshots. Commit subjects "G37 step N". PR into `main`; the chief merges. **G13 Part 0
(Z1 to Z5) applies word for word**: no working function may break.

**Public repo rule:** made-up data only. No work timings, paths or package names in tests, PR or issues.

## 0. Goal

The first click on Admin shows the page at once. Slow work runs only for the tab that needs it, and
never holds up the rest of that tab.

## 1. Code facts (read and measured 22 Dec at 303805f, the G32 branch)

- The file is `src/callbacks/screen_callbacks/da_admin_page_callbacks.py` (not `src/web/`).
  `admin_content` (line 393) builds the data for every tab, and `layouts/da_admin_page.py::admin_page`
  draws all 9 tabs.
- **(chat) Most likely the slow part:** drawing the hidden **Coding standards** tab calls
  `installed_packages()` (`_coding_extras`, about line 911). That **starts the other Python** and lists
  every installed package. The answer is kept for 10 minutes (`CACHE_SECONDS`), which fits "slow the
  first time". The hidden **Repository and index** data also asks that Python for its version
  (`server_settings_view` → `test_python`).
- Measured with made-up data (40 rulebook versions, 600 modules, 9,000 index pieces): the whole page
  took 0.3 s once warm. With the package list made 3 s slower, the first open took 3.2 s and the second
  0.04 s.
- So the data named in the finding (timeline, counts, queue, overview, health) was fast here. **The work
  laptop's own split is not measured yet.** That is why Part A comes first.
- If only the tabs are split, the same wait moves to the first click on Coding standards. Part C stops
  that.
- `module_paths` reads the whole index file again at each call: 3 times in one page open.
- These callbacks name fixed items in a tab that would not be drawn yet. Dash does not run a callback
  when some of its fixed items are missing (seen before in parked item P38):

| Callback | Needs items from |
|---|---|
| `TABS_TO_ADDRESS_JS` (the address follows the tab) | Capability catalog (`adm-cat-view`) |
| `on_bars` (progress bars, stall check) | Capability catalog |
| `on_lock` (buttons locked during a job) | Capability catalog and Repository and index |
| `on_job_ended` (redraw after a job) | Overview and Capability catalog |
| Users list | Users |
| `refresh_header_version`, `refresh_on_open`, `refresh_overview_on_open` | the tab body boxes |

## 2. Pieces

### Part A. Measure

| # | Piece |
|---|---|
| A1 | When Admin opens or a tab is built, write **one** app log line: the tab, the total time, and the time of each part (timeline, queue, overview, health, settings, module list, package list). Names and seconds only: no path, no person, no rule text |

### Part B. Build a tab when it opens

| # | Piece |
|---|---|
| B1 | `admin_content` gets the data for, and draws, only the tab that opens: the one from the address or the remembered tab, else Overview |
| B2 | Every tab keeps its title and its body box (`adm-body-<tab>`) from the start. A body not built yet shows "Opening..." |
| B3 | The first click on a tab builds its body. After that it stays, as today: search text, filters and scroll position are kept. Overview and Version history still refresh at each open, as today, but not twice on the first open |
| B4 | The Admin check runs on each of these calls, as in the other Admin callbacks |
| B5 | Every callback in the table above keeps working before **and** after its tabs are built. Suggested: split it per tab, or use pattern IDs that accept an empty list, like `on_banner_line` already does. The plan lists each one with its solution |
| B6 | The stall check in `on_bars` runs on every poll whatever tab is open, as today |
| B7 | A job that ends while a tab is not built does nothing to that tab. It gets fresh data when it opens |
| B8 | Links from Overview to another tab ("Go to", the Review queue link), "Edit" from a rule or a golden example, and an address with `?tab=` and `view=` open the right tab **and** the right view on the first click |
| B9 | While a tab is being edited the other tabs stay locked, as today. Building a tab never replaces a form that is open |

### Part C. The package list never holds up the page

| # | Piece |
|---|---|
| C1 | Coding standards draws at once. The Installed packages card shows "Reading the installed packages..." and fills by itself |
| C2 | A list from the last 10 minutes shows directly. "Check again" and the error text work as today |
| C3 | The "Tests run with" line in Repository and index works the same way when the Python version is not known yet |
| C4 | Two people opening it at the same moment start the other Python once, not twice |

### Part D. Read the index once

| # | Piece |
|---|---|
| D1 | `module_paths` keeps its answer until the index file changes (path, time and size), so one tab reads the file once. With no index file it works as today |

## 3. Steps (suggested)

1. Part A. 2. Tests that pin today's behaviour of every callback in the table. 3. Part B. 4. Part C and
Part D. 5. Screenshots, full checks, code review, PR.

## 4. Tests

| # | Test |
|---|---|
| T1 | Opening Admin on Overview never calls `installed_packages`, `test_python`, `module_paths` or the health of another tab (counted with fakes) |
| T2 | With the package list made 3 s slow: Admin opens in under 1 s, and Coding standards shows its rules before the card fills |
| T3 | Each of the 9 tabs opened first from the address, and by click: the same content as today |
| T4 | Browser test: open Admin, wait for 3 polls on Overview, open every tab. No console error about a missing item |
| T5 | A job that starts and ends while only Overview is built: Overview refreshes. Then Capability catalog opens with the new data and the right locked buttons |
| T6 | Every link in B8 on the first click after opening Admin |
| T7 | Search text and filters are still there after going to another tab and back |
| T8 | Edit a tab: the others are locked. Save: the header shows the new version |
| T9 | A person who is not an Admin gets the refusal from every new call |
| T10 | A changed index file gives new module paths; an unchanged one is read once |
| T11 | The log line has names and seconds only |

T1 counts calls on purpose. A time limit alone fails at random on a slow machine, so T2 uses a wide
margin.

## Screens and flows this touches

**Admin console, frame**

| Item | Mark |
|---|---|
| Title, version label, 9 tabs, their order and purpose lines | stays |
| Tab body | changes: built when first opened; "Opening..." until then (B2, B3) |
| Address and remembered tab | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Coding standards and Repository and index**

| Item | Mark |
|---|---|
| Installed packages card | changes: fills after the tab shows (C1) |
| "Check again" | stays |
| "Tests run with" line | changes: fills after the tab shows when not known yet (C3) |
| Every other card, table, button and Edit | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Overview, Project charter, Capability catalog, UI standards, Build and test, Version history, Users**

| Item | Mark |
|---|---|
| Every item | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

Nothing saved changes: no database, rulebook, index or setting. The remembered tab reads as today.

## Protected folders

No step changes `ops/` or `.claude/`.

## Out of scope

- Other pages (Home, Inbox, capability map).
- Making the package list itself faster, or changing the 10 minutes.
- Any other slow part that the log line shows at work. That becomes a new finding.

## Acceptance criteria (Given / When / Then)

- G37-1 Given a fresh app, when an Admin opens Admin, then only the opened tab is built and the other
  Python is not started.
- G37-2 Given a tab not opened yet, when it is clicked, then it shows the same content as before G37.
- G37-3 Given a slow package list, when Coding standards opens, then the rules show first and the card
  fills later.
- G37-4 Given a background job, when it runs or ends, then bars, locked buttons and lists are right on
  every tab, whether it was open or not.
- G37-5 Given any link into a tab, when it is the first click after opening Admin, then the right tab
  and view open.
- G37-6 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Start the app fresh, sign in and click Admin. It should open in about a second.
2. Click Coding standards. The rules show first, then the package card fills.
3. If anything is still slow: note the names and seconds from the log line in the terminal.
