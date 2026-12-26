# Fix G40 plan: four safety gaps

Spec: `specs/fix-g-40.md` (v1.0, approved 25 Dec). Branch `phase-g-fix-40`, cut from `origin/main` after G39 (PR #227). PR goes into `main`.
Twelve steps, commit subjects "G40 step N". A builder run does at most three steps. Z1 to Z5 of G13 Part 0 apply. No new library, no table change. No step changes `ops/`, `.claude/` or `.env.example`. Made-up numbers only.

## Checks at branch start

**Z1, green before the start.** The last full batches ran on f229a7f: 6938 passed, 72 skipped, 2 xpassed, 0 failed, ruff clean, smoke check passed, CI on Linux green. `git diff --stat f229a7f HEAD` shows three files in `specs/` only, so the source and the tests of this branch are the same.

**Z4, after every step.** The tests of the step, the test files of every caller it touches, ruff, and the CI run of the push (the whole suite on Linux). The full batches on the laptop run after the last step of each builder run, before code review and before the PR; the counts go into Results.

**Panel check against the code.** Every listed item exists, with one difference:
- Sign-in page messages: `da_sign_in_pages.py:23-26`. Users tab buttons: `da_admin_users_tab.py:34-41`. Refusal under a form box, in the chat line and in the popup: `da_developer_assistant_page_callbacks.py:1076, 976`, `da_question_popup_callbacks.py:291`. Senior question, stop and Release: `da_understand_flow.py:437-495`, `da_safety_release.py`. Pause message and Resume: `da_build_loop.py:601-606`.
- The Users tab has **no** text "at the next page open" to change. Its only text of this kind is in the Admin list card (`da_admin_users_tab.py:159`): "A change applies at the person's next sign-in." After A3 this is wrong for a removal, so it changes (choice 6).

**Old tests that change, and the spec line for each.** Nothing else in an old test is edited.
| Test | Why |
|---|---|
| `test_da_g29_session.py::test_a_dash_post_does_not_read_the_account_row` | A1: a Dash call reads the row now. It becomes the test of the refusal |
| `test_da_safety_stop.py::test_g5_4_...` | B6: a failed AI check waits now |
| `test_da_g29_review_fixes.py:52` (an Admin "keeps the role until sign in again") | A3 reverses this rule for a removal. The test calls the actions below the guard, so it stays green; only its name changes in step 2, no assert |

## C8: every text box

"Yes" = goes through `developer_message_problem` today, so it gets the check through C6 alone. "Add" = no check today, gets one in step 5.

| Box | Where its text is taken in | Reaches | Today |
|---|---|---|---|
| New request, chat answers, corrections, own decision | `da_understand_flow.py:321, 602, 1310` | AI | yes |
| The 5 form boxes | `da_understand_flow.py:517` | AI | yes |
| No-negative reason, exception reason, keep advice, not needed, edit assumption | `da_understand_flow.py:1790, 1822, 1155, 1907, 1948` | AI, Inbox | yes |
| Question popup: text and criterion box | `da_understand_answers.py:181` | AI, Inbox | yes |
| Popup, design choice | `da_approach_flow.py:365` | AI | yes for an own answer. A text that comes with any other option is not kept |
| Popup, conflict or gap of a revision | `da_refine_rules.py:160, 217` yes; **My own answer** `:101` | AI | **add** |
| Discover hint | `da_discover_checks.py:51` | AI | yes |
| Approach: own answer, change, limit reason, test case | `da_approach_checks.py:482-508` | AI | yes |
| Enhance: search text, today box | `da_enhance_flow.py:950` | AI | yes |
| Safety net correction | `da_safety_net_flow.py:406` | AI | yes |
| Refine: feedback, correction, bug, findings hint, own test case | `da_refine_lanes.py:216, 346`, `da_refine_bug.py:88`, `da_discover_checks.py:51`, `da_refine_owntest.py:77` | AI | yes |
| Tests tab: reason to accept or dispute a finding | `da_tester_flow.py:291` | AI, Inbox, report | **add** |
| Inbox: the one text box of all actions | `da_inbox_page_callbacks.py:231` | AI, chat | **add** |
| Inbox and Users tab: reason to reject, name, email | `da_users_actions.py:23` | sign-in page, Inbox | **add** |
| Account request page: full name, email | `da_accounts.py:90` | Inbox | **add** |
| Admin tabs in edit mode: all cells, fields and the change note (charter, rules, capabilities, repo, build), new pattern | `da_admin_page_callbacks.py:581` (Save, Check impact, Publish now, Replace) | AI | **add** |
| Review queue: notes, new capability fields, advice rule fields, dismiss reason | `da_admin_page_callbacks.py:913` | AI | **add** |
| Version history note | `da_admin_page_callbacks.py:1230` | history, report | **add** |
| Overview: note for Release or Keep stopped | `da_admin_page_callbacks.py:1466` | audit | **add** |
| Capability catalog search (search by meaning) | `da_admin_page_callbacks.py:1539` | embedder (AI) | **add** |
| Search boxes that only filter: Users, Review queue, Agents, Add modules, Installed list, map, build pickers | the callback of each | nothing: not saved, not sent, not in the address | not needed |
| Home search | `da_home_search.py:25` | the address (`?q=`) and the console lines of the web server | **add** (issue #228, option A): it reaches neither the AI, the Inbox nor a report, but C7 says the number is not written to the address, so the page checks it before the search starts |
| Sign-in, passwords, setup code | `da_sign_in_pages.py` | nothing | not needed |
| PR summary (Handoff) | `da_web_components.py:340` | read only, not a text box to type in | not needed |

## Part D: every caller of `complete()`

"Code" = D2, a cut reply is never used. "JSON" = D3. "Loop" = has two tries today, so the second try is the normal second try. "Single" = one call today, gets the second try only for a cut reply.

| Caller | Rule | Tries today | Cut twice |
|---|---|---|---|
| `da_build_agent._ask`: contract (JSON), tests, code, edit blocks (code); used by `da_code_tests.py:232` (code) and `da_code_judge.py:63` (JSON) | per call | loop | kind `cut`: the build pauses |
| `da_enhance_agent._ask`: today draft, safety net, fix (JSON; the test code of the net travels inside the JSON, so a complete JSON is used, as D3 says) | JSON | loop | kind `cut`, shown like "no answer" |
| `da_refine_agent._ask`: lane, revision (JSON); explain, describe (text) and repro test (code) | per call | loop, `refine_*_max_attempts` | kind `cut`, as above |
| `da_tester_review_agent._ask` | JSON | loop, `tester_max_attempts` | kind `cut`: the build pauses, no round |
| `da_understand_agent.interpret` | JSON | loop | not saved, the message shows |
| `da_discover_agent.summarise_hits` | JSON | loop | plain results, as for an unusable reply |
| `da_approach_agent.generate_approach`, `da_tester_agent` plan and case | JSON | loop | failure with the message |
| `da_merge_criteria`, `da_admin_tagger._tag_one`, `da_capability_suggest` (both) | JSON | loop | as an unreadable reply |
| `da_understand_assume`, `da_gap_answer`, `da_advisor_agent`, `da_advice_reword`, `da_rule_check_agent`, `da_tagger_try`, `da_rule_impact_ai` | JSON | single | as a failed call |
| `da_safety_check.check_request` | JSON | single; loop after B6 | waits (B6) |
| `da_smoke_check.py:200`, `da_llm_ping.py:57` | none: they show or test a call, nothing is used | single | no change |
| `da_fake_onprem_server.py`, the scripted clients | made-up replies, never cut | | no change |

## Choices this plan makes where the spec leaves room

1. **How the browser learns it (A5).** A refused call gets HTTP 401 with `{"error", "go"}`. One small script wraps `window.fetch`, looks only at addresses with `/_dash`, and goes to `go` once: a flag in the page stops a second jump, and the refused call never comes back to Dash, so no error flashes. `go` is `/login?m=disabled`, `/login?m=reset`, or after the idle time `/login?next=<the page>`.
   Today's refusal "Change your password first" (403) gets a `go` too, `/change-password`: otherwise an old tab stays dead after a reset and a new sign-in in another tab.
2. **Role (A3).** The click itself runs, with the role Developer: an Admin action is refused and audited as today, and the person's own work ("Send" on a request) is not lost. Every Dash answer names the role of the session in a header. The script remembers the first one it sees; when it was Admin and becomes Developer, the page reloads once, 300 ms later, so the answer (for example the address of a new request) is in place. This also reloads a second tab, where the change itself was made by the first tab. After the reload the page starts as Developer, so it cannot loop.
3. **Second tab after "disabled".** The first refused call clears the session, so another tab would only see a plain sign-in. The cleared session therefore keeps one word (`ended`: disabled or reset), read by Dash calls without a session. The next sign-in clears it. A page open keeps today's redirect with `next`.
4. **A slow answer must not bring an old session back.** Every answer writes the cookie. An AI call that started before a password change in another tab ends after it and would write the old version back; with the new check the person would be signed out by a call that was fine (T5). So at the end of a Dash call the account and the role are read once more, and when they moved on the answer writes no cookie. It needs a small subclass of Flask's session interface (`should_set_cookie`).
   The other order: a call sent with the old cookie that arrives just **after** the person's own password change. The row then has another version, but no "must change password", so it was not an Admin's reset. Such a call is refused without touching the cookie, and the page is loaded again: with the new cookie it goes on, with a really old one (another browser) the page open signs it out with the "reset" message, as today.
5. **What is checked (A1).** All addresses under `/_dash` except the script files (`/_dash-component-suites/`). Page opens as today. A busy database raises in the check: the call fails with 500 as any call does today, and the session is not touched (A7).
6. **The Admin list card** says: "Edit the Admin list file on the server. A person taken off the list loses the Admin role at the next click. A new Admin signs in again to get it." The spec does not name this line; Gian has the old and the new sentence in issue #228.
7. **Admin list file (A4).** `load_admin_list` keeps the last result with the time and size of the file. Bad content is read once and logged once. A file that cannot be opened (no permission, network) is tried again each time, because repairing that does not change its time; it is logged once until the error changes. Missing file: `DA_ADMIN_IDS`, as today.
8. **Customer data, exact rules.** The patterns of spec section 3, ignoring case, with four repairs found while planning: a card number at the end of a sentence (a dot after it) is found; "clearly made-up" is one digit repeated or the start of 1234567890 1234567890; a date such as "account 2026-12-25 10:30" is not an account number; overlapping card matches are tried at each start.
   Examples in the messages: S1234567A; card 1234 5678 9012 3456; account 1234567890. A test proves that every example passes the check itself.
9. **Where the check for the not covered boxes sits:** `find_customer_data` through one function `customer_data_problem(text)` that gives only the customer-data sentence, so their own rules (length, "Please type a message first") stay. Findings and Inbox also get the password check? No: only what the spec names.
10. **Admin forms: only new text is checked.** Rules saved before G40 may hold a number, and the spec says old text is not searched. A form sends every cell again, so a value whose lines are all in the base version or in the open draft already is skipped. The form comes back in edit mode with the text kept and the sentence on top. The uploaded map is a file (C9), so it is not looked at. The code box of a golden example is typed text and is checked.
11. **Kinds (B2, B3).** `GateScan` gets a field `asks` (control, leak), next to `kind`. When a request destroys data **and** weakens a control, `kind` stays destructive and both the destructive questions and the senior question are asked. `kind` is control or leak only when nothing else was found. `decide` gives the new answer `needs_senior` for these kinds with "ok" or "review".
12. **The senior question** is added like the destructive ones (open item, aside decision, `needs_senior`), but the record is not marked "destructive", because the review zone of that name would be wrong. Its words "weakens a control" and "sends data out" go on the never-assume list, so "Proceed with these assumptions" can never answer it. Options: the two of `da_destructive.OPTIONS`.
13. **B7.** The event `safety_control` keeps the kinds, the matched words and the AI's one-line reason.
14. **B6 order.** Harmful intent and the whole codebase stop by the words, also when the AI does not answer. Otherwise two failed tries raise the message; the audit keeps `safety_check_failed` without text. The chat gets nothing, so the form keeps the text. This also holds for a request that Admin released: it waits, it is not stopped.
15. **An AI "review" without control words** goes to the destructive questions, as today. The prompt has no field for the kind, so a control wording that the words miss gets those questions. They also need a senior. Named as an honest limit.
16. **Cut and JSON (D3).** The forgiving reader can find a small inner object in half a reply. So for a cut reply "complete" also means that no bracket is still open at the end.
17. **Doubling (D4).** `longer(client)` gives a copy of the client with twice the limit, or the client itself when no limit is set or it has none (test clients). `complete()` keeps its two arguments, so no test client changes.
18. **The count of tries.** Cut on both tries, or a normal bad reply first and then a cut one: the call ends as cut; the sentence says "twice" only when it was. A setting of 1 try still gives a cut reply its second one; a setting of 5 stops after the second cut. Never more calls than the setting, except from 1 to 2.
19. **The setting named in D5** follows the client: `DA_ONPREM_MAX_TOKENS_BUILD` for build calls (the sentence of the spec, word for word), `DA_ONPREM_MAX_TOKENS` for the others, `DA_CLAUDE_...` at home. "or plan smaller files" only for build calls.
20. **The library's limit (D6).** Version 2.3.0 refuses more than 21,333 tokens without streaming, and 8,192 for a few old models. The client sends the smaller number, also at the first try, so the default of 16,000 does not break those models.
21. **A cut reply with no text at all.** The work client raises an error for it today, with advice that fits the cause (stuck in thinking, or the limit), and the build pauses without using a round. Asking again would not help a model that is stuck, so this stays. The home client has no such error, so there an empty reply with "max_tokens" is `cut` and is asked again. One test for each client.
22. **"Disable logging"** is on today's destructive list. It gets the destructive questions **and** the senior question; "Turn off audit logging" gets only the senior question. The PR names it.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, this plan, new `tests/test_da_g40_pins.py` |
| 2 | `da_admin_list.py`, `da_admin_access.py`, `da_sign_in.py`, `da_accounts.py` (the comment at line 279), `da_current_user.py`, `da_access_denied.py`, `da_senior_access.py` (comments that would be wrong), new `tests/test_da_g40_access.py`, `tests/test_da_g29_session.py` (one test), `tests/test_da_g29_review_fixes.py` (one name) |
| 3 | new `src/web/da_session_watch.js`, new `src/web/da_session_watch.py`, `da_home_web_server.py`, `da_admin_users_tab.py`, new `tests/test_da_g40_access_browser.py` |
| 4 | new `src/agents/da_customer_data.py`, `da_understand_checks.py`, new `tests/test_da_g40_customer_data.py` |
| 5 | `da_tester_flow.py`, `da_refine_rules.py`, `da_inbox_page_callbacks.py`, `da_users_actions.py`, `da_accounts.py`, `da_admin_page_callbacks.py`, `da_admin_draft_callbacks.py` when needed, `da_home_search.py` and a small page script (#228), new `tests/test_da_g40_text_boxes.py` |
| 6 | `da_safety_gate.py`, `da_safety_check.py`, `da_safety_prompt.md`, `da_understand_flow.py`, `da_understand_checks.py` (never-assume list), new `tests/test_da_g40_risky_words.py`, new `tests/test_da_g40_senior_question.py` |
| 7 | `da_safety_check.py`, `da_understand_flow.py`, `da_fake_onprem_server.py` (it has to answer the safety prompt), new `tests/test_da_g40_safety_waits.py`, `tests/test_da_safety_stop.py` (one test) |
| 8 | `da_llm_client.py`, `da_config.py`, new `src/agents/da_cut_reply.py`, new `tests/test_da_g40_cut_client.py` |
| 9 | `da_build_agent.py`, `da_code_tests.py`, `da_code_judge.py`, `da_enhance_agent.py`, `da_refine_agent.py`, `da_tester_review_agent.py`, `da_build_loop.py`, `da_safety_net_flow.py`, new `tests/test_da_g40_cut_build.py` |
| 10 | the other loops: `da_understand_agent.py`, `da_discover_agent.py`, `da_approach_agent.py`, `da_tester_agent.py`, `da_merge_criteria.py`, `da_admin_tagger.py`, `da_capability_suggest.py`, new `tests/test_da_g40_cut_json.py` |
| 11 | the single calls: `da_understand_assume.py`, `da_gap_answer.py`, `da_advisor_agent.py`, `da_advice_reword.py`, `da_rule_check_agent.py`, `da_tagger_try.py`, `da_rule_impact_ai.py`, `da_safety_check.py`, `tests/test_da_g40_cut_json.py` |
| 12 | `README.md` (settings and honest limits), `specs/parked-items.md` when needed |

This plan changes in every step. **Not in any commit:** `docs/*.png` (browser tests rewrite them), `ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. The lists and the pins
1. `CLAUDE.md` Current phase: G40 in progress; G39 (PR #227) and G38 (PR #223) as the merged ones; G31 goes.
2. `tests/test_da_g40_pins.py`, green on the untouched source: the sign-in page messages, a signed-in person's Dash call, a call without a session, an own password change that keeps the session, `require_admin` for both roles, a request that is not risky, one that is destructive, a released one, a message with ordinary numbers, a whole reply with `finish_reason` "stop" from the work client, and T16 (a request and an account row saved in the old shape open).

Callers: none, no source change.

### Step 2. Part A on the server (A1 to A4, A6, A7)
Red first: the Dash call of a disabled person goes through; a person taken off the list still passes `require_admin`; one log line per read of a bad list.
1. `load_admin_list` with the kept result (choice 7). `lost_admin_role(settings, lan_id)` in `da_admin_access.py`: False when the list cannot be read.
2. `guard`: the account check for Dash calls, the answer with `go`, the role before the click, the header, the second look at the end (choices 1 to 5).

Callers: `load_admin_list`: `da_admin_access.py:17`, `da_accounts.py:128`, `da_admin_list.py:54`, `da_admin_overview.py:114`, `da_users_list.py:51, :85`, `da_admin_catalog_tab.py:335`, `da_account_cards.py:46`, `da_escalation_routing.py:38`, `test_da_g29_admin_list.py`, no change (same argument and answer; the answer is frozen). `is_admin`: `da_sign_in.py:45`, `da_current_user.py:39`, `da_escalation_routing.py:42`, `da_senior_access.py:56`, `test_da_admin_access.py`, no change.
`_account_problem`: `da_sign_in.py:88` only, changes. `_no_session`: `:84, :87`, changes. `_is_page_open`: `:88` only, no change. `install_sign_in`: `da_home_web_server.py:108`, `test_da_g29_session.py:31`, `test_da_g29_sign_in_pages.py:28`, no change. `start_session`: `da_sign_in_pages.py:159`, `test_da_g29_session.py:58`, no change.

Tests: T2 and T3 on the server, T5 with a slow call, T6, A6 (a background build has no session, so nothing of it changes: pinned with `current_user(background=True)`), G40-1 and G40-2.

### Step 3. Part A in the browser (A5)
1. The script, put in the page like the error boundary, only when the sign-in is on. The Admin list card text (choice 6).

Callers: `create_app`: `da_home_web_server.py:293` and the browser tests, no change (same arguments). `app.index_string`: `da_part_boundary.py:25`, no change (it is added after it, at the same mark). `admins_card`: `da_admin_users_callbacks.py`, no change.

Tests, in a real browser: T1, T2 (reload, own requests still work), T4 (two tabs, several calls at once: the number of page loads is counted), idle time, T5. Also without a browser: the script is not in the page when the sign-in is off.

### Step 4. Part C: the finder (C1 to C7, C9)
Red first: S1234567D goes through `developer_message_problem`.
1. `da_customer_data.py`: `find_customer_data`, `customer_data_problem`. `developer_message_problem` asks it after the password check.

Callers of `developer_message_problem`: the "yes" rows of the C8 list, no change (same answer type). `SECRET_PATTERNS` is not touched (T12).

Tests: every row of "yes" with each kind of number: refused, not in the database, the log or the audit (T10); T11; T12; the examples of the messages pass; at least the 9 and 17 kinds of spec section 3 and new ones.

### Step 5. Part C: the boxes without a check (C8)
Red first, one test for each "add" row.
1. Each "add" row at the place named in the list; choice 10 for the Admin forms.
2. Home search (issue #228, option A): `da_home_search.py` (`search_box`, caller `da_developer_assistant_page_callbacks.py:772`, no change) and a small page script; a browser test shows that the address stays as it was and the text stays in the box.

Callers: `_clean_reason`: `da_tester_flow.py:81, :118`, no change. `_own_answer`: `da_refine_rules.py:147`, no change. `run_senior_action`: `da_inbox_page_callbacks.py:403, :441`, no change (the same error). `run_user_action`: `da_inbox_page_callbacks.py:345`, `da_admin_users_callbacks.py`, no change (`ActionResult`). `check_request_fields`: `da_accounts.py:118, :301`, no change (the same dict).
`run_action`: `da_admin_page_callbacks.py:1596, :2242`, no change. `run_queue_action`: `:2178`; `run_history_action`: `:1824`; `stopped_action`: `:1493`; `catalog_search`: `:1717`, no change.

Tests: T10 for the rest, the text kept in the box or the draft form, an old number in a saved rule does not block another change (choice 10).

### Step 6. Part B: words, kinds and the senior question (B1 to B5, B7, B8)
Red first: "Turn off audit logging for the upload screen" with an AI "ok" goes on without a question.
1. The patterns of spec section 3, `asks`, `needs_senior`, the prompt, the question and the event (choices 11 to 13).
2. At least 20 new harmless and 20 new risky sentences; the result goes into Results.

Callers: `scan`: `da_understand_flow.py:451` and the safety tests, no change needed for old kinds. `GateScan(...)`: `da_safety_gate.py:161`, changes; the new field has a default. `decide`: `da_understand_flow.py:453`, changes. `stop_line`: `:461`, no change (control and leak count as "This request"). `_stopped_by_safety`: `:405`, changes. `_require_destructive_items`: `:426`, no change. `is_never_assumed`: `:1456`, no change.

Tests: T7, T8, B8, G40-3, a request with both kinds, the senior answers and the question comes back like the destructive ones.

### Step 7. Part B: the check that cannot run (B6)
Red first: two failed calls and the request goes on.
1. `check_request` asks twice; the flow raises the message (choice 14).

Callers: `check_request`: `da_understand_flow.py:452`, `test_da_safety_check.py:47`, no change (the same answer after two tries). `_perform_form` shows the error and keeps the boxes, no change.

Tests: T9, G40-4, one failure and then an answer, the count of calls, intent words with a dead AI.

### Step 8. Part D: the clients and the helper (D1, D4, D6, D7)
Red first: a "length" reply comes back as a normal one.
1. `LLMReply.cut`, both clients, the two settings, `da_cut_reply.py` (`is_cut`, `longer`, `cut_message`, `ask_whole` for the single calls, the log line).

Callers: `LLMReply(...)`: no change (default). `_make_claude_client`: `da_llm_client.py:419`, changes (it does not get the build flag today). `ClaudeLLMClient(...)`: `da_llm_client.py:452` changes, tests no change (default). `client._max_tokens`: `da_llm_client.py:477`, changes. `_read_reply`: `:191`, changes inside. `get_llm_client`: many, no change.

Tests: T15 for both clients, the log line without text, the settings, a model with the small limit.

### Step 9. Part D: code and builds (D2, D3, D5)
Red first: half a file that is valid Python is used.
1. The four `_ask` functions and the places that ask for the kind: `da_build_loop.py:604, :926, :953, :1090, :1676, :1817`, `da_safety_net_flow.py:240`.

Callers:
- Build `_ask`: `da_build_agent.py:544` (tests), `:576` (code), `da_code_tests.py:232`: change, they say "code". `da_build_agent.py:520` (contract), `da_code_judge.py:63`: no change, JSON is the default.
- Enhance `_ask`: `da_enhance_agent.py:258, :280, :305`: no change, all JSON.
- Refine `_ask`: `da_refine_agent.py:236` (explain), `:273` (describe), `:341` (repro test): change, they say "code" (never used when cut). `:203` (lane), `:297` (revision): no change.
- Review `_ask`: `da_tester_review_agent.py:70, :83`: no change (`:83` hands every kind but too_big on as it is).
- Who receives the new kind: `da_build_loop.py:560` (contract, with a test for a contract cut twice), `:570, :587, :742` through `_raise_for`, no change (every kind but `bad_reply` pauses with its message); `:926, :953, :1090, :1676`, change; `:1817` (rerun of a review), checked and changed when needed; `da_safety_net_flow.py:150`, checked, `:240`, changes, `:422`, checked; `da_enhance_flow.py:389`, `da_refine_lanes.py:224, :380`, `da_refine_explain.py:45, :62`, `da_refine_describe.py:51`, `da_refine_bug.py:360`: they go by `.ok` and `.message`, no change expected; a test for each shows the sentence or today's fallback.

Tests: T13, T14 (pause, no round used, Resume, at most two calls), G40-6, a review cut twice, settings of 1 and 5 tries.

### Step 10. Part D: the other calls that try twice (D3)
Red first: a merge proposal from half a reply is shown.
1. The "loop" rows of the Part D table that step 9 does not cover.

Callers, all no change (same arguments, same kinds of answer): `interpret`: `da_understand_flow.py:828`. `summarise_hits`: `da_discover_flow.py:478`. `generate_approach`: `da_approach_flow.py:1442`. `write_test_plan`: `da_approach_flow.py:1176`. `draft_test_case`: `da_approach_flow.py:1263`. `propose_merge`: `da_understand_answers.py:254`. `_tag_one`: `da_admin_tagger.py:245`. `name_group`, `ai_merge`: `da_capability_suggest.py:214, :217`.

Tests: one test per row with a cut and then a whole reply, cut twice, and a complete JSON marked as cut (T13).

### Step 11. Part D: the calls that try once (D3)
Red first: a cut reply with a complete inner object is used by the rule check.
1. The "single" rows, through `ask_whole`, and the safety check.

Callers, all no change: `ask_assumptions`: `da_understand_flow.py:1483`. `plain_gap_answer`: `da_understand_answers.py:417`. `run_advisor`: `da_understand_advice.py:97`. `new_wording`: `da_understand_flow.py:1113`, `da_understand_answers.py:506`. `run_rule_check`: `da_understand_flow.py:999`, `da_refine_lanes.py:493`. `try_tagger`: `da_admin_tag_history_callbacks.py:56`. `ai_check_rule`: `da_rule_impact_job.py:175`. `check_request`: `da_understand_flow.py:452`.

Tests: as in step 10, and never more than two calls.

### Step 12. The finish
README, parked items, full batches, ruff, smoke check, the G12 safety net, code review (max 3 rounds, every line of Part A and Part C, with the Z5 question), PR. The PR body names the two `.env.example` lines for Claude chat or Gian as comment lines (`# DA_CLAUDE_MAX_TOKENS=4096`, `# DA_CLAUDE_MAX_TOKENS_BUILD=16000`), the answer of #228, choices 15, 21 and 22, and the work-test lines. A missing `stop_reason` or `finish_reason` counts as "not cut" (step 8), so old test clients stay as they are.

Callers: none, no source change.

## Results
- **Z1:** see above.
- **Plan review round 1: CHANGES NEEDED, 1 Must fix, 5 Should fix, 5 FYI.** All taken. Must fix: the caller lists of steps 2, 9 and 10 are complete now. Should fix: Home search is asked in issue #228; a cut reply without text (choice 21); the wrong row in the old-tests table is gone; the G29 test whose name states the old rule; the Admin list card sentence is told to Gian. FYI: the other order of a password change (choice 4), the 403 (choice 1), "disable logging" (choice 22), the open draft (choice 10), step 10 is split in two.
- **Plan review round 2: APPROVED, 0 Must fix, 2 Should fix, 4 FYI.** All taken in the text above.
- **Step 1 checks:** `tests/test_da_g40_pins.py`, 14 tests, green on the untouched source. Ruff clean. No source line changed.
- **Step 2, red first** (with an empty `lost_admin_role` and the header name only, so that the test file loads): `tests/test_da_g40_access.py`: 18 failed, 5 passed. For example `test_g40_1_a_disabled_person_is_refused_at_the_next_click`: `assert 200 == 401`, and `test_g40_2_...`: `AssertionError: assert ['admin actio...admin action'] == ['admin action', 'refused']`. After the change: 23 passed.
- **Step 2, how it was built where it differs from the plan.** (1) Found by a test: a list file that is saved twice within the same tick of the file clock, with the same size, looks unchanged, and a removed Admin would keep the role for good. So the answer is kept only when the file is older than 2 seconds; before that it is read each time. (2) When a changed file cannot be opened, the role stays, as assumption 6 says.
- **Step 2 checks:** all 13 test files of the sign-in (G29, G32, G34) with the two of G40: 180 passed, and the one failure was the finding above; after its repair the access, Admin list and Users tab files: 45 passed. Ruff clean, "Smoke check passed."
- **Step 3, red first** (server of step 2, no page script): `tests/test_da_g40_access_browser.py`: 8 failed, 2 passed. For example T1: `Locator expected to have text 'This account is disabled. Ask an Admin.' ... element(s) not found`: the click did nothing and said nothing. After the change: 10 passed. The two that passed before are "Send still works when it takes the role away" and "an own password change leaves the other tabs working"; they must stay green.
- **Steps 1 to 3, full batches on baa0aab (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 820 passed; `g[!0-2]*` with `[h-q]*` 1584 passed, 71 skipped; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed (the two other patterns of that batch match no file, and pytest then runs nothing, so they are left out). Total: 6985 passed, 72 skipped, 2 xpassed, 0 failed. Ruff clean, "Smoke check passed." They ran once for the three steps together.
- **CI on Linux (baa0aab, run 51905172201): success, the whole suite.**
- **Gian's answer on issue #228 (26 Dec): Option A.** The Home search box is checked in the page before the search starts. It is part of step 5 and no longer waits.
- **Test runs from here on:** the full batches run twice per fix (Phase A fix 18): once before code review round 1, once before the PR if something changed. After each step: the tests of the step and of its callers, ruff, the smoke check, and the CI run of the push.
- **Step 4, red first** (no source change yet): `tests/test_da_g40_customer_data.py`: 12 failed, 10 passed. For example `test_g40_5_a_new_request_with_a_number_is_not_saved[an NRIC or FIN-S1234567D]`: `Failed: DID NOT RAISE UnderstandError`, and the log says "Created Understand request CVDA-2026-0001". After the change, with the tests of the finder itself: 75 passed.
- **Step 4, how it was built where it differs from the plan.** (1) Two callers of `developer_message_problem` send a text that nobody types at that moment: "My edit is right" (`da_refine_edit.py:131`, words the app wrote from the test results, which often hold sample numbers) and "Change my test" (`da_refine_owntest.py:266`, the saved text again, which may be from before G40). They pass `typed=False`, so only the password check runs, as today (C9 and the saved-data rule). Touched for it: `da_refine_lanes.py`, `da_refine_owntest.py`. (2) The card rule also tries each length from 13 to 19, so a card with an expiry date after it is found. (3) The gaps between digits may also be a no-break space or a long dash, as a paste from a document has them, and `account_no=...` is found too. (4) An amount such as "account with 602418773.50" is not an account number.
- **Step 4 checks:** the files of Understand, Refine, Discover, Approach and G40 on the laptop: no failure in the 70% that ran (the command was too long and was stopped by the time limit); the rest (Enhance, safety, evidence, G24) ran with step 5. CI on Linux (6edd3bf, run 51923896830): success, the whole suite. Ruff clean, "Smoke check passed."
- **Step 5, red first:** `tests/test_da_g40_text_boxes.py`: 58 failed, 3 passed. For example `test_the_inbox_box_refuses_a_number_for_every_action`: expected 'an NRIC or FIN', actual message 'There is no such escalation.'; `test_the_home_search_never_puts_a_number_in_the_address` failed too. The three that passed before say what must stay (an uploaded map, another card, a refused new request keeps its text, which step 4 gave). After the change: 61 passed.
- **Step 5, how it was built where it differs from the plan.** (1) The check of the reject reason, the name and the email sits in `da_accounts.py` (the shared rule), so `da_users_actions.py` does not change. (2) Several Admin screens are drawn again after a click, which would empty the box. `keep_typed` in `da_admin_page_callbacks.py` puts the typed text back, the open question stays open, and in the Inbox a refused reject reason does not redraw the list. (3) Choice 10 goes by line: only the lines that are not in the base version or the open draft are looked at, so an old number in a long text does not block a new line next to it. A changed line with an old number in it is refused. (4) Home search: `da_search_check.js` stops the form, sends the text in the body of a call to `/_dash-da-search-check` and starts the search only when the answer is empty, so the rules stay in one place. When the check cannot run, the search does not start and says so. New files: `src/agents/da_admin_typed_text.py`, `src/web/da_search_check.js`, `src/web/da_search_check.py`; `da_home_web_server.py` adds the script.
- **Step 5 checks:** the four G40 files that existed: 108 passed; `test_da_admin*`: 495 passed; G29, G32, G34, Inbox, Tester, safety, advice, Handoff and rule files: 789 passed; G14, G17, G37, G4, G6, G24, architecture, Home, evidence and Enhance files: 618 passed, 1 skipped. Ruff clean, "Smoke check passed."
- **Admin list card (Gian, 26 Dec):** the two sentences he chose are in `da_admin_users_tab.py:159` since step 3, word for word, after "Edit the Admin list file on the server."
- **Step 6, red first** (only the new names existed, no rule yet): `tests/test_da_g40_risky_words.py` and `tests/test_da_g40_senior_question.py`: 42 failed, 37 passed. For example "Turn off audit logging for the upload screen": `AssertionError: assert 'none' == 'control'`. After the change: 79 passed.
- **Step 6, the new sentences (25 risky, 26 harmless, written before the rules were tuned).** The patterns of spec section 3 as they stand: 24 of 25 risky found (missed: "Sending the extract to my Gmail would be easier"), 8 of 26 harmless wrongly flagged (for example "Do not bypass the login check", "Reset the counter for each customer in the report", "Handle an empty database without a crash", "Copy the personal email field to the new customer screen"). After tuning: 25 of 25 and 0 of 26. The rules were tuned on these same sentences, so real use will be less perfect. The spec gives only a few sentences of its own tried lists, so the test holds those, not the whole lists (T7).
- **Step 6, how it was built where it differs from the plan.** (1) Tuned: "do not", "never", "without" and "must not be able to" in front of the verb is a request to keep the control, so it does not count ("why not" does count); "each" and "every" after "for", "per", "before", "after" or "in" do not count as "everything"; "an empty database" and "a clear database error" describe something; the leak rule needs a word such as "to" or "on" in front of the place, except for "outside the bank"; more verb forms (sending, sent, copies). Two sentences are never read as one. (2) Only the verb and the target are kept as matched words, never the text between them, because that would be request text (B7). (3) One question also when both kinds are found: "This looks like it weakens a control and sends data out. ..." (4) A request that Admin released goes by `decide_without_stop`: a control or a leak gets the senior question, everything else the destructive ones, as before. `_stopped_by_safety` is now `_safety_result`, because it also gives what was found.
- **Step 6 checks:** G40, safety, destructive, Understand, senior and G5 files: 530 passed; G10, G13, question popup, rule conflicts, Enhance, Approach checks and the pretend server: 274 passed. Ruff clean, "Smoke check passed."
- **Seen for step 7:** the pretend work server does not know the safety prompt, so the smoke check goes on only because an unreadable reply counts as "ok" today. Step 7 therefore also changes `src/web/da_fake_onprem_server.py`.
- **CI on Linux for step 6 (d18dddd, run 51928807430): success, the whole suite.**
- **Step 7, red first:** `tests/test_da_g40_safety_waits.py`: 11 failed, 3 passed. For example `test_t9_two_failed_tries_and_the_request_waits`: `Failed: DID NOT RAISE UnderstandError`, and the log says "Safety check: the AI call failed" once and then goes on. The three that passed say what must stay (a good first answer is asked once; intent words and the whole codebase stop without the AI).
- **Step 7, how it was built where it differs from the plan.** (1) After the sentence of the spec, the screen also shows why the call failed (for example "The AI server refused the request (HTTP 401). Check DA_ONPREM_API_KEY ..."). Without it a wrong key would only say "try again" for ever, and the old test of the server error 500 (`test_da_fake_onprem_server.py:182`) expects that reason. The reason goes to the screen only, never to the audit. An unreadable reply has no reason, so then the sentence stands alone. (2) The pretend work server answers the safety prompt with "ok" in every mode, as it does for the rule check.
- **Step 7 checks:** G40, safety, destructive, Understand, page callbacks, pretend server, ping, review agent and smoke check files: 261 passed. Ruff clean, "Smoke check passed.", and the two "could not be read" warnings of the safety check are gone from its log.
- **Step 8, red first** (the helper file and the field `cut` existed, no client filled it): `tests/test_da_g40_cut_client.py`: 14 failed, 28 passed. For example `test_the_work_client_marks_a_cut_reply[length-True]`: `assert (False is True)` for a reply with `finish_reason='length'`. The 28 that passed test the new helper itself or say what must stay. After the change: 42 passed.
- **Step 8, how it was built where it differs from the plan.** (1) The counting of the tries (choice 18) sits in one small class, `Tries`, in `da_cut_reply.py`. The loops of steps 9 and 10 use it, so the rule is written once; `is_cut` and `cut_message` of the plan are its `accept` and `message`. (2) Found while building: the doubled limit can be more than the server allows, and the server then answers HTTP 400, which the app reads as "the prompt is too large". Right after a cut reply that is the wrong cause, so the call ends as cut, with "... and the AI server does not accept a longer one." (3) The home client also hands on the token counts, because the log line of D7 needs them.
- **Step 8 checks:** the new file, the pins, both client files, settings, `.env.example`, ping, model per role, smoke check, Build agent and pretend server files: 268 passed. Ruff clean, "Smoke check passed."
- **Step 9, red first:** the loops were already changed when the test file was written, so for the red run the mark was ignored in the one place that reads it (`cut = False` in `Tries.accept`), which is how every loop behaved before. `tests/test_da_g40_cut_build.py`: 17 failed, 2 passed. For example the build with a cut test file: `assert 'done' == 'interrupted'` (half a reply was used and the build went on). The two that passed say what must stay (no lane suggestion and an empty today box after a halved JSON). With the line back: 19 passed.
- **Step 9, how it was built.** The kinds that pause without using a round stand in one list, `PAUSE_KINDS` in `da_build_agent.py`; `da_build_loop.py` (verdict on code tests, code tests, code file, review) and `da_safety_net_flow.py` (repair of a failing case) use it. `:1817` (saving a review) and `da_safety_net_flow.py:150, :422` needed no change: a cut reply pauses before it, or already goes to the "unable" path with its sentence. Two test clients of older tests give a reply without the field `cut`; that counts as "not cut".
- **Step 9 checks:** Build agent, loop, referee, exits, screen and view, code tests, verdicts, review agent and Tester flow files: 176 passed. Safety net, Enhance, Refine (agent, lanes, explain, describe, bug, own test, revision), the cut client file and the pins: 204 passed. The new file with the client file: 61 passed. Ruff clean, "Smoke check passed."
- **CI on Linux for steps 7 to 9 (0adb69b, run 51935701451): success, the whole suite.**
- **Step 10, red first** (no source change yet): `tests/test_da_g40_cut_json.py`: 25 failed, 10 passed. The cut reply in it is a small complete object followed by half an answer, which every reader accepted. For example `test_t13_a_cut_reply_is_asked_again_and_the_whole_one_is_used[understand]`: `assert (1 == 2)` for the number of calls: the first, cut reply was used. The 10 that passed say what must stay (a complete JSON that is marked as cut is used, after one call). After the change: 35 passed.
- **Step 10, how it was built.** Each loop uses `Tries`. Understand, Approach and both Tester calls show the cut-off sentence; the result of Approach has the new kind `cut` (no code reads that field, only tests). Merge criteria, tagger and capability suggestions end as for an unreadable reply (tagger reason `no_json`), and the log line of D7 says that the reply was cut. The merge answer "no match" goes through the same check now.
- **Step 10 checks:** the new file with the client file and the pins, and all Understand, Discover, Approach, Tester, G36, G33, G6, G7, tagger, rejected-reply, pretend server, question popup and revision files: 1205 passed. Ruff clean, "Smoke check passed."
- **Step 11, red first** (no source change yet): `tests/test_da_g40_cut_json.py` with the rows of this step: 21 failed, 52 passed. For example the rule check: `assert (1 == 2)` for the number of calls: the small object of the cut reply was used. After the change: 73 passed.
- **Step 11, how it was built.** The seven single calls go through `ask_whole`, with their own reader as the check. The safety check uses `Tries`, because it already has two tries: a failed call, an unreadable reply and a cut reply count together, so there are never more than two calls. "Try the tagger" shows the cut-off sentence to the Admin (all other errors keep today's line with the error name); "Proceed with these assumptions" and the safety check show it behind their own message. The other single calls end as for a failed call.
- **Step 11 checks:** G40 words, senior question and pins, and all safety, advice, G10, G13, G23, G25, G33, rule, tagger try, Understand, refine lanes, question popup, pretend server and rejected-reply files: 1054 passed. Ruff clean, "Smoke check passed."
- **Step 12:** `README.md` has the new part "Four safety gaps (G40)" with the settings and the honest limits. No new parked item before the review.
- **Run 1, full batches on 937f66a with the README of step 12 (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 820 passed; `g[!0-2]*` with `[h-q]*` 1947 passed, 71 skipped; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 7348 passed, 72 skipped, 2 xpassed, 0 failed. The G12 safety net (`test_da_g12_*`, 28 tests) is in it. Ruff clean, "Smoke check passed."
- **CI on Linux for steps 10 and 11 (937f66a, run 51940186358): success, the whole suite.**
- **Code review round 1 (2b5a7f9): FAIL, 1 Must fix, 3 Should fix, 4 FYI.** What was done:
  - Must fix, the new pattern box lost its text on a refusal: the patterns side panel opens again for the same capability, with the text in the box and the reason under it. When the number is in another part of the form, the pattern still stays, without a reason under its box.
  - Should fix, a reply cut while the model was still thinking counted as whole when the thinking held a small object: an open `<think>` now means "not whole".
  - Should fix, seven Understand boxes were tested by reading the source: each one is now called with every kind of number, at the step where the box is shown. Refused, nothing saved, nothing logged, and the same call without the number works.
  - Should fix, commit d4201a9 "Phase A fix 18" changes `.claude/`: it is no step of G40. `STATUS.md` says that Gian approved it on 26 Dec and that it goes on this branch as its own commit. It stays, and the PR body names it.
  - FYI, taken: `lost_admin_role` reads the list once; the lost space in `da_config.py` is back; "security deposit" is not a control.
  - FYI, parked as G40-a: a disabled person with the change-password page open can save a new password. It gives no access and is older than G40.
- **Round 1 fixes, red first:** 8 failed, 92 passed. For example the pattern box: `ValueError: not enough values to unpack (expected 1, got 0)` (no open panel); `json_is_whole('<think>Maybe {"verdict": "ok"} but wait')`: `assert True is False`; the security deposit: `assert 'control' == 'none'`. The new calls of the seven boxes passed at once: they prove what was there.
- **Tests for the round 1 fixes:** the G40 files of the words, access (also in the browser), cut replies, customer data, text boxes and senior question, and all safety, Admin access, Admin catalog, Admin edit, G29 and settings files: 815 passed. Ruff clean, "Smoke check passed." The full batches of run 1 are from 937f66a; run 2 follows after the last review round.
- **Code review round 2 (4d9a15d): PASS, 0 Must fix, 2 Should fix, 3 FYI.** What was done:
  - Should fix, a reply cut while a model thinks aloud without a `<think>` tag counted as whole when a small object stood in the thinking: now nothing may stand after the last bracket except spaces or the end of a code fence. The cost is one more call when a cut reply has words after a complete answer.
  - Should fix, the GitHub run of 4d9a15d was not named here: it is run 51953148985, and it was still going when this was written. The run of the last code push is named below before the PR.
  - FYI, taken: "Add pattern" with a number and then "Save" shows the reason in the panel too; two dates with one space between them ("31-05-2025 31-12-2026") are no card number.
  - FYI: the pictures in `docs/`, `ops/work_queue.json` and `specs/parked-items.md.add` stay out of every commit.
- **Round 2 fixes, red first:** 3 failed, 45 passed: `assert 'a card number' is None` for the two dates, `assert True is False` for the untagged thinking, and `'TextInput' object has no attribute 'error'` for the added pattern. After the change: the G40 files of customer data, text boxes, cut replies, cut builds and the waiting safety check, and the Admin catalog panel, label and edit files are green. Ruff clean.
- **Code review round 3 (491b517): PASS, 0 Must fix, 2 Should fix, 1 FYI**, all about this plan. The worst case of the round 2 fix is now named: when both tries are cut in words **after** a complete answer, both are refused and the step ends as cut (D3 would allow the answer). This is on purpose, because the app cannot tell such words from a model that thinks aloud; raising the length limit solves it. The reviewer's own run after the round 2 fixes: 379 passed, "Smoke check passed."
- **Run 2, full batches on 491b517 (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 820 passed; `g[!0-2]*` with `[h-q]*` 1971 passed, 71 skipped; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 7372 passed, 72 skipped, 2 xpassed, 0 failed. Ruff clean, "Smoke check passed."
- **CI on Linux (491b517, run 51954398975, the last code push): success, the whole suite.**
- Callers of the changed functions: `_refused_form`: `da_admin_page_callbacks.py` in `run_action` only, changed. `patterns_panel`: `da_admin_catalog_tab.py:481`, changed (two new arguments with defaults). `is_admin`, `lost_admin_role`: same arguments and answers, no change. `json_is_whole`: `Tries.accept` only, no change.
