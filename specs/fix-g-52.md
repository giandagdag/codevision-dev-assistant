# Fix G52: a waiting rule draft stays visible, its report line moves on, and Admin times are Singapore time

Version 1.0, 2 Jan 2027. Approved by Gian in chat (11:24 SGT), from findings 6, 7 and 8 in
`claude/user-guide-requirements.md`. Handoff note and spec for another thread. Points marked **(chat)** were added by
Claude chat after reading the code and trying the fix in a real browser. Gian can change them before the build.

**Lane: full, small (3 steps).** It changes callbacks, so not the quick fix lane.
**Start only after G51 is merged** (G51 Part 0 makes GitHub green again). Branch `phase-g-fix-52`, cut from the newest
`origin/main`. Commit this spec as `specs/fix-g-52.md` first. Commit subjects "G52 step N". PR into `main`.
Z2, Z3 and Z5 of G13 Part 0 apply. **Protected folders:** no step changes `ops/` or `.claude/`.
**No new library. Public repo rule:** made-up data only.

**Building while Gian's home laptop is off:** the table "Gian's home laptop is off: build in the cloud" in
`claude/fix-g-51-spec.md` applies here too, with the branch name of this fix. Gian merges the green PR himself. If the
laptop is on by then and the chief runs, ask Gian which way he wants.

## 1. Facts (read and tried 2 Jan at d4e664b)

| # | Fact |
|---|---|
| F1 | UI standards and Coding standards save a change as a **draft** (Check impact). A blue banner then has Publish, Discard draft and Download report |
| F2 | After a page reload the banner is gone, and the tab shows the old values as if there were no draft. The draft is still there. Edit, then Cancel brings it back |
| F3 | Cause: only `_content` in `da_admin_page_callbacks.py` draws the banner. Since G37 a tab is first drawn by `open_tab_body` (a click) or by `admin_content` (an address such as `/admin?tab=coding`). Both go around `_content` |
| F4 | The banner says "Impact report: running." and did not change on screen in 24 seconds, though the report was ready. `on_banner_line` refreshes only the small progress line, never the banner with its state and buttons |
| F5 | Times saved with a zone (UTC) are shown without changing them to Singapore time, so they are 8 hours behind: see T1 to T6. The draft banner, the Inbox, the Users tab and the chat are right |

## 2. Pieces

### Part D. The draft banner

| # | Piece |
|---|---|
| D1 | **(chat)** One helper, for example `with_open_draft(settings, tab, version)`, gives the draft's values, the banner and `shown_draft`. `_content`, `open_tab_body` and `admin_content` all use it. Then no way of opening a tab can forget the draft |
| D2 | The stall check (`check_stall`, G14 I5) runs before the banner is drawn, also on these two ways |
| D3 | Edit mode stays as it is: no banner while a form is open |
| D4 | **(chat)** The banner sits in its own box that knows the draft and the report state. The page's watcher (`WATCH_ID`) draws the box again **only when that state changed**. So the buttons never jump while somebody clicks. Nothing else on the tab is drawn again |
| D5 | The small progress line keeps working as today (G14 I6) |

### Part T. Singapore time

Use `web.da_web_components.format_singapore_time`, which gives "02 Jan 2027 11:14", the form the other screens use.

| # | Where | Today |
|---|---|---|
| T1 | `layouts/da_admin_common.py::_version_text`: "Published ..." next to "Active rulebook" | `2027-01-02 03:14` |
| T2 | `layouts/da_admin_history_tab.py` 99 and 142: the version list and "Saved by ... on ..." | the same |
| T3 | `agents/da_version_summary.py` 69: the version summary PDF | the same |
| T4 | `agents/da_admin_overview.py` 397: "v3 by ... on 2027-01-02" in the Overview table | the UTC date. Wrong before 08:00 |
| T5 **(chat)** | `layouts/da_admin_catalog_tab.py` 1056: the "When" column of the resolved list | UTC |
| T6 **(chat)** | `layouts/da_admin_catalog_tab.py` 503: the date a file started to wait | UTC date |

For T4 and T6 show the date only.

## 3. Screens and flows this touches

**Admin, UI standards and Coding standards, read view**

