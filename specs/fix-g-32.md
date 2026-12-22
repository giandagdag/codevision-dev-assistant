# Fix G32: sign-in follow-ups from the 21 Dec work test

Version 1.0 APPROVED, 21 Dec 2026 SGT. From Gian's test on 21 Dec (findings 1, 2, 3 and 5,
written up as a detailed findings list, so no Assumptions questions). Issues #204 and #205.

**Lane: full.** Gian asked for a quick fix on #204 and item 3, but `CLAUDE.md` limits the quick fix
lane to screen-only work (no callbacks or logic). #204 changes the sign-in guard, and item 3 needs
the Home callback to pass the escalation names, so both are in this full fix, kept small.

**Queued after Fix G33** (Gian chose G33 first, 21 Dec). Branch `phase-g-fix-32`, cut from the newest
`origin/auto/phases-7-10` after G33. Builder: commit this spec as `specs/fix-g-32.md` first. Normal
build: plan with `## Steps`, plan review, small steps with tests, code review (max 3 rounds, results
in the plan), full pytest, ruff, smoke check, screenshots. Commit subjects "G32 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.**

## 1. Code facts (read 21 Dec at a16d955)

- `src/web/da_sign_in.py`: `OPEN_PATHS = ("/login", "/request-account", "/logout")`. `guard()` runs
  `session.clear()` when there is **no `lan_id`** or the session is idle, then redirects (or 401 on
  `/_dash`). `form_token()` keeps the form token in `session["token"]`, and `token_is_good()` checks
  it on POST.
- The home server `src/web/da_home_web_server.py` imports the page modules at start (including
  `layouts.da_capability_map_view`, the only `dash_cytoscape` user). The page router is
  `callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py::show_page` (line 480). Late
  imports exist in `da_admin_page_callbacks.py` (lines 1281 to 1334, run when callbacks are
  registered) and in `layouts/da_capability_map_view.py` line 201 (an agent module).
- `layouts/da_home_search.py`: `everyone_table` and `_table` (search results) put `r.status` in the
  Status cell as plain text. `result_card` shows "Step: {status}". The Mine list
  (`layouts/da_developer_assistant_page.py::_requests_table`) uses
  `parts.status_pill(status, note)`, with notes from `agents.da_inbox.pill_notes` (callback line 779).
  The Everyone table is drawn at callback line 776 without notes.
- `agents/da_accounts.py::request_account`: Admin at once only with the right setup code AND a LAN
  ID on the Admin list (L-4). A LAN ID that already has a pending account gets "This LAN ID already
  has an account."

## Part 1. Forms never time out because of the tab icon (#204)

