# Fix G29 plan: Interim sign-in, accounts and who-sees-what

Spec: `specs/fix-g-29.md` (v1.0, approved). Branch `phase-g-fix-29`, cut from `origin/auto/phases-7-10`
at df769cf (G28 merged). PR into `auto/phases-7-10`. Commit subjects "G29 step N".
Gian's rule: do not break anything; when unsure, stop and ask.

## Design choices (fail closed; old tests stay green through one test-only switch)

- **D1. The sign-in guard is `install_sign_in(app, settings)` in a new file `src/web/da_sign_in.py`,
  and `create_app(sign_in: bool = True)` calls it by default** (plan review fix: fail closed).
  Any start path (`main()`, a work wiring that imports `create_app()`) is guarded unless it
  passes `sign_in=False`. Only `tests/conftest.py` turns the guard off, through an autouse fixture
  that sets the switch of D2 off; the ~30 old test files that call `create_app()` or the
  callbacks with no session therefore run as today (Z4). A test outside the fixture's reach
  (`monkeypatch.undo` of the switch) proves a plain `create_app()` has the guard (G29-1) and that
  `main()` calls it with the default. README work wiring (`README.md:755-758`,
  `docs/build-work-test.md:141-151`) registers callbacks into CodeVision's own app: those callbacks
  call `current_user()`, which is strict by default, so they refuse with no session.
- **Switch wording, once:** the conftest fixture sets `SIGN_IN_OFF_FOR_TESTS = True`, and the
  `before_request` guard, the layout function (D3c) and `current_user()` all read that switch
  when a request arrives. With it True, a test client call to `/` is served as today (no
  redirect); `install_sign_in` still registers the guard, so a test that sets it False gets the
  real guard. Where D1 says "turns the guard off", it means this.
- **D2. A module switch `SIGN_IN_OFF_FOR_TESTS` in `da_current_user.py`, default False (strict).**
  The autouse conftest fixture sets it True and resets it after each test. True: `current_user()`
  returns `{"lan_id": settings.developer_id, "name": settings.developer_id, "role":
  "Admin" if is_admin(settings, developer_id) else "Developer"}`, so the old non-Admin tests
  (`tests/test_da_admin_page.py:67-80`, `dev-0002` refused) still refuse. False (the real app): the
  user comes from the Flask session; no session gives `None`; `require_user()` raises `NotSignedIn`.
  Outside a Flask request (build runner, safety net, Admin job threads): `current_user()` returns the
  fixed `system` user (name "system", role "Admin") only when the caller passes `background=True`;
  anywhere else it raises `NotSignedIn` clearly, never a Flask context error. A test covers both.
- **D3. Old single-user tests keep working** because with the test switch the LAN ID is
  `settings.developer_id` and the role comes from the old `is_admin` rule (D2). `developer_id`,
  `senior_ids`, `senior_source` stay as fields of `Settings` (tests and the smoke check use them,
  Z-3); the real server never reads them (one log line at start if set).
- **D3b. Role is not read from the file on every click** (Z-1, W-2). Admin checks in callbacks use
  `require_admin()`, which reads the session role. `da_admin_list.load_admin_list` is read only:
  at sign-in, when the catalog senior dropdown opens, when the Users tab draws, and in
  `route_for` when an escalation is made. **Two more read points the spec needs but Z-1 does not
  list (plan review; asked as a `needs-gian` issue, work continues):** the A-8 "Not an Admin" pill
  when the catalog table draws, and the A-10 senior row when the Overview draws or refreshes. Both
  are page-draw reads, not per click, and are built that way until Gian answers.
  **Refusals (S-2):** an action whose gate today returns quietly (`no_update` at
  `da_admin_page_callbacks.py:1328,1335,1665`) keeps returning quietly when `require_admin()`
  raises `NotAdmin` (the function catches it, audits `access_denied`, returns the same value);
  the others let it raise. Each is named in step 8. `is_admin(settings, user_id)` is kept for the old tests and
  the `DA_ADMIN_IDS` fallback: it reads the file only when it is asked about a user that is not
  the session user (the routing path and the Users tab), never on a page click.
- **D3c. Header and menu are per user.** `app.layout` becomes a function (Dash calls it on each page
  load), so the header user block and the Admin and Inbox menu entries are built from the session
  at page open (W-5, W-6). With the guard off (tests) it builds the old layout.
- **D3d. Idle timer.** Sessions renew on every request, so the polling timers (Admin console
  Interval `da_admin_page.py:215`, build poll) keep a session alive. That is Option A in issue
  #194, used until Gian answers.