| Item | Mark |
|---|---|
| Draft banner when the tab is opened (click, reload or address) | new there |
| Rule values and the "(draft)" mark while a draft waits | changes: the draft's values also show on those ways |
| Banner text "Impact report: ..." and Download report, after the report ends | changes: by itself |
| Publish, Discard draft, Run report, Edit, progress line, rule list, rule card, all other cards | stays |

**Admin, all tabs, header:** "Published ..." changes (value only).
**Admin, Version history:** times change (value only). Everything else stays.
**Admin, Overview, Rulebook table:** the date changes (value only). Everything else stays.
**Admin, Capability catalog, Review queue:** the "When" and waiting dates change (value only). Everything else stays.
**Version summary PDF:** the time changes (value only).

Builder, plan step 1: check these lists against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## 4. Saved data from older versions: what still reads it

No table or saved value changes. Times stay saved in UTC; only the screen and the PDF change. A draft file from before this
fix shows its banner again at the next opening. PDFs that were already downloaded keep the old time.

## 5. Tests (red first)

- **G52-1** Given an open draft on Coding standards, when the tab is opened by a click (`open_tab_body`), then the banner,
  Publish, Discard draft and the draft's values are there. The same for UI standards. Red today.
- **G52-2** The same by the address `/admin?tab=coding` (`admin_content`). Red today.
- **G52-3** Given a draft on Coding standards, then UI standards and every other tab show no banner and the active values.
- **G52-4** Real browser: given "Impact report: running.", when the report ends, then the banner says "ready" and Download
  report is there, without a click. Red today.
- **G52-5** Given no change of the report state, then a tick of the watcher gives `no_update` for the banner box.
- **G52-6** Given an open form on that tab, when the watcher ticks, then the form and its text stay.
- **G52-7** Given a draft that was published or discarded, when the tab is opened again, then there is no banner.
- **G52-8** Given a version saved at 20:30 UTC on 1 Jan 2027, then T1, T2, T3 show "02 Jan 2027 04:30" and T4 shows
  "02 Jan 2027".
- **G52-9** Given `src/layouts`, then no `strftime` is called on `saved_at`, `resolved_at` or `waiting_since`.

**Existing tests that change on purpose, and no others found in the trial:**
- `test_da_admin_header.py::test_the_header_shows_version_date_who_and_no_history_button` (T1)
- `test_da_g14_banner_line.py::test_the_drawn_banner_has_the_line_with_a_per_tab_id`: its helper `_line_of` looks one level
  deep, and the banner now sits in a box. Change the helper, not what it checks
- A test that compares the app version or the "Current phase" lines

## 6. Trial in a cloud copy (2 Jan, d4e664b)

D1, D2, D4 and T1 to T6 were tried in a real browser with demo data. The report went from "running" to "ready" by itself in
about 7 seconds and Download report appeared. The banner was there after a reload and by the address. Discard removed it.
No console error. 904 Admin-related tests without a browser: 900 passed. Two failures are the two above. The other two
(`test_da_admin_catalog_screen.py`) came from the demo index in that copy and pass in a clean one. The browser tests were not
run. The trial was not pushed, and G52-1 to G52-9 are not written yet.

## 7. Steps

1. D1 to D3 with G52-1, 2, 3 and 7.
2. D4, D5 with G52-4, 5 and 6.
3. Part T with G52-8 and 9. `APP_VERSION` to "G52" and "Current phase" in `CLAUDE.md`. Checks, code review, PR.

## 8. Acceptance

G52-1 to G52-9 pass. The GitHub run is green, ruff is clean, the smoke check passes. The PR has screenshots of a draft after a
reload, and of Version history.

## 9. Check by Gian

1. Admin, Coding standards: change a severity, write a note, press Check impact. Wait: the banner changes to "ready" by itself.
2. Press F5 and open the tab again: the banner is still there.
3. Press Discard draft.
4. Version history: the newest time is the time on your clock.

## 10. Not in this fix

- **(chat)** A line "A rule draft is waiting" on the Overview. Useful, but new. Ask Gian if he wants it later.
- The Index job, its refresh list and the audit file use the **server's own clock**. Where the server runs on Singapore time
  they are right. **Check at work:** start a Delta rebuild and compare the time with your watch. If it is 8 hours behind, that
  needs its own fix.

## 11. After the merge

Write "BUILT, PR #..., <date>" at the top of `claude/fix-g-52-spec.md`, with one line for each thing that was built
differently from this spec. Then do `claude/user-guide-update-checklist.md`.