| # | Piece |
|---|---|
| S1 | `guard()` clears the session **only** when a signed-in session went idle or the account check fails (today's `_account_problem` path). With no `lan_id` it redirects (or returns 401 on `/_dash`) **without** `session.clear()`, so the form token survives |
| S2 | Add `"/favicon.ico"` to `OPEN_PATHS` |
| S3 | Test: load `/request-account` (and `/login`) with a test client, GET `/favicon.ico` with the same client, POST the form: no "This page timed out" message. Also: GET any other unknown path while signed out, then POST: same result (S1 covers paths beyond the favicon) |
| S4 | Kept: an idle signed-in session is still cleared and sent to `/login`. Test G29-17 still passes |

## Part 2. The first page after sign-in loads (#205)

| # | Piece |
|---|---|
| P1 | **Reproduce first.** A test that starts the app in a **fresh Python process** (subprocess, as the real start), signs in with a test account and posts the page-routing callback once: it must fail before the fix with `ImportedInsideCallbackError` (or a 500). If it does not fail, stop and write in the plan what was tried |
| P2 | **Find the import.** Compare Dash's component registry before and after that first callback (or log the modules imported during it) to name the library and the module that pulls it in. Write the finding in the plan |
| P3 | **Fix.** Import that module or library at app start (in both start files: `src/web/da_home_web_server.py` and the work entry the plan finds), not inside a callback. Never use `_allow_dynamic_callbacks` |
| P4 | Guard test: after the app is built, the first call of every page route (`/`, `/admin`, `/inbox`, the test report page and the capability map) returns 200 in a fresh process |

## Part 3. Status pills in the Everyone view and in search (item 3)

| # | Piece |
|---|---|
| V1 | `everyone_table` and the search results `_table` show `parts.status_pill(status, note)`, the same pill as the Mine list, so "Escalation required, with <name>" shows again |
| V2 | The callback (line 776 and the search call at 774) passes `pill_notes(settings, ids)` for the rows it draws. One read per page draw, never per row |
| V3 | `result_card` shows "Step:" followed by the same pill, then "Updated: <time>" |
| V4 | Screen check (Gian's note: regression tests check behaviour, not looks): a test walks the drawn Everyone table and search table and finds a Badge in every Status cell, never a raw code like `ESCALATION_REQUIRED`. The PR has screenshots of Mine, Everyone and a search result at 1366 px |

## Part 4. A pending account on the Admin list turns active (item 5)

**Gian's choice (21 Dec): auto-activate.** He was told this skips the setup-code check (someone who
requested with an Admin's LAN ID before `da_admins.json` existed would become Admin) and accepted it.

**Gian's choice (22 Dec, #214, option A):** auto-activate only for requests made while the LAN ID was
not on the Admin list yet. A request without the right setup code from a LAN ID that is already
listed stays pending until an Admin approves it. Requests saved before G32 count as made before the
list. This narrows F1 and G32-5 below.

| # | Piece |
|---|---|
| F1 | At sign-in, an account with status **pending** whose LAN ID is on the Admin list (`is_on_admin_list`) and whose password is right turns **active** and signs in as Admin. The password check comes first: a wrong password changes nothing and shows today's message |
| F2 | Audit `account_auto_activated` (LAN ID, "on the Admin list"). The Inbox account card closes like an approved card, with the line "Turned active at sign-in: on the Admin list." Users tab row: status shows active (value only) |
| F3 | Rejected and disabled accounts never auto-activate. An account not on the list stays pending (today) |
| F4 | Also add one line to the README sign-in setup: "Create `da_admins.json` before the first account request." |

## Screens and flows this touches

**Sign-in pages (Sign in, Request an account)**

| Item | Mark |
|---|---|
| Every field, button and message | stays |
| "This page timed out" after a favicon request | goes (behaviour, S1 and S2) |
| Pending account on the Admin list signing in | changes: signs in as Admin instead of the pending message (F1) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Developer Assistant Home: Everyone view, search results, result card**

| Item | Mark |
|---|---|
| Mine / Everyone switch, search box, count line | stays |
| Everyone table Status cell | changes (value only): pill with the "with <name>" note (V1) |
| Search results table Status cell | changes (value only): pill (V1) |
| Result card "Step: <status>" | changes (value only): pill (V3) |
| Owner column, Owner unknown, Assign owner | stays |
| Mine list | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Admin: Users tab and Inbox account cards**

| Item | Mark |
|---|---|
| Users tab row of an auto-activated account | changes (value only): active (F2) |
| Inbox account card of an auto-activated account | changes: closes, with the F2 line |
| Every other Users tab and Inbox item | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

- Pending accounts saved before G32 whose LAN ID is on the Admin list turn active at their next
  correct sign-in (F1). Gian's hand-made SQLite fix stays as it is.
- Sessions saved before G32 read as today. No database change, no new table or column.
- Requests and escalation notes are only read (V2).

## Protected folders

No step changes `ops/` or `.claude/`. The smoke check runner in `ops/` already signs in (G29). If it
needs a change, stop: Gian or Claude chat makes it.

## Acceptance criteria (Given / When / Then)

- G32-1 Given the request-account form loaded, when the browser fetches `/favicon.ico` and the form
  is sent, then the account request is saved (no time-out message). The same for Sign in.
- G32-2 Given a signed-in session idle past the limit, then the next page goes to `/login` (today).
- G32-3 Given a fresh app process, when a person signs in, then the first page loads with 200 and the
  real page (no "Still opening").
- G32-4 Given an escalated request, when an Admin opens Everyone, then its Status shows "Escalation
  required, with <name>" as a pill, the same as Mine.
- G32-5 Given a pending account on the Admin list, when it signs in with the right password, then it
  is active and Admin, audit `account_auto_activated`, and its Inbox card is closed.
- G32-6 Given a pending account not on the list, or a wrong password, then nothing changes.
- G32-7 Full pytest green, G12 safety net green, smoke check passes with a signed-in test account.

## Work-test lines for Gian (after merge)

1. Remove your local `OPEN_PATHS` edit (the new code has it).
2. Start the app fresh, request an account, then sign in: no time-out, and the first page opens
   without F5.
3. As Admin, open Everyone: statuses are pills with the senior's name.
