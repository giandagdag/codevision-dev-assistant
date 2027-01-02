# Fix G52 plan: a waiting rule draft stays visible, its report line moves on, Admin times are Singapore time

Spec: `specs/fix-g-52.md` (v1.0, 2 Jan 2027). Branch `phase-g-fix-52`, cut from `origin/main` at 6ff1254 (the merge of G51, PR #250).
Built in a cloud workspace, because Gian's laptop is off. Commit subjects "G52 step N". The PR goes into `main`, and Gian merges it himself. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start.** The last merged PR is #250 (`phase-g-fix-51`) at 4e46ed5: pull_request run 53244983256 success, push run 53244928214 success. In this workspace, before any change: `ruff check .` says "All checks passed!", the smoke check says "Smoke check passed.", and the four test files nearest to this fix (one with a real browser) give 31 passed.

**The lists of the spec against the code.** Every listed item exists. The line numbers of the spec are still right after G51.
- Banner with Publish, Discard draft, Run report, Download report and the progress line: `draft_banner`, `da_admin_draft.py:77`. It is drawn only by `_content`, `da_admin_page_callbacks.py:736`.
- `open_tab_body` (464) and `admin_content` (418) call the layout directly, as F3 says.
- The "(draft)" mark: `rules_view`, `da_admin_page.py:741`, by `shown_draft`. **It exists on UI standards only.** The read view of Coding standards does not draw the line that carries the mark (`da_admin_page.py:819`), also not today after Check impact. The spec asks for the same picture on the other ways of opening a tab, so this stays: the mark on UI standards, the banner and the draft's values on both. A mark on Coding standards would be new, see "For Gian".
- T1 to T6: all found. A search for `strftime` and for date formats in f-strings over `src/` finds no other place that shows `saved_at`, `resolved_at` or `waiting_since`.
- `saved_at` and `resolved_at` are `AwareDatetime`, and `waiting_since` is the `created_at` of the row, which `to_db_time` saves with its zone. So every one of them can be changed to Singapore time safely.

## Design

**D1, D2, D3.** Three small functions in `da_admin_draft_callbacks.py`, where `open_draft_for` already is (`da_admin_page_callbacks.py` has 2,341 lines):
- `draft_box(settings, tab, draft)`: the banner in its box. These are the lines that are in `_content` today.
- `with_open_draft(settings, tab, version)`: runs `check_stall`, then returns (the version to draw, what the layout needs). Without a draft on this tab: the same version and an empty dict. With one: the version with the draft's rulebook, and `{"notice": [box], "shown_draft": True}`.
- `banner_box_now(...)`: for step 2.

`_content` uses `with_open_draft` when no form is open. With a form open it only runs `check_stall`, as today. `open_tab_body` and `admin_content` call it for the one tab they draw. The layout passes the dict on to `tab_content`: a new last argument `draft_view` of `admin_page`, `_tab_body` and `_tab_content_body`. Only the version's rulebook is replaced, so the number, time and name in the page header stay those of the active version. Version history and the tabs without a form get nothing, because a draft is only made on UI standards or Coding standards.

**D4.** `draft_banner` returns the banner inside `html.Div(id={"type": "adm-draft-box", "tab": tab}, data-draft="<draft id>:<report state>")`. The id is read with `.get("draft_id", "")`, because the draft in `test_da_g14_banner_line.py` has none. One new callback, `on_banner_box`, runs at each tick of `WATCH_ID`. For each box on the page it compares `data-draft` with the open draft of that tab. The same: `no_update`. Not the same: it writes **both outputs together**, `children` (the new banner) and `data-draft` (the new state), so the next tick finds them equal and leaves the box alone. With a form open there is no box, so the callback has nothing to write to.

Changed after code review round 1: the watcher does not write into the box itself. It offers the new banner in a store on the page (`adm-draft-news`), and a small script in the browser draws it (`DRAW_BANNER_JS`). The script draws nothing while a click is open (`adm-draft-click-open`, set by `running=` of the click callback and of Download report), and only when the box still shows what the new banner was made for. What is not drawn is offered again at the next tick. Reason: new buttons on the page make Dash start the click callback again, and it then throws away the answer to a click that is still open.

Two points:
- **The end of a job is also an input** (`DATA_VERSION_ID`), as for the job bars and the locked buttons. Without it a tick that reads the draft just before the report ends would leave "running" on the screen until the next slow tick, 15 seconds later. With it Dash also waits for `on_watch`, so the stall check has run before the box is compared.
- **The box knows the draft, not only the report state** (the words of D4). When the draft was replaced by another one on this tab, the box shows the banner of the new draft. When this tab has no open draft any more (published or discarded in another window, or replaced by a draft on the other tab), the box becomes empty. This matters: Publish and Discard always take the one open draft (`da_rule_publish.py:52`, `da_admin_draft_callbacks.py:91`), so an old banner could publish a draft that it does not describe. The `data-draft` of an empty box is always the empty text. The rule values on the tab are not drawn again, as the spec says: they stay until F5, or Edit and Cancel (see "For Gian"). The box follows at the next tick, at most 15 seconds later when no job runs; in that time Publish still takes the newer draft, as today.

**D5.** `on_banner_line` is not touched. Its line is inside the box, with the same id.

**Who may see it.** `open_draft_for` asks for an Admin. In the watcher a refusal is quiet (`PreventUpdate`), because a line in the audit at every tick would fill it.

**Part T.** `format_singapore_time` at T1, T2, T3 and T5. For T4 and T6 one small function next to it, `format_singapore_date`, gives "02 Jan 2027". Agents already import this module (`da_scorecard_pdf.py`, `da_test_report_view.py`), and it imports neither of the two changed agents, so there is no import circle.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `_content` | `da_admin_page_callbacks.py:616, 663, 665, 668, 678, 697, 718, 733, 1112, 1269, 1279`; handed to `draft_action` and `check_impact` in `da_admin_draft_callbacks.py` | no: same arguments and same result |
| `open_tab_body` | `da_admin_page_callbacks.py:1468`; tests `test_da_g37_tabs.py:76, 86, 108, 127`, `test_da_g37_packages.py:84, 95, 103, 121`, `test_da_g39_admin_line.py:204`, `test_da_g29_admin_gates.py:65` | no |
| `admin_content` | `da_admin_page_callbacks.py:1396`; tests `test_da_g38_agents_view.py`, `test_da_g12_every_page_opens.py:41`, `test_da_admin_overview_screen.py`, `test_da_admin_header.py:32`, `test_da_g29_server_wiring.py:127`, `test_da_g37_timing.py`, `test_da_g37_tabs.py`, `test_da_admin_page.py`, `test_da_admin_repo_screen.py:96`, `test_da_g37_packages.py` | no |
| `admin_page` | `da_admin_page_callbacks.py:441`; tests `test_da_admin_rule_screen.py:80`, `test_da_g5_watcher.py:36`, `test_da_admin_label_scan.py:97`, `test_da_admin_header.py:19, 42`, `test_da_g37_tabs.py:52`, `test_da_admin_page.py:49, 146` | only the first: the new argument is optional |
| `_tab_body`, `_tab_content_body` | `da_admin_page.py` (`admin_page`, `_tab_body`); `da_admin_page_callbacks.py:479`; test `test_da_admin_card.py:40, 49` (`_tab_body`) | `:479` passes `draft_view`. Not the test: the new argument is last and optional |
| `draft_banner` | `da_admin_page_callbacks.py:748`; test `test_da_g14_banner_line.py:35` | the call moves to `draft_box`; the helper of the test (on the list of the spec) |
| `_version_text` (T1) | `da_admin_common.py:164` (`header_version`), `:173` (`version_pill`, a stale form); tests `test_da_admin_header.py:23, 52` | only the test at 23 (on the list of the spec) |
| `_side_panel`, `_timeline_row` (T2) | `da_admin_history_tab.py`; tests `test_da_admin_history.py` | no: no test looks at the time |
| `summary_pdf` (T3) | the Download summary callback in `da_admin_page_callbacks.py`; test `test_da_version_summary_pdf.py` | no |
| `last_changed` (T4) | `da_admin_overview.py` (`build_overview`), drawn at `da_admin_overview_tab.py:96`; tests `test_da_admin_overview.py:211, 245` | no: they look at the start of the text |
| `_waiting_text` (T6) | `da_admin_catalog_tab.py:681`; imported again by `da_admin_page.py:69` | no |
| `_resolved_table` (T5) | `da_admin_catalog_tab.py:563`; imported again by `da_admin_page.py:68` | no |
| `APP_VERSION` | `da_scorecard_job.py`, `test_da_g41_set.py`, `test_da_g41_job.py` | no: they read the constant |

## Tests

New files: `tests/test_da_g52_draft_banner.py`, `tests/test_da_g52_banner_browser.py` (real browser, with `tests/da_admin_live.py`), `tests/test_da_g52_singapore_time.py`. Made-up data, no AI.

| Test | How |
|---|---|
| G52-1 | A draft on Coding standards, and one on UI standards. `open_tab_body` gives the banner, "Publish as v2", "Discard draft" and the new text of the rule, and on UI standards the "(draft)" mark. Also with a stalled report: the banner says "failed" (D2) |
| G52-2 | The same with `admin_content` and the address. The header still says "Active rulebook v1" |
| G52-3 | A draft on Coding standards: every other tab, on both ways, has no banner and no draft value |
| G52-4 | Browser: the report runs, then ends. The banner says "ready" and Download report is there, without a click. Also after a reload the banner is there |
| G52-5 | `banner_box_now` with the same state gives `no_update` twice. Another state gives the new banner and the new `data-draft`, and the tick after that gives `no_update` again. Another draft on this tab gives its banner. A closed draft, or one on the other tab, gives an empty box |
| G52-6 | Browser: Edit, type a text, the report ends, some ticks: the form and the text are still there |
| G52-7 | Discard, and separately Publish: both ways of opening show no banner |
| G52-8 | Version 2 saved at 20:30 UTC on 1 Jan 2027: T1, both places of T2, T3 and T4. Also T5 and T6 |
| G52-9 | `ast` over `src/layouts`: no `strftime` on the three names, and no date format for them in an f-string (that is how T1 was written) |

**Z2, today's behaviour pinned first.** Already held: the banner after a click and its buttons (`test_da_admin_draft_screen.py`), the progress line (`test_da_g14_banner_line.py`), a tab without a draft looks the same on both ways (`test_da_g37_tabs.py`, T3), one stall audit (`test_da_g14_stalled.py`, `test_da_g37_pins_browser.py`). None of these changes, apart from the helper that the spec names.

**Red first.** The tests of a step run before its code. The result goes under Results.

## Touch list (Z3)

| Step | Files |
|---|---|
| 0 | `specs/fix-g-52.md`, this plan |
| 1 | this plan, `src/callbacks/screen_callbacks/da_admin_page_callbacks.py`, `src/callbacks/screen_callbacks/da_admin_draft_callbacks.py`, `src/layouts/da_admin_page.py`, `tests/test_da_g52_draft_banner.py` (new) |
| 2 | this plan, the same two callback files, `src/layouts/da_admin_draft.py`, `tests/test_da_g52_draft_banner.py`, `tests/test_da_g52_banner_browser.py` (new), `tests/test_da_g14_banner_line.py` |
| 3 | this plan, `CLAUDE.md`, `src/agents/da_app_version.py`, `src/agents/da_admin_overview.py`, `src/agents/da_version_summary.py`, `src/layouts/da_admin_common.py`, `src/layouts/da_admin_history_tab.py`, `src/layouts/da_admin_catalog_tab.py`, `src/web/da_web_components.py`, `tests/test_da_g52_singapore_time.py` (new), `tests/test_da_admin_header.py` |
| Close-out | this plan, two pictures for the PR in `docs/` (`g52-draft-after-reload-1366.png`, `g52-version-history-1366.png`), findings of the review |

## Steps

1. **D1 to D3** with G52-1, 2, 3 and 7. Proof: the new file, `test_da_admin_draft_screen.py`, `test_da_g37_*`, `test_da_g29_admin_gates.py`, `test_da_admin_card.py`, and the test files of the callers.
2. **D4 and D5** with G52-4, 5 and 6. Proof: the two new files, `test_da_g14_*`, `test_da_g5_watcher.py`, `test_da_g37_pins_browser.py`.
3. **Part T** with G52-8 and 9, `APP_VERSION` "G52" and "Current phase". "Current phase" comes here and not first, because the spec puts it here and `test_da_g41_set.py` wants the two to agree. The lines are then: G52 in progress, G51 merged (PR #250), G50 merged (PR #249); G49 goes. Proof: the new file, the changed test, `test_da_g41_set.py`, `tests/ops/test_ops_status.py`, and the test files of every changed module and caller.

After each step: its tests, `ruff check .`, the smoke check, commit, push.

Close-out, no build step: the pictures, `git diff --stat origin/main...HEAD`, code review (max 3 rounds, with the question of Z5), the PR. The full run is the GitHub run of the push (G51 spec, table "build in the cloud"); there are no laptop batches. The PR is opened with the GitHub API, because `ops/chief_tick.py pr` belongs to the laptop.

## For Gian (seen, not changed)

The spec marks these as "stays", or they would be new. They are so today after Check impact as well. They go into the PR.

- **Coding standards, a draft waits, a click on a rule in the list:** the list and the card then show the active values, not the draft's (`pick_rule`, `da_admin_page_callbacks.py:1675`).
- **Coding standards, a draft waits, "Refresh from SonarQube":** the sample is drawn with the severity map of the active version (`da_admin_page_callbacks.py:1446`).
- **Coding standards has no "(draft)" mark** next to its rules (see "Checks at branch start").
- **A draft was closed or replaced in another window or on the other tab:** its banner goes, but its rule values stay on the screen until F5. One line in the box could say so, for example "This draft was closed or replaced. Press F5 to see the current rules." That is a new text. A check inside Publish that the draft is still the one on the screen would be the complete cure.
- **New text, added after the code review:** a draft file whose rules do not fit this version of the app shows a red banner with "This draft was made with another version of the app and cannot be opened. Discard it and redo your change. The rules below are the active ones." and only Discard draft. Without it the tab would not open. Gian can change the words.
- `da_admin_index_panels.py:194` and the job times use the server's own clock (spec section 10).

## Results

**Plan review round 1 (2 Jan):** CHANGES NEEDED, 2 Must fix, 4 Should fix, 1 FYI. All worked in.
- Must fix: the "(draft)" mark does not exist on Coding standards (now under "Checks at branch start", and G52-1 follows it); `test_da_admin_card.py` was missing from the table of callers.
- Should fix: both outputs of the watcher are named, and the tick after a redraw is tested; the first plan left an old banner on the screen after the draft was replaced, now the box follows the draft as D4 says; the Refresh from SonarQube is added to the list for Gian; the draft id is read with `.get`.
- FYI, no change: one test uses a time without a zone; it does not look at the time.

**Plan review round 2 (2 Jan):** APPROVE, 0 Must fix, 1 Should fix, 2 FYI, all worked in: the values of a closed draft stay until F5 (a wrong sentence under D4, now corrected and listed for Gian), the 15 seconds until the box follows, and the fixed `data-draft` of an empty box.

**Step 1 (2 Jan, cloud).**
- Red first: `test_da_g52_draft_banner.py` **10 failed, 19 passed**. The 19 check what must stay as it is (no draft on the other tabs, the header).
- After the change: 29 passed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- All 101 test files that use the changed modules, browser tests included: 918 passed, 29 failed. The 29 are browser tests that want no console error, and this workspace blocks the icon website. The 11 files with those 29 were run again with a stand-in for that website (outside the repository): **103 passed, 0 failed**.

**Step 2 (2 Jan, cloud).** From here on all browser tests in this workspace run with the stand-in for the icon website.
- Red first, on the code of step 1: `test_da_g52_banner_browser.py` **2 failed, 2 passed**. The two G52-4 tests still read "Impact report: running." after 20 seconds. G52-6 and the test of the unchanged button passed from the start: they prove that something stays the same. The new G52-5 tests could not be loaded, because `banner_state` did not exist.
- After the change: both G52 files and `test_da_g14_banner_line.py`: 43 passed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- The 93 test files around the Admin page (`g14`, `g37`, `admin`, `rule`, `g12`, the watcher, the gates): **865 passed, 0 failed**.

**Step 3 (2 Jan, cloud).**
- Red first: `test_da_g52_singapore_time.py` **7 failed, 1 passed**. The one that passed proves that the check of G52-9 can find both ways of writing a time.
- After the change: 273 test files that use a changed module, plus `test_ops_status.py`, browser tests included: **3458 passed, 1 skipped, 0 failed**. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- Only the existing tests that the spec names were changed: one line in `test_da_admin_header.py` and the helper in `test_da_g14_banner_line.py`.

**Code review round 1 (2 Jan, da764a0):** FAIL, 1 Must fix, 1 Should fix, 3 FYI.
- Must fix: when the watcher drew or emptied the box while a click was still being answered, the answer to Publish, Discard or Edit was lost on the screen (the work itself was done). Red first: with an answer that is 3 seconds late, the tests for Discard, Publish and Edit failed, and so did a test with a banner that was already on its way. The cause and the cure are under D4.
- Should fix: a draft that does not fit the app any more stopped the tab from opening (`ValidationError`). Red first: 2 failed. Now the tab opens with the active values and a banner with one plain line and Discard.
- FYI done: the example date in a comment of `da_admin_overview.py`. FYI not done: the box does not follow a version that was published elsewhere (Publish refuses in plain words, as today); the click on a rule is in "For Gian".
- Added: a click that fails on the server does not stop the banner from following the report.
- After the change: 273 test files that use a changed module, browser tests included: **3421 passed, 1 skipped, 0 failed**. The 9 tests of `test_da_g52_banner_browser.py` passed in 4 more runs in a row. `ruff check .`: all checks passed. Smoke check: "Smoke check passed." The four checks of Gian (spec section 9) were done in a real browser with the real report job: no console error.
- GitHub: push run 53288741818 of step 1 (bd527ac): success. Steps 2 and 3 were still running.

**Code review round 2 (2 Jan, e24ff2e):** PASS, 0 Must fix, 2 Should fix, 2 FYI. The reviewer took the click check out in memory: the four tests of the slow click failed, so they do test the fix.
- Should fix, both parked as G52-a in `specs/parked-items.md` (rare, no data lost, F5 repairs the screen): two clicks that overlap on a slow server, and a connection that drops during a click.
- FYI: one more place that reads a draft without protection, older than G52 (also in G52-a); a banner that was not drawn waits for the next tick.
- GitHub: push runs of step 1 (53288741818), step 2 (53289560415) and step 3 (53290347536): success.
- No source or test changed after this review. The GitHub run of the PR is the full run that counts.