- **D6. Audit goes to the admin audit, not the request audit (Gian, issue #196, Option A, 20 Dec).**
  `add_audit_event` (`db_tbl_da_audit.py:49`) needs an existing request and fixed actors
  (developer, system, llm, senior), so it cannot hold a LAN ID. It and `da_audit_events` stay
  untouched (no saved-data change). Every G29 event that has no request, or that names a person
  (`account_requested`, `account_approved`, `account_rejected`, `account_edited`, `password_reset`,
  `account_unlocked`, `account_disabled`, `account_enabled`, `account_locked`, `password_changed`,
  `sign_out`, `access_denied`, `owner_assigned`) is written with `add_admin_event`
  (`da_admin_audit.py:19`, the append-only `da_admin_audit.json`). `add_admin_event` gets one new
  optional argument `lan_id: str = ""` (last, so every old call stays valid); the row holds
  `"lan_id"` only when it is given, so old rows read as today (`read_admin_events` unchanged).
  `who` keeps the display words, `lan_id` holds the acting LAN ID (or `system`, or the LAN ID that
  tried a sign-in), and `text` carries the target (for example the LAN ID approved, the request
  ID, the action name or address for `access_denied`). No password, hash or setup code in any of
  them (D5). Callers of `add_admin_event` (grep, 20 Dec; none changes, the new argument is last
  and optional, and two callers pass `directory` and `now` by position, which stays valid):
  `da_advice_decisions.py:52,94`, `da_find_related.py:283`, `da_index_rollback.py:51`,
  `da_rule_publish_now.py:70`, `da_rule_draft.py:146`, `da_rule_publish.py:75`,
  `da_rule_impact_job.py:266,295`, `da_safety_release.py:101,114`, `da_tag_versions.py:132`,
  `da_admin_page_callbacks.py:1204`; test caller `tests/test_da_g_review_fixes.py:67`. Readers of
  the file (`read_admin_events`, unchanged) are in 27 files, among them `da_advice_suggestions.py`
  and the tests `test_da_g14_*`, `test_da_admin_undo_screen.py`, `test_da_tag_versions.py`,
  `test_da_safety_release.py`, `test_da_rule_publish.py`, `test_da_rule_impact_job.py`,
  `test_da_rule_draft.py`, `test_da_index_rollback.py`, `test_da_advice_decisions.py`,
  `test_da_admin_draft_screen.py`, `test_da_admin_builds_panel.py`, `test_da_g11_find_cards.py`;
  they read old-shape rows and stay green. There is no `tests/test_da_admin_audit*.py`. Limit: the file is
  read-then-rewritten with no lock, the same as today; two events in the same instant could lose
  one. Accepted, written as a risk in the PR body.
  **Effect on the spec, flagged for the code review:** "audit" in L-3, L-4, L-6, L-7, L-8, A-2, R-5,
  R-7, W-7 and G29-3, G29-9, G29-12, G29-18 means this admin audit. Request History and the PDFs
  read the request audit table, which holds no LAN ID, so they keep today's words. W-8 is parked
  (Gian, #198 option A): no screen shows "Full name (LAN ID)" in G29. This is Gian's decision
  (#196, #198), not a plan guess.
- **D4. Plain Flask pages** for sign-in: Python string templates with `html.escape`, in
  `src/web/da_sign_in_pages.py`. No Jinja files, no Dash.
- **D5. Passwords** only through `werkzeug.security`. No password, hash or setup code reaches a log
  line, audit row, message or chat. A test greps the database file bytes and captured logs.

## Steps

Runs build at most 3 steps each. Step 1 is the baseline and the checks.

### Step 1. Baseline (Z1), panel check, touch list, no code
- Full pytest in batches on the untouched branch. Counts:
  - batch 1 `tests/ops`: 727 passed.
  - batch 2 `tests/test_da_a*.py`: 925 passed, 1 skipped (10 min).
  - batch 3 `tests/test_da_[b-f]*.py`: 1036 passed, 2 xpassed, 0 failed (15 min 40 s; the
    foreground limit moved it to the background, it finished on its own, no split needed).
  - batches 4 and 5: see Results below.
- G12 safety-net tests (R2, R3) are inside those batches; they must be green.
- Panel check against the code at df769cf (done now, every panel; result per listed item):
  - **Header and menu** (`web/da_home_web_server.py`): title text `_header` line 176-177 exists
    (stays); `developer_id` text line 180 exists (goes); NavLinks Developer Assistant, Admin,
    Inbox lines 187-208 exist; Inbox count label is set by a callback in
    `da_inbox_page_callbacks.py` (exists, via `MENU_LINK_ID`); fake-AI banner `_demo_banner`
    line 149 exists (stays).
  - **Home panel** (`layouts/da_developer_assistant_page.py`): "My recent requests" line 264
    exists; entry cards exist as the chat start (card 1) and `ENHANCE_CARD_TITLE` "Change an
    existing program" line 134 (card 2). The spec's names "Build new" and "Enhance or fix
    existing" are loose labels for these two; both stay. Status pills and "with <label>" words:
    `da_inbox.py:190` exists (stays). The Mine / Everyone switch, Owner column, search box do not
    exist (new, as listed). No listed item is missing.
  - **Request page, viewer not owner**: tabs (six fixed plus Safety net line 214), PDF routes
    (`da_test_report_page_callbacks.py`), chat box and Send, "Cancel build" (`da_build_flow.py:134`),
    "Cancel test" (`da_check_words.py:14`), the question popup (`da_question_popup_callbacks.py`)
    and the folder picker all exist. `lock_buttons` (`da_lock_buttons.py:18`) keeps only
    "Cancel build" and "Cancel test" enabled; for a viewer both go off (R-4). Nothing listed is
    missing.
  - **Inbox page** (`layouts/da_inbox_page.py`): filter labels "Mine" / "All" lines 111-112 exist
    (value only change); "Show closed" line 116 exists (stays); `NOT_SENIOR_MESSAGE` line 165
    exists; rows and their actions exist (`run_senior_action`, line 223 of the callbacks); `?as=` on
    row links is `keep_query` (goes). No listed item missing.
  - **Admin console**: `NOT_ADMIN_MESSAGE` `da_admin_access.py:9` / `da_admin_page.py:261` exists
    (goes); tabs Overview to History exist; Overview "Needs attention" (`da_admin_overview_tab.py:53`,
    `da_admin_overview.py:145`) exists; catalog "Named senior" / "Backup senior" columns
    (`da_admin_catalog_tab.py:367`) and the editor fields (lines 926-927) exist; "Missing backup"
    chip (line 103) exists. The Create capability dialogs read the same `field("named")` /
    `field("backup")` helper (confirmed again in step 14). Nothing listed is missing.
  - **Saved values**: `da_requests.developer_id` (`db_tbl_da_requests.py:28`), `da_audit_events`
    and rulebook `named_senior` / `backup_senior` exist; `da_accounts`, `da_admins.json`,
    `da_secret.key` are new as listed. Nothing listed is missing, so no stop is needed.
- **Z2 characterisation (pin today's behaviour before changing it).** G29 touches the request
  page actions, the question popup, the build actions, the PDF download and the Inbox actions.
  Existing tests that pin them (confirmed by file): popup `test_da_question_popup.py`,
  `test_da_g13_popup_*.py`; PDF `test_da_test_report_pdf.py`, `test_da_test_report_page.py`;
  Inbox actions `test_da_inbox.py`, `test_da_g16_inbox.py`; build callbacks
  `test_da_build_callbacks.py`; Admin gate `test_da_admin_page.py`, `test_da_admin_access.py`; Home
  list `test_da_understand_flow` family. Gaps found at build time are written as passing tests on
  the untouched code and committed before the step that changes that code (steps 7 to 11). Gap
  candidates now known: none for popup, PDF and Inbox; `handle_where` and `perform_pick_confirm`
  need a direct-call test (added in step 1, passing on today's code, file
  `tests/test_da_g29_characterisation.py`).
- **Old tests that the spec changes on purpose (Z4; each is named again in its step):**
  `tests/test_da_admin_page.py:72,80,197` ("core team" text, W-7); the senior-only Inbox tests in
  `tests/test_da_inbox.py` and `tests/test_da_g12_every_page_opens.py` (A-7); `as_user`/`keep_as`
  tests in `tests/test_da_home_web_server.py` and `tests/test_da_inbox.py` (S-5, Z-4). No other old
  test is edited.
- Touch list, per step: see each step. A file not on the list needs a reason line here first.
- Passes if: counts written here, nothing red, `tests/test_da_g29_characterisation.py` green. If
  anything is red before G29 code exists: stop, open `needs-gian`.

### Step 2. Settings, Admin list file, secret key (Z-1, Z-2, Z-3)
- Touch: `src/configs/da_config.py` (new fields `admin_setup_code`, `admins_file`,
  `session_idle_minutes`, `cookie_secure`, `secret_key`), `.env.example`, new
  `src/agents/da_admin_list.py` (`load_admin_list(settings)` returns people or error text;
  `is_on_admin_list`), new `src/agents/da_secret_key.py` (`get_secret_key(settings)`, file with
  owner-only permissions), `src/agents/da_admin_access.py::is_admin` (reads the Admin list; falls
  back to `admin_ids` while the file is missing).
- Callers of `is_admin` (`da_admin_access.py:12`): `da_escalation_routing.py:40` (routing, keeps
  calling it: fine, it reads the list at escalation time, not per click),
  `da_admin_tag_history_callbacks.py:34,50`, `da_admin_builds_callbacks.py:28`,
  `da_admin_arch_callbacks.py:21,28`, and `da_admin_page_callbacks.py` lines 397, 1039, 1299,
  1328, 1335, 1344, 1352, 1404, 1411, 1433, 1442, 1456, 1466, 1516, 1633, 1650, 1665, 1680,
  1834, 1846, 1968, 2022. In step 2 `is_admin` keeps its signature and its answer for every
  caller; only its source of Admins grows (file first, `admin_ids` fallback). The
  callback callers move to `require_admin()` in step 8 (D3b).
- Tests: `tests/test_da_g29_admin_list.py`, `tests/test_da_g29_settings.py` (valid file, missing
  file uses `DA_ADMIN_IDS`, bad JSON / bad LAN ID / duplicate each give an empty list and one log
  line, secret key made once and reused, retired settings log one line).
- Passes if: those tests green; `tests/test_da_env_example.py` and `tests/test_da_admin_access.py`
  still green.

### Step 3. Accounts table and account rules (L-1, L-3 rules, L-4, L-6, S-4, S-6)
- Touch: new `src/db_table_functions/db_tbl_da_accounts.py` (CREATE TABLE IF NOT EXISTS in its own
  `ensure_accounts_table(conn)`, the same pattern as `ensure_audit_table`
  (`db_tbl_da_audit.py:186`); `da_db.py` has no table list, so no existing function changes and
  the new ensure call is made by `da_accounts.py` before each read or write), new
  `src/agents/da_accounts.py`
  (validate fields, request account, sign-in check with lock and same message, approve, reject,
  unlock, disable, enable, reset password, change password, edit; first-click-wins A-6).
- Audit through `add_admin_event` with the new `lan_id` argument (D6, not `add_audit_event`); no
  password anywhere (D5). `add_admin_event` change is made in this step: new optional `lan_id`,
  test in `tests/test_da_g29_admin_audit_lan_id.py` (row holds `lan_id` when given, an old call
  without it writes the old row shape).
- Tests: `tests/test_da_g29_accounts.py`: G29-2 field messages, G29-3 pending row, G29-4,
  G29-5 first click wins, G29-6 lock after 5 and unknown LAN ID same message and no early exit,
  G29-7 setup code (right, wrong, empty), G29-8 reset shows the password once and bumps
  `session_version`, database bytes and log greps hold no password text.
- Passes if: tests green; schema test shows the table is created on an old database.

### Step 4. Current user and session (W-1 to W-4, S-3)
- Touch: new `src/agents/da_current_user.py` (`current_user`, `require_user`, `require_admin`,
  `NotSignedIn`, `NotAdmin`, the `SIGN_IN_OFF_FOR_TESTS` switch from D2), `tests/conftest.py` (one
  autouse fixture that sets the switch, the only conftest change), new `src/web/da_sign_in.py`
  (`install_sign_in`: secret key, cookie flags, idle renewal, page-open account check W-4, form
  token helpers, safe "next" address check). Callers: none yet (new code); step 7 adds them.
- Tests: `tests/test_da_g29_session.py`: G29-17 with a test clock, cookie flags, session holds no
  password or hash, form token required, `//evil` and `https://x` refused as next; with the switch
  on (the test fixture) old behaviour; `current_user()` outside a request raises `NotSignedIn`
  and returns `system` with `background=True` (D2); a plain `create_app()` with the fixture
  undone is guarded. Page-open account check (W-4, assumption 1, G29-8): a disabled account, and
  an account whose `session_version` no longer matches the session's, each go to `/login` with
  the matching message at the next page open.
- Passes if: green.

### Step 5. Sign-in pages and the before_request guard (L-2, L-3, L-5, L-7, L-8, S-1)
- Touch: new `src/web/da_sign_in_pages.py` (pages and posts), `src/web/da_sign_in.py` (guard: no
  session redirects pages to `/login`, `/_dash-*` gets 401; allowed list `/login`,
  `/request-account`, `/logout`, change-password post).
- Sign out is a POST from the header menu; the header menu form carries the session's form token
  (hidden field), S-3. Messages not fixed by the spec text are written from L-2 and marked draft
  until Gian answers issue #194 (question 2). The file `da_secret.key` is made with mode 0600; on
  Windows `os.chmod` cannot make it owner-only, so the code only sets it where the platform
  honours it and the plan notes the limit (risk, not blocking).
- Callers: none (new files). `da_home_web_server.create_app` is edited in step 6.
- Tests: `tests/test_da_g29_sign_in_pages.py`: G29-1 including the rule-list test over
  `app.server.url_map` (every rule covered or on the allowed list, so a future route fails the
  test), messages exactly as the spec, forced change after reset, audit `password_changed`,
  `sign_out`.
- Passes if: green.

### Step 6. Server wiring, header, menu, no-access page (W-5, W-6, W-7, Z-4)
- Touch: `src/web/da_home_web_server.py` (`create_app(sign_in=True)` per D1, `app.layout` becomes
  a function per D3c, docstring fix, header user block, menu entries Admin and Inbox only for
  Admins, remove `as_user` and `keep_as` and the `identify` / `keep_query` arguments), new
  `src/layouts/da_no_access.py`, `src/layouts/da_admin_page.py` (line 261, `NOT_ADMIN_MESSAGE`
  use) and `src/layouts/da_inbox_page.py` (line 165, `NOT_SENIOR_MESSAGE` use): both draw the
  no-access card and audit `access_denied`.
- Callers: `create_app`: `da_home_web_server.py:231` (`main`, uses the default, now guarded) and
  tests (30 test files, the `*_browser.py` files and `test_da_home_web_server.py`; `tests/conftest.py:49`
  only mentions it in a docstring; they run with the fixture switch). `as_user`,
  `keep_as`: `da_home_web_server.py:135` only in `src/`; tests `tests/test_da_home_web_server.py`
  and `tests/test_da_inbox.py` assert the `?as=` behaviour; Z4 allows editing them only where the
  spec changes that exact behaviour: S-5 "The `?as=` switch is gone" and Z-4. Each edited
  assertion is named here at build time. `register_da_inbox_page_callbacks(app, identify,
  keep_query)` (`da_inbox_page_callbacks.py:289`) keeps both parameters for tests (Z-4);
  `da_admin_page.py:261` and `da_inbox_page.py:165` are called by `admin_content`
  (`da_admin_page_callbacks.py:392`) and the inbox draw; tests asserting "core team" text
  (`test_da_admin_page.py:72,80,197`) change under W-7. `access_denied` is written with
  `add_admin_event(..., lan_id=<user>)` (D6).
- Tests: G29-9 (audit read from `read_admin_events`), G29-18 header text, menu per role, fresh
  `?as=` is ignored.
- Passes if: green plus the old home-server tests that are untouched.

### Step 7. Who acts: replace `settings.developer_id` (W-1, R-1)
- Callers found (grep, 18 files): `agents/da_understand_flow.py:309-323,799-802`,
  `agents/da_enhance_flow.py:200-207`, `agents/da_handoff_flow.py:245`,
  `callbacks/screen_callbacks/da_handoff_callbacks.py:65`,
  `da_inbox_page_callbacks.py:125`, `da_admin_page_callbacks.py` (45 uses),
  `da_admin_tag_history_callbacks.py`, `da_admin_draft_callbacks.py`,
  `da_admin_builds_callbacks.py`, `da_admin_arch_callbacks.py`, `agents/da_inbox.py`,
  `layouts/da_inbox_page.py:217`. Not "who acts" and left alone: `da_inbox.py:151` and
  `da_inbox_page.py:217` show `request.developer_id` (the owner column), `da_handoff_flow.py:313`
  and `da_refine_lanes.py:579` use `request.developer_id` (the owner), `da_models.py:161` is the
  field, `da_smoke_check.py` (5 uses) is step 15. Each acting use calls
  `current_user()["lan_id"]` instead; with the test switch the value is `settings.developer_id`,
  so no old test changes. Callers of `list_my_requests`: `da_developer_assistant_page_callbacks.py:694`
  (changes to the signed-in LAN ID), `da_understand_flow.py:799` (wrapper, signature unchanged),
  `db_tbl_da_requests.py:186` (SQL gets `COLLATE NOCASE`, R-1).
- `list_my_requests` already filters by `developer_id`; compare ignoring case (R-1).
- Background jobs (scheduler, recovery at start): fixed user `system`.
- Tests: `tests/test_da_g29_who_acts.py`: new request saves the signed-in LAN ID, list shows own only.
- Passes if: green plus full batches 2 to 5 for the files touched.

### Step 8. Admin and Inbox actions check `require_admin()` (S-2, A-7)
- Callers of `can_open_inbox` (`da_senior_access.py:45`): `da_inbox.py:107`,
  `da_inbox_page_callbacks.py:154` (both change nothing in code: the answer becomes Admin only);
  `is_senior` (`da_senior_access.py:29`): `da_inbox_page_callbacks.py:231` (row actions, now
  `require_admin()`); `is_inbox_admin`: `da_inbox_page_callbacks.py:231`.
- Every Admin and Inbox action function, by name (the list in the test; each one gets
  `require_admin()` as its first line, replacing `is_admin(settings, settings.developer_id)`):
  - `da_admin_page_callbacks.py`: `run_action` (523), `run_queue_action` (854), `rebuild_action`
    (1037), `run_history_action` (1170), `installed_list_action` (1294), `sonar_refresh_action`
    (1326), `refresh_overview` (1333), `change_window` (1343), `stopped_action` (1349),
    `filtered_catalog` (1409), `catalog_search` (1418), `catalog_for_module` (1431),
    `pick_rule` (1440), `open_coding_edit` (1454), `codes_for_modules` (1463),
    `modules_table_for` (1512), `pattern_hint` (1531), `stop_from_bar` (1832),
    `redraw_after_job` (1840); the two download callbacks `download_impact_report` (1628) and
    `download_version_summary` (1645); `on_history_click` (1675), `refresh_on_open` (1662),
    `on_click` (2014), `on_queue_click` (1963) at the registered-callback level (the
    `is_admin` lines 1633, 1650, 1665, 1680, 1968, 2022).
  - `da_admin_arch_callbacks.run_action` (line 19) and its second function (line 28);
    `da_admin_builds_callbacks` roll back (line 28);
    `da_admin_tag_history_callbacks` (lines 34, 50);
    `da_admin_draft_callbacks`: `check_impact` (53), `draft_action` (78), `_publish_now` (109),
    `impact_download` (136), `open_draft_for` (142).
  - `da_inbox_page_callbacks.run_senior_action` (223), and the inbox draw function at line 154.
  - **Callers that use a senior-only user once the Inbox is Admin-only (plan review item 3).**
    These people (`smoke-senior`, `ann` with `senior_ids`) are not Admins and would be refused:
    - `src/da_smoke_check.py:802` (`inbox_rows(settings, "smoke-senior", mine=False)`), `:809`
      (`senior.overrule_finding(..., "smoke-senior", ...)`) and `:814` (`senior.close_escalation(...
      "smoke-senior" ...)`): the smoke check makes `smoke-senior` an Admin through its own settings
      (`admin_ids`), a change in step 15 where the smoke check is edited. The `senior` functions
      take the user as text and call no guard, so only `inbox_rows` (through `can_open_inbox`)
      needs it.
    - `tests/test_da_rule_exceptions.py:176-185` (`make_settings(senior_ids=("ann",),
      developer_id="ann")`, then `run_senior_action(..., "ann", ...)`): add `admin_ids=("ann",)` to
      that `make_settings` call (one edited line, named here under Z4: the spec makes the Inbox
      Admin-only, A-7). Same for the `settings` fixture at `tests/test_da_rule_exceptions.py:70`.
    - `tests/test_da_g9_inbox_browser.py:70` (the same `make_settings(senior_ids=("ann",),
      developer_id="ann")` fixture): add `admin_ids=("ann",)`.
    - A grep at build time of `senior_ids=` in `tests/` lists any other senior-only Inbox user; each
      found is added here before it is edited.
  - Build at step 8 starts with a grep of `is_admin(settings, settings.developer_id)`: the 27 hits
    at df769cf (plus the routing call `da_escalation_routing.py:40`, a different form, left alone)
    are the list; a name found that is not in this list is added here before it is edited.
  - `agents/da_senior_access.py::can_open_inbox` becomes: Admin only. Inbox filter labels become
    "Assigned to me" / "All Admins" (value only, `da_inbox_page.py:111-112`).
  - R-6: Inbox actions keep working on any request because they call no `may_change`.
- Tests: G29-13: a Developer session calls each function above directly, all refuse, nothing
  changes. The list lives in the test; a second test greps those source files for
  `is_admin(settings, settings.developer_id)` and fails if one is left. An Admin runs
  `run_senior_action` on a Developer's request and it works (R-6). Steps 11 and 12 add `assign_owner`
  and every Users tab action to the same test list.
- Passes if: green plus Admin batches.

### Step 9. Requests: owner check on the server (R-5, S-2)
- Touch: new `src/agents/da_request_owner.py` (`may_change`, `owner_of`, `owner_label`), the request
  page action functions: `perform_action`, `perform_form`, `perform_finding_action`, `perform_mark`,
  `perform_pick_confirm`, `perform_scope_save`, `perform_switch_answer`, `handle_where`
  (line 770, calls `choose_placement`), `_build_action`,
  `_workspace_action`, `_approach_action`, `start_enhance` (a new request, no check), plus
  `run_refine`, `handle_refine_button`, `handle_conflict_pick`, `handle_add_case`,
  `handle_describe`, `handle_handoff_button`, `perform_popup`, `handle_workspace_event`,
  `finish_workspace_write` (`da_workspace_callbacks.py:268`, its own callback at 367-378, saves to
  the request through `save_check`, `save_restore`, `save_write`) and its helpers
  `_finish_restore_write` (:291) and `_finish_build_write` (:308). A grep of
  `callbacks/screen_callbacks` for functions that call a `save_*`, `insert_*` or `update_*`
  request writer runs at the start of step 9; any hit not named here is added here first.
  Refused: nothing changes, audit `access_denied` with the action name.
- Callers: each function is registered as a Dash callback in its own file and called by tests
  (`test_da_build_callbacks.py`, `test_da_enhance_screen_actions.py`, `test_da_g13_popup_*`); none
  changes its signature, the owner check is added inside; with the test switch the user is
  `settings.developer_id`, which owns the requests the old tests create, so they pass unchanged.
- Tests: G29-12 (every function above on someone else's request: refuses, nothing changes,
  audit `access_denied` with the action name); owner path unchanged (old e2e tests still green).
- Passes if: green; owner path unchanged (the old e2e tests still green).

### Step 10. Read-only view (R-4)
- Touch: `src/layouts/da_lock_buttons.py` (new `lock_for_viewer`, `lock_buttons` untouched), the
  page layout where the request is drawn (banner, chat line "Only <name> can chat on this
  request."), `da_question_popup` draw.
- Callers (grep, 20 Dec). `lock_buttons` (`da_lock_buttons.py:22`, recursive at 28 and 32): in
  `src/` it is imported by `da_developer_assistant_page_callbacks.py:167` and called once, at
  `:517` inside `_show_page`; the build panel does not call it (`da_build_panel.py:14` imports only
  `explain_disabled`). Tests: `test_da_ai_lock.py:13,64` and `test_da_refine_describe.py:11,83`
  call it directly. `lock_buttons` stays untouched, so those need no change.
  `_show_page` (`:511`) is called once, at `:473`; it calls `_draw_page` (`:512`). `_draw_page`
  (`:597`) has the two `_with_popup` returns (`:621`, `:677`). The viewer check, `lock_for_viewer`,
  the banner and the chat line go in `_show_page` after `_draw_page` returns (one place), so
  every request page is covered; `_with_popup` (`:530`) gets the viewer flag for the disabled
  popup. Test callers: `_draw_page` in `test_da_g12_old_data.py:40,77` (and monkeypatched at `:52`,
  `test_da_g12_w41_orders_browser.py:101-110`), `test_show_page_draws_home_new_and_one_request` in
  `test_da_developer_assistant_page_callbacks.py:87` (through the registered callback),
  `_with_popup` in `test_da_f1_decision_popup.py:83,152,166`, `test_da_question_popup.py:10,144`,
  `test_da_understand_answers.py:192`. All run as the owner (test switch) and need no change; the
  owner's draw stays byte-equal (checked by the step test).
- Tests: G29-11 walker test: no enabled control except tabs, PDF downloads, view toggles, links.
- Passes if: green; the owner's page draw is byte-equal to today in a test.

### Step 11. Home: search, Mine / Everyone, Owner, Assign owner (R-2, R-3, R-7)
- Touch: Home layout and callbacks, `agents/da_request_search.py` (new, plain code), new action
  `assign_owner` (require_admin, only for Owner unknown, audit `owner_assigned`).
  Callers: `list_my_requests` as in step 7; the Home draw at
  `da_developer_assistant_page_callbacks.py:694`.
- Tests: G29-10, G29-14, partial ID searches only mine, not found line; `assign_owner` joins the
  step 8 refusal list.

### Step 12. Users tab (A-1 to A-4, A-6)
- Touch: new `src/layouts/da_admin_users_tab.py`, new `src/callbacks/screen_callbacks/da_admin_users_callbacks.py`,
  `da_admin_address.py` (tab key `users`), `da_admin_page.py` (tab registered last). Every action
  calls `require_admin()` first; Admin cannot disable themself.
  Callers: the tab list in `da_admin_address.py` (read by `da_admin_page.py` and
  `tests/test_da_admin_address.py`: the test's expected tab list gets the new last tab, spec A-1).
- Tests: G29-5, G29-6 (Unlock), G29-8, G29-19 messages, "shown once" temp password; A-4 Admin
  list card shows Signed up / No account yet; every Users tab action joins the step 8 refusal
  list (G29-13).

### Step 13. Inbox account cards and Overview rows (A-5, A-10)
- Touch: `agents/da_inbox.py`, `layouts/da_inbox_page.py`, `da_inbox_page_callbacks.py`, Overview
  rows in `agents/da_admin_overview*.py` and its layout.
  Callers (grep, 20 Dec): `da_inbox.py::inbox_rows` (line 112): `da_inbox_page_callbacks.py:25`
  (import), `:164`; `da_smoke_check.py:35,802` (step 8 and 15: `smoke-senior` becomes an Admin);
  tests `test_da_inbox.py:17,202-232`, `test_da_g13_package.py:10,74-75` (user `boss-01`: that
  test already passes `admin_ids=("boss-01",)` at lines 65, 92, 105, 129, so it needs no edit). `get_inbox_row` (line 135): `da_inbox_page_callbacks.py:24`
  (import), `:167`; `da_senior_reopen.py:7,39` (unchanged); test `test_da_rule_exceptions.py:172,180`
  (unchanged: the function takes no user). `banner_text` (line 87):
  `da_inbox_page_callbacks.py:23` (import), `:283`; `tests/test_da_inbox.py:16,140-142`
  (unchanged). The new account-card fields are added to `InboxRow` with defaults, so every caller
  above keeps working. Other `banner_text` hits (`da_build_*`, `da_smoke_check.py:649` and the
  others) are an unrelated field of the build view and are left alone. Also
  `da_admin_overview.py:84` (`build_overview(settings, now=None)`, the builder of the Overview).
  **Where the two rows are built (plan review Must fix):** only inside `build_overview`, appended
  to its `attention` list. `attention_items` (`da_admin_overview.py:142`) is NOT touched, so its
  13 test call lines (`test_da_admin_overview.py:94,113,123,167,175,179,270-272`,
  `test_da_admin_overview_rows.py:61-63`) keep their exact-list asserts. The row "N account
  requests to approve" is at info level and appears only above 0. The row "N capabilities need an
  Admin senior" is also info level (never red, so `test_da_admin_overview.py:272` holds). It is NOT
  true that it stays hidden in old tests: the seed catalog (`da_rulebook_seed.json:154-156`) names
  seniors as plain text, so every test that builds a real overview from the seed gets this row.
  So the 5 tests (and the two `test_da_admin_overview*` files that call `build_overview`) are each
  run in step 13. Plan review round 2 checked them: each already filters the rows it wants, so they
  pass and none is edited (an edit needs a failing test first and a line named here, Z4).
  `overview_from` stays unchanged. The new rows use `is_on_admin_list` (D3b read point). Issue #199
  holds the open question on those two reads.
  **Pending filter button (A-10):** the jump goes through `_tab_of_area`
  (`da_admin_overview_tab.py:37`); its goto callback reads only the tab (`:148`). Step 13 makes
  the button open Users with the Pending chip by adding a `status` key to the Users tab address
  (`da_admin_address.py`, step 12 owns the key `users`; the filter input is the chip value).
  If that cannot be done without changing the goto callback's shape, the button opens Users
  unfiltered and the PR body says so.
  **Callers of `build_overview` (grep, 21 Dec; Gian #198 option A: the builder fixes these in this
  step, nothing waits):**
  - `src` (4): `da_admin_page_callbacks.py:411` (`admin_content`), `:425` (second draw of the
    Overview with `health_report`), `:1362` (`refresh_overview`, `_attention_list(...attention)`),
    and `da_smoke_check.py:291`. The first three were missing from the earlier plan. The new rows
    are two more `attention` items, so each of the three reads them with no code change; at build
    time each is opened and checked, and `:1362` gets a test that the two new rows draw as
    buttons (`_attention_list`). The smoke check at :291 stays valid (step 15).
  - Tests (7): `test_da_admin_overview.py:242,254` and `test_da_admin_overview_rows.py:12` (read
    the real overview, unchanged); and the 5 others: `test_da_admin_catalog_search.py:75`,
    `test_da_admin_starter.py:140` (compares `attention` text lines),
    `test_da_admin_label_scan.py:84`, `test_da_g4_review_queue.py:68`,
    `test_da_safety_release.py:103`. The two new rows appear only when their count is above 0, so
    these 5 stay green; the builder runs each of the 5 in this step, and if one reads the full
    `attention` list and breaks, fixes that test (name the line here) in the same step.
    The new function arguments (if any) are optional with defaults, so no call changes.
- Tests: G29-3 card for every Admin, G29-5 "Approved by A"; A-10 two new rows appear above 0 and
  not at 0 (`tests/test_da_g29_overview_rows.py`).

### Step 14. Catalog seniors are Admins (A-8, A-9)
- Touch: `agents/da_admin_forms.py` (lines near 633, 670), `layouts/da_admin_catalog_tab.py`,
  `agents/da_escalation_routing.py` (`route_for`), `agents/da_senior_access.py`.
  Callers: `route_for` (`da_escalation_routing.py:57`): `da_escalation_flow.py:176` (unchanged
  call); `with_admin_fallback`: same file; `field("named")`/`field("backup")` in
  `da_admin_catalog_tab.py:926-927` and the Create capability dialogs (same helper, checked again
  here); `named_senior`/`backup_senior` saves in `da_admin_forms.py` lines 633, 670.
- Tests: G29-16, G29-15; `tests/test_da_escalation_*` stay green.

### Step 15. Old-data pack, smoke check, docs (G29-20). W-8 is PARKED (Gian, #198 option A)
- **W-8 parked** in `specs/parked-items.md` (row W-8). G29 writes `lan_id` into the admin audit
  file (D6, step 3) but adds **no new screen and no name display**: the Audit tab, request
  History, the Inbox rows and the PDFs show audit text as saved. The test
  `tests/test_da_g29_audit_names.py` is not written. Spec items W-8 and G29's "audit shows
  Full name (LAN ID)" are a known gap, listed in the PR body.
- Touch: old-data pack (G12 R1) rows; `src/da_smoke_check.py` (signs a test account in; `ops/`
  untouched); `.env.example`; docs line in `README` only if it names `DA_DEVELOPER_ID`.
- Callers: no audit reader changes (`audit_blocks`, `list_audit_events` and `read_admin_events`
  readers are untouched).
- Smoke check (`src/da_smoke_check.py:802-814`): `smoke-senior` becomes an Admin of the smoke
  settings (`admin_ids`) so `inbox_rows` is allowed; see step 8 callers.
- Tests: G29-20 only (old-data pack rows, smoke check with a test account signed in).

### Step 16. Full batches, ruff, smoke check, code review (max 3 rounds), PR.

## Open points
- Issue #199 ANSWERED (Claude chat for Gian, 21 Dec 01:52): option A. Read the Admin list file at
  page draw only (catalog table and Overview), never per click. Gian may change it in the morning.
- Plan review: round 1 one Must fix (fixed), round 2 approved, 0 Must fix.
- Issue #198 answered (Gian, option A, 21 Dec): W-8 is parked (`specs/parked-items.md`, row W-8);
  G29 writes `lan_id` into the admin audit but adds no new screen; the builder fixes the 3 missing
  `src` callers of `build_overview` and the 5 tests in step 13.
- Issue #194 (needs-gian): Q1 idle timer and polls (Option A used meanwhile), Q2 exact sign-in
  message texts (draft wording from L-2 meanwhile). No step waits on either.
- If the smoke check runner in `ops/` needs a sign-in: stop and ask.

## Results
- Step 2 (21 Dec): built. 70 tests pass in `tests/test_da_g29_admin_list.py`,
  `test_da_g29_settings.py`, `test_da_admin_access.py`, `test_da_env_example.py` and
  `test_da_config.py`; ruff clean. `is_admin` now lets the file decide when it exists (even a bad
  one, so nobody is Admin by the file); with no file it keeps the exact `DA_ADMIN_IDS` match.
  **`.env.example` NOT edited:** the safety hook blocks every read and edit of `.env*` files for
  the builder. Z-2 asks for plain labels there; Gian must add the 5 lines (issue opened), and the
  same change must add them to `EXPECTED_SETTINGS` in `tests/test_da_env_example.py`. Until then
  that test is untouched and green.
- Step 3 (21 Dec): built. `tests/test_da_g29_accounts.py` and `test_da_g29_admin_audit_lan_id.py`:
  14 pass; old audit callers (`test_da_admin_undo_screen.py`, `test_da_index_rollback.py`) 11 pass;
  ruff clean. Sign-in with an unknown LAN ID shows "4 tries left", a known one counts down, so the
  count itself can hint that a LAN ID exists (spec L-2 asks for the count; risk noted for the PR).
- Step 4 (21 Dec): built. `tests/test_da_g29_session.py` 10 pass; old
  `test_da_admin_page.py`, `test_da_inbox.py`, `test_da_g13_package.py` 56 pass with the conftest
  fixture; ruff clean. Differences from the plan: `install_sign_in` takes the Flask server (not the
  Dash app); `/change-password` needs a session on GET and POST (stricter than S-1); the test
  "a plain `create_app()` with the fixture undone is guarded" moves to step 6, where `create_app`
  is wired.
- Step 5 (21 Dec): built. `tests/test_da_g29_sign_in_pages.py` 8 pass (with the 10 session tests: 18);
  ruff clean. Pages are registered by `register_sign_in_pages(server, settings)` (called next to
  `install_sign_in` in step 6, not from inside it). The rule-list test mounts a real Dash app on
  the server and checks every rule. Request-sent and forced-change messages are draft wording
  (issue #194 Q2). Sign out refuses a forged token quietly (no sign-out, back to `/`).
- Step 6 (21 Dec): built. `tests/test_da_g29_server_wiring.py` 7 pass; every old test file that
  builds the app (27 files incl. 20 browser files) green: 73 passed + 2 xpassed; ruff clean.
  Differences from the plan: (1) `app.layout` is a function only when the test switch is off; with
  the switch on it is the old plain component, so the 3 old `app.layout` tests need no edit.
  (2) A Developer's Admin and Inbox menu links stay in the page with `display:none` (the callbacks
  that light them and set the Inbox count need their ids; removing them could break the browser
  side); they are hidden, not absent. (3) The `access_denied` audit line is written by the Dash
  wrappers (`show_page`, `show_inbox`) through an `on_denied` argument, not by `admin_content` or
  `inbox_view` themselves, so the old direct calls in tests do not write into the real index folder.
  (4) New files `src/agents/da_access_denied.py` (the audit helper, also for step 9) and
  `src/layouts/da_no_access.py`. Z4 edits, named: `tests/test_da_admin_page.py:72,80,197` and
  `tests/test_da_inbox.py:168,185` (text of the refusal, W-7), `tests/test_da_inbox.py` the
  `?as=` shell test now asserts `as_user` and `keep_as` are gone (S-5). The Inbox gate itself
  (`can_open_inbox`) is unchanged until step 8. `NOT_ADMIN_MESSAGE` / `NOT_SENIOR_MESSAGE` stay in
  `agents/` (the Inbox action error still uses the second) but no screen draws them.
- Step 7 (21 Dec): built. New `acting_id(settings)` in `da_current_user.py` replaces every acting
  use of `settings.developer_id` in the 6 Admin and handoff callback files and the 3 flows
  (`create_understand_request`, `list_my_requests`, `start_enhance_request`); with the test switch
  it answers `settings.developer_id` straight (no role lookup, because old tests pass bare settings
  objects: found by `test_da_admin_rebuild.py`, fixed in the code, not the test). The owner uses
  (`request.developer_id`) are untouched. `list_my_requests` SQL now `COLLATE NOCASE` (R-1).
  The `is_admin(settings, ...)` gates in those files now ask about the session LAN ID; step 8
  turns them into `require_admin()`. `tests/test_da_g29_who_acts.py` 4 pass. Batch 2: 924 passed,
  1 skipped (after the fix one failing test passes: 25 in the three nearby files). Batches 3 to 5:
  see the next line.
  Batches after step 7 (21 Dec): batch 2 `test_da_a*` 924 passed, 1 skipped (then the one failure
  fixed, re-run green); batch 3 `[b-f]` 1036 passed, 2 xpassed; batch 4 `[g-q]` 1281 passed;
  batch 5 `[r-z]` 1703 passed, plus `tests/test_db_*.py` 120 passed (the shell would not expand
  `test_[!d]*`, so the non-`test_da_` files were run by name). Batch 1 `tests/ops` untouched by G29
  code in steps 5 to 7 (last run: step 1). No red.
- Step 8 (21 Dec): built. New `admin_or_refuse(settings, action)` in `da_access_denied.py` replaces
  every `is_admin(settings, acting_id(settings))` gate (27 places in the 4 admin callback files):
  an Admin passes, else the refusal is audited (`access_denied`, LAN ID and function name) and the
  caller returns quietly (`PreventUpdate`) as before. Functions that had no gate (`run_action`,
  `run_queue_action`, `run_history_action`, `pattern_hint`, the 5 in `da_admin_draft_callbacks.py`)
  now start with `require_admin(settings)` and raise `NotAdmin`. `can_open_inbox` is `is_admin`
  (Admin only); `run_senior_action` uses `admin_or_refuse` (any Inbox action by a non-Admin is
  refused with `NOT_SENIOR_MESSAGE`). Inbox filter labels "Assigned to me" / "All Admins". The
  audit line is skipped while the test switch is on (the old single-user tests refuse on purpose
  and must not write into the real index folder). `tests/test_da_g29_admin_gates.py` 35 pass.
  Z4 test edits, named: `test_da_inbox.py` (fixture `admin_ids`; the `codevision` source test now
  checks the no-access card only, the log line it pinned is gone with `is_senior`; `test_a_non_senior_cannot_act`
  uses `dataclasses.replace(settings, developer_id="dev-0099")`), `test_da_rule_exceptions.py:176`,
  `test_da_g9_inbox_browser.py:70`, `test_da_g12_every_page_opens.py:46,69` (`admin_ids` added),
  `test_da_advice_decisions.py` fixture and `test_da_g14_find_answers.py` (3 calls: the session
  user must be the Admin, as `run_queue_action` now checks), `test_da_admin_rebuild.py:150` and
  `test_da_safety_release.py:107,116` (they patched `is_admin` on the module: now `admin_or_refuse`).
  Smoke check: `inbox_rows` called with the smoke settings plus `smoke-senior` as Admin; the run
  gets past 28a and 28b and then stops in `_run_enhance_steps` with `NotSignedIn`
  (`start_enhance_request` outside a session): that is the step 7 change and is fixed in step 15
  (smoke check signs a test account in); not touched now.
  Batches after step 8: 2 `test_da_a*` 923 passed + 2 fixed (green re-run), 3 `[b-f]` 1036 passed
  2 xpassed, 4 `[g-q]` 1332 passed + 3 fixed (green re-run). Admin audit by non-test run: 0 files.
- Step 9 (21 Dec): built. New `src/agents/da_request_owner.py` (`owner_of`, `may_change`,
  `owner_or_refuse`): the owner (case ignored) may change; a request with no owner is nobody's;
  a request that does not exist passes (the engine answers "no such request"); a new request (no
  ID) passes. The owner is read with plain SQL (a blank owner cannot be built by `get_request`'s
  model). The gate is the first check of: `perform_action` (covers `_build_action`,
  `_workspace_action`, `_approach_action`, `_enhance_action`: grep shows they are called only from
  `_perform_action`), `perform_form`, `perform_finding_action`, `perform_mark`,
  `perform_pick_confirm`, `perform_scope_save`, `perform_switch_answer`, `handle_where`,
  `run_refine` (covers `handle_refine_button` and `handle_add_case`), `handle_conflict_pick`,
  `handle_describe`, `handle_handoff_button`, `perform_popup`, `handle_workspace_event`,
  `finish_workspace_write` (covers the two `_finish_*_write`). Refusal: `PreventUpdate`, nothing
  changes, audit `access_denied` text "<function> on <request id>". `start_enhance` is a new
  request: no check. `tests/test_da_g29_request_owner.py` 21 pass. Z4 edit: none besides
  `test_da_g14_find_answers.py` (step 8 gate). Batches after step 9: 3 `[b-f]` 1036 passed 2
  xpassed; 4 `[g-q]` 1332 passed (+3 fixed, green); 5 `[r-z]` and `test_db_*` 1821 passed + 2
  fixed (`test_da_safety_release.py`, green re-run 7 passed). Batch 2 and `tests/ops` not re-run
  after step 9 (the step touched no admin or ops file).
  Note for step 10: a refused click does not redraw; the read-only page draw is step 10.
- Step 10 (21 Dec): built. `lock_for_viewer` in `layouts/da_lock_buttons.py` (`lock_buttons`
  untouched) disables every control type in `VIEWER_CONTROL_TYPES` (Button, ActionIcon, Textarea,
  TextInput, Select, Checkbox, Radio, Switch, SegmentedControl, Chip, Upload, and so on) except the
  PDF download buttons (id type `da-tests-report-download`, or a button text starting "Download")
  and the "See findings" jump (`da-tester-see-findings`). Tabs, links and accordions are not
  controls and stay as they are. "Copy summary" on a handed-off request is switched OFF for a
  viewer (the spec lists no exception for it): a decision Gian can reverse. `_show_page` now calls
  `_owner_page` (the old draw, renamed) and, when `may_change` is false, `_read_only_page`: banner
  "Viewing <name>'s request. Read only." (or "Viewing a request with no known owner. Read only.")
  plus the spec's second line, chat line "Only <name> can chat on this request." through
  `replace_composer`, and the question popup is disabled with the rest. `owner_label` gives the
  account's full name, else the LAN ID. `tests/test_da_g29_read_only.py` 5 pass: every request of
  the old-data pack, drawn as a viewer, has no enabled control (G29-11); the owner draw equals
  the old draw (`repr` equal) for every pack request. Batches after step 10: 3 `[b-f]` 1036 passed
  2 xpassed; 4 `[g-q]` 1340 passed; 5 `[r-z]` + `test_db_*` 1823 passed. Batch 1 and batch 2 not
  re-run since step 8 (no `ops/` or admin file touched in steps 9 and 10).
  Limit: a viewer who is an Admin sees the same read-only page (R-6); the Home list and the
  "Open read only" search card come in step 11.
- Step 11 (21 Dec): built. New `agents/da_request_search.py` (`search_requests`, `everyone_rows`,
  `assignable_accounts`, `assign_owner`) and `layouts/da_home_search.py`. Search is a plain GET
  form (`?q=`, Enter reloads Home) and Mine / Everyone are links (`?view=everyone`), so they need
  no callback; the only new callback is Assign owner (`assign_owner_click`, registered after the
  Enter script so the old callback-order test holds). `_draw_home` builds the page; a Developer who
  types `?view=everyone` gets Mine. Everyone reads all rows with plain SQL (the `Request` model
  refuses a blank owner). Words search reads the request title plus the latest confirmed record's
  title, objective and criteria text; a draft with no record matches on its title only (spec
  words). Assign owner saves only while the owner is blank (first click wins), audit
  `owner_assigned` through `add_admin_event` with the LAN ID. `home.assign_owner_by` and
  `home.everyone_rows` joined the step 8 refusal list. `tests/test_da_g29_home_search.py` 9 pass,
  `test_da_g29_admin_gates.py` joined; old Home test files 134 pass with them; ruff clean. Full
  batches are not re-run in this run (steps 12 to 16 follow).
  Banner: `_assign_in_banner` puts Assign owner in the read-only banner for an Admin when the
  owner is blank. **WAITING #201:** a request with a blank owner cannot be opened at all today
  (the `Request` model needs `developer_id` of 1 or more characters, so `read_request` fails and
  the page says it could not be drawn). Option A (allow a blank owner on read) needs Gian's yes;
  nothing in the model changed. The Everyone list works (plain SQL); the banner piece is tested
  on its own. `tests/test_da_g29_home_search.py` is 10 pass.
- Step 12 (21 Dec): built. Users tab is the ninth and last `ADMIN_TABS` entry (`TAB_USERS`, address
  key `users`, no change needed in `da_admin_address.py`: the key is the tab id). New files:
  `agents/da_users_list.py` (rows, counts, filter, Admin list card data; role read from the Admin
  list file once per draw), `agents/da_users_actions.py` (`run_user_action`: `require_admin()`
  first, then the status the action needs; approve and reject keep the first-click-wins message of
  A-6), `layouts/da_admin_users_tab.py` (house cards: `card_grid` with an Accounts card and an
  Admin list card), `callbacks/screen_callbacks/da_admin_users_callbacks.py` (3 callbacks: draw,
  open the confirm box, confirm or cancel), registered in `create_app` after the Admin callbacks.
  The tab body is static; the table is filled by a callback, so no shared Admin callback changed.
  Each action opens one confirm box (reject adds a reason box, edit adds name and email, edit
  still asks Confirm: spec says Edit "saves", so the box is its save step). Reset password shows
  the temporary password once in a side card with Copy (`dcc.Clipboard`); the next confirm clears
  it. Z4 edits, named: `test_da_admin_page.py` (8 to 9 tabs, last is Users, A-1),
  `test_da_admin_edit.py:42` (`[False] * 9`), `test_da_admin_header.py:32` (9 panels),
  `test_da_admin_screens_browser.py:108` (18 pictures). `tests/test_da_g29_users_tab.py` 14 pass;
  `test_da_g29_admin_gates.py` now also lists 4 Users functions and `home.*`; all `test_da_admin*`
  files and `test_da_g12_every_page_opens.py` pass (the one browser file re-run green after the
  edit); ruff clean. Skipped on purpose: the "New" pill sits on the Accounts card, not on the tab
  label (a label change would break the label tests); the Pending filter address key is step 13.
- Step 13 (21 Dec): built. Inbox: new `agents/da_account_cards.py` (`account_cards`: every pending
  account, then approved or rejected ones decided in the last 7 days, newest first; first Admins
  approved by the setup code get no card; `pending_count`), `layouts/da_inbox_accounts.py` (the
  "Account requests" block: name, LAN ID, email, Role if approved, three system checks, the
  "can't tell" line, reason box, Approve, Reject, "Any one Admin can decide..."). `_senior_view`
  puts the block above the escalation list, so it shows in both filters. One new callback
  (`_register_account_actions`, registered last) calls `run_user_action` (the Users tab code), so
  first click wins in both places; a Developer who forges a click is refused and audited.
  `senior_open_count` adds `pending_count` (menu count, A-5/W-6); the home banner still says
  "escalations waiting" for that count (known wording gap, not changed). Overview: `build_overview`
  appends the two info rows after `overview_from` (`attention_items` untouched); a third place that
  reads the Admin list at draw time is the Inbox card "Role if approved" (same rule as #199, page
  draw only). Pending jump button: the row has filter `pending` and the button reads "Open Users"
  and opens the Users tab; it does NOT preselect the Pending chip (the goto callback reads only the
  tab): known gap for the PR body. A decided card also shows for an account that an Admin later
  re-enabled (the card reads "Approved by <last decider>"): known small gap. The 5 listed old
  Overview tests and the 3 `build_overview` readers (`admin_content`, second draw,
  `refresh_overview`) run green with no edit: `test_da_admin_overview*.py`,
  `test_da_admin_catalog_search.py`, `test_da_admin_starter.py`, `test_da_admin_label_scan.py`,
  `test_da_g4_review_queue.py`, `test_da_safety_release.py`, `test_da_inbox.py`,
  `test_da_g13_package.py`, `test_da_g16_inbox.py` (106 pass). `tests/test_da_g29_inbox_accounts.py`
  11 pass; home server, wiring, G9 inbox browser and G12 every-page tests 37 pass; ruff clean. The
  `_attention_list` draw of the two new rows is tested (the `refresh_overview` path uses the same
  function). Full batches not re-run in this run.
- Issue #201 (Gian, option A, 21 Dec): REPLACES the step 11 stopgap. `Request.developer_id` no
  longer has `min_length=1` (blank = Owner unknown, so `read_request` can read it);
  `insert_request` raises `ValueError` on a blank owner, so creating a request still needs one.
  A blank-owner request now opens read only with the R-4 banner ("Viewing a request with no known
  owner. Read only."); Assign owner shows in that banner for an Admin and in the Everyone row; both
  use the same pattern-matching ids and `assign_owner_click`. The "WAITING #201" test is replaced by
  `test_r7_assign_owner_is_in_the_banner_for_an_admin_only` (draws the page as Admin and as
  Developer, saves from the banner click, redraws) and `test_creating_a_request_still_needs_an_owner`
  (red first: the draw test failed with the pydantic `string_too_short` error; green after).
  `tests/test_da_g29_home_search.py` 11 pass; `test_da_models.py` pass. Other readers of
  `Request(**row)` now accept a blank owner; each writes through `insert_request` (guarded).
- Step 14 (21 Dec): built. A-8: the editor's Named / Backup senior cells (`list_table` `kinds`) are
  `dmc.Select` of the Admin list ("Full name (LAN ID)"), clearable (`CLEARABLE_COLUMNS` in
  `da_admin_common.py`, only for the two senior columns); a saved person not on the list stays an
  option marked "(Not an Admin)" so Save does not drop them (`senior_options`). The read table shows
  a "Not an Admin" pill (`_senior_cell`). The Create capability dialog (`_suggestion_dialog`, the
  only dialog with these fields: "Create and assign" opens it) uses the same Select. `catalog_view`,
  `catalog_list` and `_suggestion_dialog` take an optional `admins` (None reads the file at draw, so
  every old caller is unchanged). Catalog search callbacks (`da_admin_page_callbacks.py:1430,1452`)
  also redraw the table, so they read the file on each search Enter: a page-draw read, not a click
  action (issue #199 line, to confirm). A-9: `route_for` treats a named or backup senior not on the
  Admin list as missing (`_admin_or_blank`, only when routing is configured), then All Admins
  through `with_admin_fallback`. `tests/test_da_g29_catalog_seniors.py` 6 pass (red first: 5 failed
  before the code). Old files run green: 82 (catalog, routing, modules, label scan, edit) and 76
  (review queue, G13 package, find, tag cards, admin page, admin screens browser). Ruff clean.
  Full batches not re-run in this run.
- Step 15 (21 Dec): built. `.env.example` was done by Gian's commit 880389a (not touched here).
  Smoke check: `run_smoke_check` runs inside `_signed_in_test_account()` (a fake Flask request whose
  session holds `dev-0001` as Admin; the test switch stays off), so `start_enhance_request` finds a
  user; the bare `admin_settings` object gets `admins_file=None, admin_ids=()` because the Overview
  now reads the Admin list (step 13 had broken it). Smoke check passes (items 1 to 42, "Smoke check
  passed."). `tests/test_da_g29_old_data.py` 2 pass (request owned by `dev-home-01`: owner case
  ignored, others refused; open escalation shows under All Admins); `test_da_smoke_check.py` passes
  (18 passed with the new file); ruff clean. README Home check line updated (no `?as=`, no
  `DA_SENIOR_IDS`). W-8 stays parked. Not done: a "catalog with a non-Admin senior" pack row beyond
  the seed catalog (its seniors are plain text, so it already is one).
- Step 16 full batches (21 Dec, after step 15): batch 1 `tests/ops` 727 passed; batch 2 `test_da_a*`
  927 passed, 1 skipped, 1 failed (`test_da_ai_lock.py`: calls `perform_action` with `settings=None`,
  so the step 9 owner gate hit the missing database; Z4 edit: that one test lets `owner_or_refuse`
  through, re-run 5 passed); batch 3 `[b-f]` 1036 passed, 2 xpassed; batch 4 `[g-q]` 1390 passed;
  batch 5 `[r-z]` 1702 passed, 1 failed (`test_da_workspace_screen.py::
  test_register_attaches_the_workspace_hops`: the step 11 Assign owner callback was registered in
  the middle, which moved the hops; moved to the end of `register_da_developer_assistant_page_callbacks`
  and the count edited from 29 to 30 with a comment, Z4; re-run with Home tests 111 passed). Ruff
  clean. The non-`test_da_` files (`tests/test_db_*.py` etc.) not re-run after step 10 (no db code
  changed except the step 11 blank-owner model change, covered by `test_da_models.py` in batch 4).
- Code review round 1 (21 Dec): 6 Must fix, all fixed (code first, then tests; the new test file
  `tests/test_da_g29_review_fixes.py` 4 pass, so no red run was seen for them):
  (1) Owner unknown now also means "saved ID that no account has" (`_label`, `owner_label`,
  `assign_owner`, `_owner_cell`); (2) `admins_available` reads the Admin list loader (file first);
  (3) `can_open_inbox` uses the session role inside a signed-in request (the list file answers only
  with no request); (4) G29-15 test added; (5) `da_home_web_server.py` docstring corrected (Z-4);
  (6) Users tab: "The Admin list file could not be read: ..." prefix and a line while the file is
  missing. Also fixed Should fix: `DA_ADMIN_IDS` fallback ignores case. Z4 test edits:
  `test_da_g29_read_only.py` (banner text) and `test_da_g29_home_search.py:82` (label), both my own
  G29 tests that pinned the old "raw ID" label. 265 tests pass over the G29 files and the Admin,
  Inbox, routing and every-page files. NOT yet done: round 2 of the review; the full batches after
  these edits (batches 2 to 5 must be re-run); Should fix left for Gian or round 2: idle timer and
  polls (#194), tries-left hint, rule-list test on `create_app().server`, PDF-for-viewer test,
  Pending filter. FYI left: sign-out `session_version`, change-password on a disabled account,
  retired-setting line logged twice.
- Step 16 full batches at HEAD a482ad2 (21 Dec, after code review round 1 fixes): batch 1
  `tests/ops` 727 passed (no `ops/` file touched since the step 16 first run); batch 2 `test_da_a*`
  928 passed, 1 skipped, 0 failed; batch 3 `[b-f]` 1036 passed, 2 xpassed, 0 failed; batch 4
  `[g-q]` 1394 passed, 0 failed; batch 5 `[r-z]` 1703 passed, 0 failed (pytest refuses the glob
  `test_[!d]*`, so the non-`test_da_` files were run by name: `tests/test_db_tbl_*` 55 passed).
  Ruff clean. Smoke check: items 1 to 42, "Smoke check passed."
- Code review round 2 (21 Dec): 1 Must fix (the counts above were missing from the plan: fixed).
  Should fix done: `NOT_SENIOR_MESSAGE` is now "The Inbox is for Admins." (W-7; Z4 edit of
  `test_da_inbox.py:331` to match); the `register_da_inbox_page_callbacks` docstring says `?as=` is
  gone; `assign_owner` on an unknown request ID says "No request with that ID.". Should fix parked
  as G29-a in `specs/parked-items.md`: remove the dead `is_senior`, `is_inbox_admin` and
  `catalog_senior_labels`. FYI left: one shared constant for the text "Owner unknown"; the
  untracked `specs/parked-items.md.add` is not mine and not committed. After these edits 98 tests
  pass (inbox, home search, review fixes, admin gates, inbox accounts); ruff clean.
