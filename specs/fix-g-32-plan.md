# Fix G32 plan: sign-in follow-ups

Spec: `specs/fix-g-32.md`. Branch `phase-g-fix-32` (cut from `origin/auto/phases-7-10` after G33 merged, PR #209). PR goes into `auto/phases-7-10`.
Commit subjects "G32 step N". Z1 to Z5 of G13 Part 0 apply.

## Step 0: panel check against the code (done at branch start)
- Sign-in pages: `da_sign_in_pages.py` has the fields, buttons and messages; the list in the spec matches. Nothing extra.
- Home: `da_home_search.py` has switch, search box, count line, result card, search table, Everyone table, Owner column, Assign owner. Matches. Mine list is `_requests_table` (stays).
- Admin Users tab and Inbox account cards: `da_account_cards.py` + `layouts/da_inbox_accounts.py` (cards), `da_users_list.py` (rows). Matches. No listed item is missing.

## Steps

### Step 0b: Current phase in CLAUDE.md
Replace the G33 "in progress" line with: Fix G32 in progress (spec, plan, branch), G33 merged (#209), G29 merged (#202). Drop the G28 line. Keep the file under 6,000 bytes.

### Step 1: Part 1, the tab icon no longer breaks forms (S1 to S4)
Callers of `guard()` / `OPEN_PATHS` / `install_sign_in`: `tests/test_da_g29_sign_in_pages.py:60` (open-rule test reads `OPEN_PATHS`; `/favicon.ico` has no Flask rule so it is never visited: no change), `tests/test_da_g29_session.py:19` (monkeypatches `OPEN_PATHS`: no change), `tests/test_da_g29_session.py:101` (G29-17 idle test lives here: must still pass, no change), `install_sign_in` at `src/web/da_home_web_server.py:107`, `tests/test_da_g29_session.py:31`, `tests/test_da_g29_sign_in_pages.py:28` (signature unchanged: no change).
- Step 1 checks run both `tests/test_da_g29_session.py` and `tests/test_da_g29_sign_in_pages.py`.
- Red first: new test file `tests/test_da_g32_sign_in_guard.py`: load `/request-account` and `/login`, GET `/favicon.ico` and GET `/nowhere`, then POST the form with the first token; assert no time-out message and that the account row is saved as pending (G32-1). Run it alone, paste the failure here.
- Fix `src/web/da_sign_in.py`: add `/favicon.ico` to `OPEN_PATHS`. In `guard()`, with no `lan_id` return `_no_session()` without `session.clear()`; clear only when a signed-in session is idle (keep today's idle test G29-17).
- Check: new test and `tests/test_da_g29_sign_in_pages.py` pass; test that an idle signed-in session is still cleared (S4).

### Step 2: Part 4, a pending Admin-list account turns active at sign-in (F1 to F4)
Callers of `check_sign_in`: `src/web/da_sign_in_pages.py` (sign-in POST, needs no change: it reads `SignInResult`), `tests/test_da_g29_*` (pending message test uses a LAN ID not on the list: stays). `account_cards` is used by `da_inbox_page_callbacks.py` and `layouts/da_inbox_accounts.py`; `da_users_list.py` reads the status value only.
- Red first: `tests/test_da_g32_auto_activate.py`: pending account on the list + right password signs in as Admin; wrong password changes nothing; not on the list stays pending; rejected and disabled never change; audit `account_auto_activated`; Inbox card is `approved` with the line "Turned active at sign-in: on the Admin list."; Users row status active.
- Fix in `da_accounts.check_sign_in`: after the password check, if status is PENDING and `is_on_admin_list`, use `update_account_if_status(PENDING -> ACTIVE)` with `decided_by = AUTO_ACTIVATED` ("sign-in, Admin list"), `decided_at` now, then carry on as active (re-read the row; a lost race falls to `_not_active`). Audit via `_audit`.
- `da_account_cards`: unchanged query (it shows ACTIVE rows with `decided_by`); `layouts/da_inbox_accounts._card` prints the F2 line when `decided_by == AUTO_ACTIVATED`. Callers of `_card`: `account_section` at `src/layouts/da_inbox_accounts.py:23` only; it does not change.
- F4: one README line, noting that `is_on_admin_list` also reads `DA_ADMIN_IDS` when `da_admins.json` is missing.

### Step 3: Part 3, status pills in Everyone, search and result card (V1 to V4)
Callers of `everyone_table`, `search_results`, `result_card`, `_table`: `da_developer_assistant_page_callbacks.py:774,776` (both change to pass notes); `tests` that read cell text (Grep `everyone_table|search_results` in tests before the edit and fix each).
- Red first: `tests/test_da_g32_pills.py` walks the drawn tables and finds a Badge in each Status cell, never a raw code; escalated request shows "Escalation required, with <name>".
- `da_home_search`: take `notes: dict[str, str]` (default `{}`), use `parts.status_pill`; `result_card` shows "Step:" + pill then "Updated:".
- Callback `_draw_home`: gather the ids of search rows or card, Everyone rows and Mine rows into ONE `pill_notes(settings, ids)` call per draw (today Mine already calls it at line 779). A test counts the calls (monkeypatch) and expects 1.
- Screenshots of Mine, Everyone, search at 1366 px for the PR.

### Step 4: Part 2, the first page after sign-in (P1 to P4)
- P1: `tests/test_da_g32_first_page.py` starts the real app in a fresh subprocess (`create_app()` and the Flask test client inside the subprocess), signs in, and posts the page-routing callback once. The subprocess gets `DA_LLM_PROVIDER=fake`, a temp database and a temp `da_admins.json` through its environment: never `.env` or the real database. The work entry is not in this repo (README says `da_home_web_server.py` stands in for CodeVision's own app): if P2 finds a work-only start file, I open a needs-gian issue and add a README note as the fallback. Must fail first with `ImportedInsideCallbackError` or 500. If it does not fail: write what was tried here and stop.
- P2: name the library and module (compare `dash._get_paths`/the component registry before and after, or log `sys.modules` growth during the callback). Write the finding here.
- P3: import it at start in `da_home_web_server.py` and the work entry the finding names. Never `_allow_dynamic_callbacks`.
- P4: guard test: first call of `/`, `/admin`, `/inbox`, the test report page and the capability map returns 200 in a fresh process.

### Step 5: finish
Full pytest in 5 batches, the G12 safety net tests, ruff, smoke check (signed-in test account), code review (max 3 rounds, results written under Results), PR via `chief_tick.py pr`. Name the page paths in P4 once P2 is done.

## Notes
- No `ops/` or `.claude/` change. No database change.
- Each run builds at most 3 steps; the rest continue by `chief_tick.py next`.

## Results
- Step 1 DONE. Red: 4 of 5 new tests failed ("This page timed out", and sign-in answered 200 not 302); the idle test passed already (S4 kept). After the fix: 23 passed (new file + `test_da_g29_session.py` + `test_da_g29_sign_in_pages.py`). `/favicon.ico` is also cleared of `session.clear()` because `guard()` no longer clears without a `lan_id`; the `_account_problem` path is untouched.
- Step 2 DONE. Red: the G32-5 test failed (kind `pending`), G32-6 test passed already. After: 40 passed (new file + g29 accounts, inbox accounts, users tab). The README had no sign-in setup section, so a short "Sign-in setup" section was added with the F4 sentence and the `DA_ADMIN_IDS` fallback note.
- Step 3 DONE (code and tests). Red: 3 TypeErrors/failures. After: 3 new tests pass, plus 54 existing Home, gates and review-fix tests. The pill text reads "ESCALATION REQUIRED, with <name>" (upper case, as the Mine list draws it via `display_status`). **Screenshots at 1366 px (V4): not taken in this run (no browser here); open for the PR.**
  Added on 22 Dec: the screenshots are taken, `docs/g32-mine-1366.png`, `docs/g32-everyone-1366.png`, `docs/g32-search-1366.png` and `docs/g32-card-1366.png` (made-up data). The pill is the same in all four. The senior reads "with Admin" there because the made-up catalog routes the request to the Admins.
- **Step 4 DONE (P1 to P4). It was parked first (WAITING #213); the answer on #213 named the cause, and it was then reproduced here before the fix.**
  - P2, the finding: the late library is our own `da_part_boundary`. While Dash creates a component it imports the component's namespace by its bare name (`base_component.py` line 172). `PartBoundary` has the namespace `da_part_boundary`. The real start, `python src\web\da_home_web_server.py`, leaves `src/web` on Python's search path, so the name is found and `da_part_boundary.py` is loaded a second time inside `show_page_in_boundary`. The registry grows during the callback and Dash answers 500. On F5 the copy is already in memory, so the page opens.
  - P1, red: with `src/web` on the path of the test process, as the real start has it, 2 of 5 tests failed (Home and the request page): `component libraries imported inside a callback: ['da_part_boundary']`, and the server log said "Component library was imported during callback."
  - P3, the fix: `src/web/da_part_boundary.py` registers itself in `sys.modules` under the bare name, so Dash gets the module that is already loaded. It works for any start file, because the start file must import this module anyway. `_allow_dynamic_callbacks` is not used.
    Callers: `src/web/da_home_web_server.py:67` (`add_boundary`), `da_developer_assistant_page_callbacks.py:209` (`PartBoundary`), `tests/test_da_g15_boundary_browser.py:17`. None needs a change.
  - After the fix: 22 passed (the new file, the G15 boundary browser tests, the home server tests and the G29 wiring tests). In a real browser, with a new server process each time, Home, a request, Admin and Inbox opened with no 4xx or 5xx reply.
  - Why it did not show at first (three tries, kept for the record; all three missed `src/web` on the path):
  - Tried 1: `create_app()` in a new Python process, sign in with a test account, fetch the page, the layout and the callback list, then fire every callback a browser fires on a page load. Home, Admin, Inbox: no 500, no late library.
  - Tried 2: the same, with `da_home_web_server.py` run through `runpy`, which was wrongly taken for the real start: it does not put `src/web` on the path. Same result.
  - Tried 3: the same `runpy` start on a real port with a real browser (Playwright), a new server process for each of Home, one request, Admin and Inbox, with a saved request in the database. Every callback answered 200 or 204, no error in the server log, no "Opening..." left on the screen.
  - What the registry shows: before the first page Dash already knows `dash`, `dash_mantine_components`, `dash_iconify`, `dash_cytoscape` and `web` (our `PartBoundary`). A scan of the installed packages finds components in the first four only. That scan did not think of a second copy of our own module.
- Step 4, P4 DONE: `tests/test_da_g32_first_page.py` with `tests/da_first_page_child.py`, 5 passed. Pages: `/`, `/admin`, `/inbox`, `/dev-assistant/capability-map`, and `/?request=<id>` of a built request, because the test report has no address of its own any more (it is the Tests tab, Fix G5). Proof that the guard bites: with a made-up component library created inside `show_page`, the Home test failed with `component libraries imported inside a callback: ['late_lib']` and the server log had the exact #205 text; the temporary lines were removed.
- Found, not fixed (outside this spec): `da_capability_map_callbacks.py:206` returns only the card lines, but the callback has two outputs (the card and its `data-scope`), so touching a bubble with the mouse on the capability map gives a 500 unless there happen to be two lines. Likely fix: return the lines and `scope`.
- Test batches on commit 358a294, before the step 4 fix (one line in `da_part_boundary.py`); they run again on the final code after code review: `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped; `test_da_[b-f]*` 1039 passed, 2 xpassed; `test_da_[g-q]*` 1565 passed, 1 skipped; `test_da_[r-z]*` 1728 passed; `test_d[!a]*` 120 passed. Batch 5 was split because two of its four patterns match no file, and pytest then refuses the whole command. Smoke check passed; ruff clean.
- **Code review round 1 (22 Dec): 1 Must fix, 4 Should fix, 4 FYI.**
  - Must fix, done (#214): F1 let anyone with a listed LAN ID that has no account yet become Admin without the setup code, at any time, not only for requests made before `da_admins.json` existed (the risk the spec says Gian accepted). **Answered 22 Dec: option A.**
    Done: `request_account` marks a pending account whose LAN ID is already listed (or whose list file cannot be read) with `decided_by` = "an Admin must approve", and `_turn_active_on_admin_list` skips a marked account. An Admin's decision overwrites the mark. No table or column was added, and the mark is not shown on any screen: the Inbox reads `decided_by` only for decided accounts. Accounts saved before G32 have no mark, so they count as made before the list.
    Red: 4 new tests failed (`assert 'ok' == 'pending'`): listed with no code, listed with a wrong code, rejected and asked again once listed, and a broken list file. After the fix: 66 passed (the G32 account and first-page tests, five G29 account files, the docs tests).
    Callers of `request_account`: the request page in `src/web/da_sign_in_pages.py`, unchanged (same result object). The first-page test now asks before it writes the list. The README says the first Admin needs `DA_ADMIN_SETUP_CODE`. The spec has Gian's choice under Part 4.
  - Should fix, done: `pill_notes` now reads the notes of all rows in one query (`read_newest_escalations` in `db_tbl_da_escalation.py`). Callers: `_draw_home` in `da_developer_assistant_page_callbacks.py:780` and `tests/test_da_inbox.py:417`, both unchanged because the result has the same shape. A test counts the reads and checks that the newest escalation wins.
  - Should fix, done: the pills test now proves the notes reach a search by full ID (the card) and a word search (the table).
  - Should fix, done: the first-page test sends its audit lines to the temporary folder. Before this, each run added made-up "Ada Min" lines to the local file `src/data/da_code_index/da_admin_audit.json` (not in Git). Those lines are still there; Gian can remove them.
  - Should fix: the batches ran again on 695e4e4 (before the #214 change): 735 passed; 928 passed, 1 skipped; 1039 passed, 2 xpassed; 1566 passed, 1 skipped; 1728 passed; 120 passed. Smoke check passed. They run once more on the final code.
  - FYI: a rejected LAN ID that asks again is part of the question in #214. The raw "Updated:" time and the older G29 tests that write to the same local audit file are not changed here. The `/favicon.ico` answer needs nothing.
- **Code review round 2 (22 Dec): PASS, 0 Must fix.** 1 Should fix: the batch counts on the final code, below. 2 FYI: the README now says that a request made while the Admin list cannot be read also waits for an Admin; and a sole Admin who mistypes the setup code stays pending with nobody to approve the request (known gap: the row must be fixed by hand in the database, or a second person on the list must sign up with the right code and approve it).
- **Final batches on 16cc61d (all code, G32-7):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped; `test_da_[b-f]*` 1039 passed, 2 xpassed; `test_da_[g-q]*` 1570 passed, 1 skipped (the G12 safety net is in this one); `test_da_[r-z]*` 1728 passed; `test_d[!a]*` 120 passed. Total: 6120 passed, 2 skipped, 2 xpassed, 0 failed. Ruff clean, smoke check passed with a signed-in test account.
- Found, not fixed: the search result card prints "Updated:" as a raw time stamp (see `docs/g32-card-1366.png`), because the row carries the stored value.
