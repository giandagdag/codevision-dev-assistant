# Fix G29: Interim sign-in, accounts and who-sees-what

Version 1.0 APPROVED in chat, 18 Dec 2026 11:12 SGT; assumptions confirmed 11:18 ("Lets do B": queued after G28). Source:
Gian's director's decision (18 Dec) for an interim login while bank SSO is parked; the
grill-me rounds in chat on 18 Dec (27 questions, all answered); the approved mockups on the
Design canvas "Developer Assistant login screens"
(https://claude.ai/artifact/A12mWmfDZvgNr1z1EppK9j). Large fix.

Branch `phase-g-fix-29`, cut from the newest `origin/auto/phases-7-10` **after G28 is merged**.
Builder: commit this spec as `specs/fix-g-29.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G29 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net
must stay green). Gian's rule for this fix: **do not break anything. When unsure, stop and ask.**
No new library: passwords use `werkzeug.security` (comes with Flask, already installed).

This is security code (the 25 Oct rule "no AI in security/login code" is about code the Developer
Assistant generates; this fix is the app itself). The code reviewer reads every line of the
sign-in, session and permission code, not a sample.

## Assumptions for Gian

1. A **disabled** account, or one whose password an Admin **reset**, is signed out at its next
   page open (one quick database read when a page opens, not on every click). The role itself is
   still read only at sign-in (Q5). **Recommended: yes.**
2. The Inbox filter labels change from "Mine / All" to **"Assigned to me / All Admins"**, as in
   the approved mockup. **Recommended: yes.**
3. `src/web/da_home_web_server.py` stays the app you start, at home **and at work** (it is what
   the work tests start today). Its docstring line "Home only, never copied to work" is out of
   date and is corrected. **Recommended: yes.**

Confirmed by Gian, 18 Dec 2026 (11:18 SGT): yes to all three.

## Decisions from the chat (18 Dec, Gian)

| # | Decision |
|---|---|
| Q-scope | Sign-in guards the Developer Assistant app only (all its pages, Admin console, Inbox) |
| Q-admins | Admins are listed by LAN ID and full name in a JSON file next to the database. `DA_ADMIN_IDS` stays as a fallback while the file does not exist |
| Q-setup | Admins sign up like everyone, plus a one-time **Admin setup code** from `.env`. LAN ID on the Admin list **and** the right code: active at once. Empty code in `.env`: Admin self-sign-up is off |
| Q-approve | Every other sign-up waits for an Admin: one Inbox card for all Admins, plus a new Admin tab **Users**. One Admin decides; first click wins |
| Q-seniors | **Admins are the seniors.** The catalog's senior and backup become a dropdown of Admins. Developers never see the Inbox |
| Q-lan | LAN ID: exactly 6 letters or digits, saved in capitals, sign-in ignores case |
| Q-email | Work email must end with `@uobgroup.com`. One account per LAN ID and per email |
| Q-password | 12 characters or more, stored as a one-way hash, 5 wrong tries lock for 15 minutes, no email reset: an Admin sets a temporary password that must be changed at next sign-in |
| Q-session | Signed out after 30 minutes idle. Header shows name, LAN ID, role, Change password, Sign out |
| Q-role | Role (Admin or Developer) read **once at sign-in** from the Admin list and kept in the session. Every Admin action still checks the session's role on the server |
| Q-home | Developers see their own requests only. Admins: a Mine / Everyone switch |
| Q-search | One search box: a **full** request ID opens anyone's request read only; any other text searches only my own requests |
| Q-readonly | Someone else's request: every tab and PDF download works; everything that changes it is off, and the server refuses it too |
| Q-old | Old requests: matched to a LAN ID where possible; the rest show "Owner unknown" to Admins with **Assign owner**. Nothing is deleted |
| Q-states | Pending, rejected (with reason, may apply again), disabled (never deleted, Enable again), locked |
| Q-interns | Interns are Developers. No separate role |
| Q-denied | A Developer opening an Admin or Inbox address sees "You don't have access to this page" and the try is audited |
| Q-audit | Every audit line shows "Full name (LAN ID)". Passwords never appear anywhere, logs included |
| Q-home-laptop | Same real sign-in at home. No pretend-user switch; fake accounts only inside tests |

## Code facts (read 18 Dec on `origin/auto/phases-7-10` at 74e99bb)

- **Who is the user today:** `settings.developer_id` from `.env` `DA_DEVELOPER_ID` (default
  `dev-home-01`, `configs/da_config.py` lines 17, 55, 142), used in about 72 places (Admin draft,
  arch, page callbacks, the inbox, the header). Every request is saved with it:
  `da_requests.developer_id` (`db_tbl_da_requests.py` line 28), listed by `list_my_requests`.
- **Admin today:** `agents/da_admin_access.py::is_admin(settings, user_id)` reads
  `settings.admin_ids` (`DA_ADMIN_IDS`). Not Admin: `layouts/da_admin_page.py` line 261 shows
  `NOT_ADMIN_MESSAGE` "This page is for the CodeVision core team."
- **Seniors today:** `agents/da_senior_access.py`: `DA_SENIOR_SOURCE` (env or codevision),
  `DA_SENIOR_IDS`, plus every named and backup senior in the active catalog. `can_open_inbox` =
  senior or Admin. Escalation routing: `agents/da_escalation_routing.py` (`route_for`,
  `with_admin_fallback`, `configure_admins`).
- **Pretend user:** the home shell's `?as=<id>` (`web/da_home_web_server.py::as_user`,
  `keep_as`), passed to `register_da_inbox_page_callbacks(app, identify=..., keep_query=...)`.
- **Shell:** `web/da_home_web_server.py` builds the Dash app, a `dmc` header that shows
  `developer_id`, a left menu with Developer Assistant, Admin and Inbox `NavLink`s (Inbox label
  gets a count). No Flask secret key and no session today.
- **Request page actions:** `callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py`
  (`perform_action`, `perform_form`, `perform_finding_action`, `perform_mark`,
  `perform_pick_confirm`, `perform_scope_save`, `perform_switch_answer`, `_build_action`,
  `_workspace_action`, `_approach_action`, `start_enhance`), plus `da_refine_callbacks.py`,
  `da_workspace_callbacks.py`, `da_handoff_callbacks.py`, `da_question_popup_callbacks.py`.
- **Button lock walker:** `layouts/da_lock_buttons.py::lock_buttons` disables every `dmc.Button`
  under a component except "Cancel build" and "Cancel test" (B2 S5).
- **Inbox:** `layouts/da_inbox_page.py` (SegmentedControl "Mine" / "All", "Show closed"),
  rows from `da_escalations` via `agents/da_inbox.py`.
- **Catalog seniors:** `named_senior`, `backup_senior` text fields
  (`agents/da_admin_forms.py` lines 633, 670; `layouts/da_admin_catalog_tab.py`).
- **Audit:** `db_tbl_da_audit.py::add_audit_event`, `agents/da_admin_audit.py::add_admin_event`.
- **Database:** SQLite at `settings.db_path` (`db_table_functions/da_db.py`).

## Part 0. Setup

| # | Piece |
|---|---|
| Z-1 | **Admin list file** `da_admins.json` in the database's folder (path override `DA_ADMINS_FILE`). Shape: `[{"lan_id": "GDAG01", "name": "Gian Dagdag"}]`. Read when someone signs in, when the catalog editor opens its senior dropdown, and when the Users tab draws (never on every click). Bad file (not JSON, bad LAN ID, duplicate): the app logs one plain line and treats the list as empty, and the Users tab shows "The Admin list file could not be read: <reason>". File missing: `DA_ADMIN_IDS` is used, names = LAN IDs, and the Users tab says so |
| Z-2 | **Settings** (`.env`, with plain labels in `.env.example`): `DA_ADMIN_SETUP_CODE` (empty = Admin self-sign-up off; never shown, never logged), `DA_ADMINS_FILE` (optional), `DA_SESSION_IDLE_MINUTES` (default 30), `DA_COOKIE_SECURE` (default `false`; `true` on the https server). `DA_SECRET_KEY` optional: when empty, a random key is made once and saved as `da_secret.key` in the database's folder (owner read and write only), so nobody has to invent one |
| Z-3 | **Retired settings:** `DA_DEVELOPER_ID`, `DA_SENIOR_IDS`, `DA_SENIOR_SOURCE` are no longer used by the app. At start, if any is set, one log line: "<name> is no longer used: people sign in now." Tests and the smoke check may keep their own sample IDs |
| Z-4 | **Home shell docstring** corrected (assumption 3). The pretend-user `?as=` and `keep_as` go; the inbox's `identify` parameter stays for tests only |

## Part 1. Accounts and the sign-in pages

The sign-in pages are **plain Flask pages** (HTML form, inline CSS, no Dash), so that every Dash
address stays behind the sign-in check (S-1). Look: the approved mockups (Sign in, Request an
account, Set a new password): navy panel, white card, Segoe UI stack, colours from
`styles/da_admin_styles.py` values.

| # | Piece |
|---|---|
| L-1 | **Accounts table** `da_accounts` (new): `lan_id` (key, capitals), `email` (unique, lower case), `full_name`, `password_hash`, `status` (`pending`, `active`, `rejected`, `disabled`), `reject_reason`, `must_change_password`, `failed_count`, `locked_until`, `created_at`, `decided_by`, `decided_at`, `last_sign_in`, `session_version` (integer, starts 1). Times UTC, shown in Singapore time |
| L-2 | **Sign in** `/login`: LAN ID, Password (show/hide button with `aria-label`), Sign in, "New to the Developer Assistant?" with a **Request an account** link, "Forgot your password? Ask an Admin to reset it.", and the line "Interim sign-in. Bank single sign-on (SSO) will replace it." Messages, exactly as in the mockup: wrong LAN ID or password (with tries left before the lock, never saying which one was wrong), locked (with the time it opens), waiting for approval, rejected (with the Admin's reason and "You can send a new request"), disabled. After sign-in: the address the person first asked for (only an address inside this app), else Home |
| L-3 | **Request an account** `/request-account`: LAN ID, Full name, Work email, Password, Confirm password, a link **"I'm on the Admin list"** that shows the **Admin setup code** field, **Send for approval**. Checks with plain messages under each field: LAN ID exactly 6 letters or digits; email ends with `@uobgroup.com`; password 12+ characters; both match; LAN ID or email already used ("This LAN ID already has an account." / "This email already has an account."). A **rejected** LAN ID may send again: its row goes back to `pending` with the new details. A **disabled** LAN ID may not ("This LAN ID already has an account. Ask an Admin.") |
| L-4 | **Admin sign-up:** LAN ID on the Admin list **and** setup code equal to `DA_ADMIN_SETUP_CODE` (constant-time compare, empty never matches): status `active` at once, audit `account_approved` with `decided_by` = "setup code". Wrong or empty code: a normal `pending` request; the page never says whether the code was wrong (same "Request sent" page) |
| L-5 | **Request sent** page: "Request sent. An Admin will check it. You can sign in with LAN ID <ID> once it's approved." and **Back to sign in** |
| L-6 | **Wrong tries:** each wrong password adds 1 to `failed_count`; at 5, `locked_until` = now + 15 minutes, audit `account_locked`. A right password while locked is refused. A good sign-in sets `failed_count` to 0. An unknown LAN ID gets the same message and timing as a wrong password |
| L-7 | **Set a new password** `/change-password`: forced after an Admin reset (fields: temporary password, new, confirm; only **Save and continue** and **Sign out** usable until done), and open any time from the header menu (fields: current, new, confirm). Live check list: 12+ characters, different from the old one, both match. Saving adds 1 to `session_version` and keeps this session signed in. Audit `password_changed` |
| L-8 | **Sign out** `/logout` (POST, from the header menu): ends the session, back to `/login`. Audit `sign_out` |

## Part 2. Who you are, everywhere

| # | Piece |
|---|---|
| W-1 | **One helper** `agents/da_current_user.py`: `current_user()` returns `{lan_id, name, role}` from the Flask session; `require_user()` and `require_admin()` raise when there is no session or the role is wrong. Background jobs (nightly refresh, recovery at start) use the fixed user `system`. Every place that reads `settings.developer_id` for "who is acting" uses `current_user()` instead (the plan lists each file). New requests save `developer_id` = the signed-in LAN ID |
| W-2 | **Role at sign-in only (Q5):** the role is worked out at sign-in (LAN ID on the Admin list: Admin, else Developer) and kept in the session. A change to the Admin list applies at that person's next sign-in |
| W-3 | **Session:** signed Flask cookie, HttpOnly, SameSite=Lax, Secure when `DA_COOKIE_SECURE=true`, lasts `DA_SESSION_IDLE_MINUTES` and is renewed on each request (idle sign-out). It holds LAN ID, name, role, `session_version` and a random form token. Never the password or its hash |
| W-4 | **Page-open account check (assumption 1):** when a page opens (not on every callback), one read of the account row: not `active`, or `session_version` different from the session's, means sign out and go to `/login` with the matching message |
| W-5 | **Header (all pages):** name, "LAN ID · Admin" or "LAN ID · Developer", initials circle, and a menu with **Change password** and **Sign out** |
| W-6 | **Left menu:** Developer Assistant for everyone. **Admin** and **Inbox** (with its count) only for Admins |
| W-7 | **No access page:** a Developer opening `/admin` (any tab) or `/inbox` sees a card "You don't have access to this page", "The Admin console and the Inbox are for Admins. If you need access, ask an Admin.", the address asked for, and **Go to Home**. Audit `access_denied` (who, address). Replaces `NOT_ADMIN_MESSAGE` and `NOT_SENIOR_MESSAGE` on screen |
| W-8 | **Audit names:** wherever audit lines are shown (Audit tab, History, Inbox, PDFs that list them), a LAN ID with an account shows as "Full name (LAN ID)". Values with no account (old data, `system`) show as saved |

## Part 3. Requests: list, search, read only

| # | Piece |
|---|---|
| R-1 | **My requests (Home):** lists only requests whose `developer_id` is my LAN ID (case ignored). The panel title stays as today for Developers |
| R-2 | **Mine / Everyone (Admins only):** a switch above the list. Everyone lists all requests with an **Owner** column ("Full name (LAN ID)", or **Owner unknown**) |
| R-3 | **Search box** (label "Search", hint "Words search only your own requests. A full request ID opens anyone's request, read only."). Plain code, no AI, on Enter. A full ID (`CVDA-YYYY-NNNN`, case ignored) that exists: a result card with ID, title, owner, step, updated, and **Open** (mine) or **Open read only** (someone else's). Not found: "No request with that ID." Any other text: my own requests whose title, objective or criteria (latest record version) contain the words, with the count line "N of your requests match '<text>'". Partial IDs search only my own |
| R-4 | **Read-only view:** opening a request whose `developer_id` is not mine draws the page with a banner "Viewing <name>'s request. Read only." and "You can open every tab and download the PDFs. Chat and every button that changes this request are off." (Owner unknown: "Viewing a request with no known owner. Read only."). A new walker `lock_for_viewer` (next to `lock_buttons`) disables **every** button, input, radio, checkbox, textarea and the question popup, with **no** exceptions except: tabs, PDF downloads, "Show details" style view toggles, and links. The chat box shows "Only <name> can chat on this request." The step bar and all tab contents show as for the owner |
| R-5 | **Server refuses too (S-2):** every function that changes a request checks `may_change(request_id, user)` first: true only for the owner. Refused: nothing changes, audit `access_denied` with the action name, the page redraws read only |
| R-6 | **Admins acting from the Inbox** (Accept dispute, Keep finding, Release, Installed, and the rest that exist) stay allowed on any request: those actions live on the Inbox page and check `require_admin()`. An Admin who opens someone else's request page sees it read only like anyone else |
| R-7 | **Assign owner (Admins):** on an "Owner unknown" request (Everyone list row and the read-only banner), **Assign owner** opens a dropdown of active accounts. Saving sets `developer_id`, audit `owner_assigned` (request, old value, new LAN ID). Only for Owner unknown requests |

## Part 4. Admin: Users tab, Inbox, seniors

| # | Piece |
|---|---|
| A-1 | **Users tab** (new, last Admin tab, address key `users`, a "New" pill for the first release): page title "Users", line "Approve new accounts and manage who can sign in." Left card: search (name, LAN ID, email), status chips with counts (All, Pending, Active, Locked, Disabled, Rejected), table: Person (name, email), LAN ID, Role (Admin or Developer, read only, from the Admin list), Status (with a short note: asked time, lock end, reject reason, "You"), Last sign-in, Actions |
| A-2 | **Actions per status:** Pending: **Approve**, **Reject** (reason required, max 200 characters). Active: **Edit** (name, email; LAN ID never changes), **Reset password**, **Disable**. Locked: **Unlock**, **Reset password**. Disabled: **Enable**. Rejected: none. An Admin cannot disable themself. Each action asks once to confirm (except Edit, which saves) and is audited (`account_approved`, `account_rejected`, `account_edited`, `password_reset`, `account_unlocked`, `account_disabled`, `account_enabled`) |
| A-3 | **Reset password:** makes a random temporary password (16 characters, `secrets`), sets `must_change_password`, adds 1 to `session_version`, and shows it **once** in a side card "Password reset for <name>": "Give it to them in person or by Teams. It's shown once. They must change it when they sign in." with **Copy**. It is never saved in plain text, never logged |
| A-4 | **Admin list card** (right column): "Admins come from the Admin list", the line about editing the file on the server and next sign-in, and each listed Admin with **Signed up** or **No account yet** |
| A-5 | **Inbox, account requests:** every `pending` account shows as a card for **all Admins** (heading "Account requests"), in both filters. Detail: name, LAN ID, email, "Role if approved", the three system checks (format, email domain, no duplicate) with the line "The system can't tell if this LAN ID really belongs to <name>. Check the bank directory if you're unsure.", the reason box (needed only to reject), **Approve**, **Reject**, and "Any one Admin can decide. The others see who did." Decided cards stay visible for 7 days with "Approved by <name>" or "Rejected by <name>" |
| A-6 | **First click wins:** approving or rejecting an account that is no longer `pending` changes nothing and says "Already approved by <name>." (or rejected). Same rule on the Users tab |
| A-7 | **Inbox filters (assumption 2):** labels "Assigned to me" and "All Admins". The Inbox opens for Admins only (`require_admin()`); `DA_SENIOR_*` no longer decides |
| A-8 | **Catalog seniors = Admins:** in the Capability catalog editor (and the Create capability dialogs), Named senior and Backup senior become a dropdown of the Admin list ("Full name (LAN ID)"), empty allowed. Saved values are LAN IDs. A saved value that is not on the Admin list shows a **"Not an Admin"** pill in the table |
| A-9 | **Routing:** `route_for` treats a named or backup senior who is not on the Admin list as missing: named senior, else backup, else all Admins (G13 Q5 unchanged after that). The chat line names who gets it as today |
| A-10 | **Overview, Needs attention:** new rows "N account requests to approve" (button to Users, filter Pending) and "N capabilities need an Admin senior" (button to the catalog) when above 0 |

## Part 5. Security rules (the code reviewer checks each)

| # | Rule |
|---|---|
| S-1 | **Everything needs a session** except `/login`, `/request-account`, `/logout` and the change-password page's own form post. A Flask `before_request` check covers all Dash addresses (`/`, `/admin`, `/inbox`, `/_dash-*`, assets, the charter map route, the test report route, the capability map): no session means a redirect to `/login` for pages and status 401 for `/_dash-*`. A test lists every Flask rule and checks each one is covered or on the allowed list |
| S-2 | **Every change checks the server side:** `may_change` (R-5) for request actions, `require_admin()` for every Admin and Inbox action (including the Users tab and Assign owner). A test signs in as a Developer and calls each Admin and Inbox action function directly: all refuse and change nothing. Another signs in as a different Developer and calls each request action function on someone else's request: all refuse. The plan lists every action function by name |
| S-3 | **Forms:** each sign-in page form carries the session's form token; a post without it is refused. The "after sign-in" address must start with `/` and not `//` |
| S-4 | **Passwords:** `werkzeug.security.generate_password_hash` and `check_password_hash` only. Never in logs, audit, chat, PDFs, error messages or the database in plain text. The setup code likewise |
| S-5 | **No user details in addresses** (no LAN ID or email in a query string). The `?as=` switch is gone |
| S-6 | **Same message** for unknown LAN ID and wrong password (L-6) |

## Screens and flows this touches

**Sign-in pages (all new):** Sign in, Request an account, Request sent, Set a new password,
messages for wrong, locked, pending, rejected, disabled. All items new.

**Header and left menu (every page)**

| Item | Mark |
|---|---|
| "CODEVISION Developer Assistant" title | stays |
| Text showing `developer_id` | goes (replaced by the user block) |
| User block: initials, name, "LAN ID · role", menu (Change password, Sign out) | new (W-5) |
| Menu: Developer Assistant | stays |
| Menu: Admin | changes: Admins only (W-6) |
| Menu: Inbox and its count | changes: Admins only; the count counts Admin items (W-6, A-5) |
| Fake-AI banner | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Developer Assistant Home, My recent requests panel**

| Item | Mark |
|---|---|
| Entry cards (Build new, Enhance or fix existing) | stays |
| Request list | changes: only my requests (R-1) |
| Status pills and "with <label>" words | stays |
| Mine / Everyone switch | new, Admins only (R-2) |
| Owner column and Owner unknown, Assign owner | new, Everyone view only (R-2, R-7) |
| Search box, result card, count line | new (R-3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Request page, when the viewer is not the owner**

| Item | Mark |
|---|---|
| Read-only banner | new (R-4) |
| Tabs and their contents | stays (viewable) |
| PDF downloads (test report and others) | stays (usable) |
| Chat box and Send | changes: disabled, with the owner line (R-4) |
| Every action button, popup question, input, choice button, folder picker, Cancel build, Cancel test | changes: disabled for a viewer (R-4) |
| The same page for the owner | stays (no change at all) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Inbox page**

| Item | Mark |
|---|---|
| Who may open it | changes: Admins only (A-7) |
| Filter "Mine" / "All" | changes (value only): "Assigned to me" / "All Admins" |
| Show closed | stays |
| Escalation rows and their actions | stays |
| Account request cards and detail (Approve, Reject, reason) | new (A-5, A-6) |
| `?as=` on row links | goes (S-5) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Admin console**

| Item | Mark |
|---|---|
| Not-Admin text "This page is for the CodeVision core team." | goes (W-7 page) |
| Tabs Overview to History | stays |
| Users tab | new (A-1 to A-4) |
| Overview, Needs attention rows | changes: two new rows (A-10) |
| Capability catalog table, Named senior and Backup senior cells | changes: "Not an Admin" pill when needed (A-8) |
| Catalog editor and Create capability dialogs, senior fields | changes: dropdown of Admins (A-8) |
| Missing backup chip and count | stays |
| Every other Admin action | stays (now also checks `require_admin()` on the server) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Saved values and settings**

| Item | Mark |
|---|---|
| `da_accounts` | new (L-1) |
| `da_admins.json`, `da_secret.key` | new files next to the database (Z-1, Z-2) |
| `da_requests.developer_id` | changes: new requests save the LAN ID; Assign owner may change old ones (R-7) |
| Rulebook capability `named_senior`, `backup_senior` | changes (value only): new saves hold LAN IDs |
| `da_audit_events` | changes: new event names (Part 1 to 4); old rows read as today |
| `.env` `DA_ADMIN_SETUP_CODE`, `DA_ADMINS_FILE`, `DA_SESSION_IDLE_MINUTES`, `DA_COOKIE_SECURE`, `DA_SECRET_KEY` | new |
| `.env` `DA_ADMIN_IDS` | changes: fallback only while the Admin file is missing |
| `.env` `DA_DEVELOPER_ID`, `DA_SENIOR_IDS`, `DA_SENIOR_SOURCE` | goes (Z-3, one log line if set) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Protected folders:** no step changes `ops/` or `.claude/`. If the smoke check runner in `ops/`
needs a sign-in, stop and ask: Gian or Claude chat changes it.

## Saved data from older versions: what still reads it

- **Requests** saved before G29 keep their `developer_id` (for example `dev-home-01` or whatever
  `DA_DEVELOPER_ID` held). One whose value equals an account's LAN ID (case ignored) belongs to
  that person. The rest are **Owner unknown**: Admins see them in Everyone and can Assign owner;
  Developers can still open them by full ID, read only. Nothing is deleted or rewritten at start.
- **Audit rows** keep the user text they were saved with (W-8 shows a name only when it matches an
  account).
- **Catalog seniors** saved as names or IDs that are not on the Admin list show "Not an Admin" and
  are skipped by routing (A-9) until an Admin picks one from the dropdown.
- **Open escalations** routed to a senior who is not an Admin show under All Admins.
- **Rulebook drafts** (`da_rulebook_draft.json`) keep their `created_by` text.
- A database with no `da_accounts` table gets it on first start (CREATE TABLE IF NOT EXISTS).
- Old-data pack (G12 R1) gains rows: a request owned by `dev-home-01`, a catalog with a non-Admin
  senior, an open escalation to that senior.

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G29-1 | No session: `/`, `/admin`, `/inbox` redirect to `/login`; a `/_dash-update-component` post returns 401; the rule-list test passes (S-1) |
| G29-2 | Request an account with `GDAG1`, `x@gmail.com`, an 11-character password: each field shows its message; nothing is saved |
| G29-3 | A valid request: Request sent page; `da_accounts` row `pending`; an account card in the Inbox for every Admin; audit `account_requested`; no password text anywhere in the database, logs or audit |
| G29-4 | Signing in while pending, rejected (shows the reason) or disabled shows the matching message and no session |
| G29-5 | Admin A approves; Admin B's card shows "Approved by A"; B's Approve says "Already approved by A." |
| G29-6 | 5 wrong passwords lock for 15 minutes; the right password is refused until then; Unlock on the Users tab opens it; an unknown LAN ID gets the same message |
| G29-7 | LAN ID on the Admin list + right setup code: active at once, role Admin. Wrong code: pending, same "Request sent" page. Empty `DA_ADMIN_SETUP_CODE`: always pending |
| G29-8 | Reset password shows the temporary password once; the user must set a new one before any other page; the old session is signed out at its next page open (assumption 1) |
| G29-9 | A Developer sees no Admin or Inbox menu; opening `/admin?tab=users` and `/inbox` shows the no-access card; audit `access_denied` |
| G29-10 | Developer D1's Home lists only D1's requests; searching "email" lists only D1's matches with the count line |
| G29-11 | D1 searches D2's full ID: result card with **Open read only**; the page shows the banner; every action control is disabled (a test walks the drawn page and finds no enabled control except tabs, downloads, view toggles and links); the PDF download works |
| G29-12 | D1 calls every request action function on D2's request directly: each refuses, nothing changes, audit `access_denied` (S-2) |
| G29-13 | A Developer session calls every Admin and Inbox action directly (including Users tab actions and Assign owner): all refuse (S-2) |
| G29-14 | Admin Mine / Everyone works; Everyone shows Owner and Owner unknown; Assign owner on an old request saves and audits `owner_assigned` |
| G29-15 | Removing an Admin from the file keeps their role until they sign in again; after that they are a Developer (W-2) |
| G29-16 | Catalog editor senior dropdown lists the Admin file's people; a saved non-Admin senior shows "Not an Admin"; an escalation for that capability goes to the backup, else All Admins |
| G29-17 | Idle 30 minutes (test clock): the next page open goes to `/login` |
| G29-18 | Header shows name, "LAN ID · role"; Change password and Sign out work; audit `password_changed`, `sign_out` |
| G29-19 | Bad `da_admins.json`: log line, Users tab message, nobody is Admin by the file; missing file: `DA_ADMIN_IDS` used |
| G29-20 | Old-data pack rows pass; full pytest green; G12 safety net green; smoke check passes with a test account signed in |

## Work-test lines for Gian (after merge)

1. Before starting the new code: create `da_admins.json` next to the database with your LAN ID and
   name (and the other Admins), and set `DA_ADMIN_SETUP_CODE` in `.env`.
2. Start the app. Open it: the Sign in page shows. Request an account with your LAN ID and the
   setup code: you are in as Admin.
3. In a second browser (Edge if you used Chrome), request an account as a test Developer. Approve it
   from the Inbox. Sign in as that Developer: no Admin, no Inbox, only own requests.
4. As the Developer, search one of your Admin requests by full ID: it opens read only, the PDF
   downloads, nothing else can be pressed.
5. As Admin, switch to Everyone and assign an owner to an old request.

## Out of scope

- Bank SSO (parked; this fix is the interim).
- Email sending of any kind (resets go through an Admin by hand).
- A separate intern role, or seniors who are not Admins.
- Changing CodeVision's own (non Developer Assistant) pages.
- Two-step sign-in, password expiry, password history.
