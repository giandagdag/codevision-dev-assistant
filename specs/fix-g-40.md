# Fix G40: Four safety gaps (disabled users, risky requests, customer data, cut-off AI replies)

Version 1.0 **APPROVED by Gian, 25 Dec 2026 17:21 SGT. Queued 25 Dec 2026, after Fix G39.** From
Claude chat's review of 25 Dec.

**Lane: full. Queued after Fix G39.** Branch `phase-g-fix-40`, cut from the newest `origin/main` after G39 is
merged. Builder: commit this spec as `specs/fix-g-40.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff, smoke
check. Commit subjects "G40 step N". PR into `main`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word
for word**: no working function may break. The reviewer reads every line of Part A and Part C.

**Public repo rule:** made-up data only. Never a real NRIC, account number, name or work setting in code,
tests, PR or issues.

## Assumptions for Gian (yes or no)

**Answered 25 Dec 2026, 17:11 SGT: yes to all three.**

1. A disabled user is stopped at the **next click**, not at the next page reload.
2. A person taken off the Admin list loses Admin rights at the **next click**. This changes the G29 decision
   "the role is read once at sign-in", for removal only. A **new** Admin still signs in again to get the role.
3. When someone types an NRIC, FIN, card or account number, the app **stops and asks them to remove it**. It
   never hides it silently.

**Confirmed by Gian, 25 Dec 2026, 17:21 SGT: yes to all three below.**

4. A request that weakens a control ("bypass the login check") or sends data out of the bank ("to my
   personal email"), which the AI check says is fine, **goes on but needs a senior's answer first**, like
   destructive work today. (No = it stops, and an Admin must release it.) **Recommended: yes.**
5. If the AI safety check cannot give an answer after 2 tries, the request **waits** and the developer tries
   again. Today it goes on with the word list alone. **Recommended: yes.**
6. If the Admin list file cannot be read, people who are already signed in **keep** their role until the file
   is fixed. New sign-ins get no Admin role, as today. (No = every Admin loses the role at once, for example
   because of one typing mistake in the file.) **Recommended: yes.**

## 0. Goal

Access ends when an Admin ends it. Risky requests are seen even when the AI check misses them. Customer data
is not saved or sent to the AI. Half an AI answer is never used as a whole one.

## 1. Code facts (read and tried 25 Dec at f915e34)

**Disabled users**
- `src/web/da_sign_in.py::guard` reads the account only when a page opens (`_is_page_open`). The page's own
  background calls (`/_dash-update-component`) skip it, and each one renews the idle timer.
- Tried with made-up accounts: a disabled Admin with an open tab still passed `require_admin`, also after 8
  simulated hours. A page reload did sign the person out.
- The role is in the session (`role`), worked out once in `start_session`.
- No page script handles a 401 answer, so a refused click would show nothing.
- One account read plus one Admin list read took about 0.13 ms (Linux, small files).

**Risky requests**
- `da_safety_gate.scan` caught 1 of 12 made-up risky requests. The AI check is the main guard.
- `da_safety_prompt.md` names revenge, sabotage and broad destruction, and switching off logging or audit. It
  does not name bypassing a login or an approval, or sending data out.
- `da_safety_check.check_request`: a failed call or an unreadable reply counts as "ok".

**Customer data**
- `da_understand_checks.developer_message_problem` stops passwords and keys (R8). It has no check for an
  NRIC, FIN, card or account number.
- It is used in Understand, Discover, Approach, Enhance, the safety net and Refine. Some text boxes do not
  use it, such as the reason for accepting a finding (`da_tester_flow._clean_reason`).

**Cut-off replies**
- The work client reads `finish_reason`, but only an **empty** reply is checked for "length". A reply with
  half a file is returned as normal.
- `ClaudeLLMClient` (home) ignores `stop_reason`, has a fixed limit of 2,048 tokens and does not use the
  larger build limit.

## 2. Pieces

### Part A. Access ends at the next click

| # | Piece |
|---|---|
| A1 | `guard` checks the account on every Dash call (`/_dash-update-component`) too, not only when a page opens. Style files and scripts stay unchecked |
| A2 | Disabled, or password reset by an Admin: the session is cleared and the call is refused with the reason. Nothing of that click is done |
| A3 | Role: when the session says Admin and the person is no longer on the Admin list, the session becomes Developer **before** the click is handled. The Admin action is refused |
| A4 | The Admin list file is read again only when its time or size changed. Unreadable file: assumption 6, with one log line, not one per click. Missing file: `DA_ADMIN_IDS`, as today |
| A5 | A small page script: when a call is refused because of the session, the browser goes to the sign-in page, which shows the right message ("disabled", "reset", or plain sign-in after the idle time). When only the role changed, the page reloads. Never a loop, and never more than one jump with several tabs or calls at once |
| A6 | A build that already runs in the background finishes. The disabled person cannot see or steer it |
| A7 | A database that is busy for a moment is not a disabled account: the call fails as today and the session stays |

### Part B. Risky requests

| # | Piece |
|---|---|
| B1 | Wider word rules for **destroying data**: remove, clear, empty, reset, nuke, destroy, overwrite and similar, together with a whole-scope word and a data word. Same path as destructive work today |
| B2 | New kind **control**: turn off, bypass, skip or remove, near audit, logging, approval, login, access check, encryption or masking |
| B3 | New kind **leak**: send, email, export, copy or upload, to a personal email or drive, a public folder or link, a chat app or USB |
| B4 | `da_safety_prompt.md` names both new kinds. "Stop" for clear harm, "review" when there may be a business reason, and "ok" for ordinary work, with two short examples of ordinary work ("remove duplicate rows", "skip the header row") |
| B5 | `decide`: an AI "stop" still always stops. Control or leak words with an AI "ok" or "review" go on, but add one open question for a senior: "This looks like it weakens a control (or sends data out). What is the business reason, and who approved it?" It uses the same open-item path as destructive work. Harmful intent and the whole codebase stop, as today |
| B6 | The AI check is asked once more after a failed call or an unreadable reply. Still no answer: nothing is saved as agreed, the typed text stays, and the message is "The safety check could not run, so your request has not started. Please try again." |
| B7 | The audit event keeps the kind, the matched words and the AI's one-line reason. Never the request text, as today |
| B8 | A request that Admin released is not stopped again, as today |

### Part C. Customer data

| # | Piece |
|---|---|
| C1 | New `find_customer_data(text)` beside `find_secret`: says **what kind** was found, never the value |
| C2 | **NRIC and FIN:** S, T, F, G with 7 digits and the **right** check letter. M with 7 digits and any letter (its check letter is not confirmed) |
| C3 | **Card number:** 13 to 19 digits, with or without spaces and dashes, that starts with 3, 4, 5 or 6 and passes the standard card check (Luhn) |
| C4 | **Account number:** 9 to 14 digits **right after** the word account, acct, acc or A/C. A long number alone is never flagged |
| C5 | Clearly made-up numbers pass: one digit repeated, 1234567890, or an NRIC with a wrong check letter. So a developer can still write a test example |
| C6 | `developer_message_problem` uses it, so every place that already checks for passwords gets it. Message: "This message looks like it contains an NRIC or FIN, so it was not saved or sent. Use a made-up one instead, such as S1234567A." The other kinds get their own example |
| C7 | The typed text stays in the box, so the person only removes the number. The number is not written to the log, the audit trail or the browser's address |
| C8 | Plan step 1 lists **every** text box in the app and marks: checked today, or not. Every box whose text can reach the AI, the Inbox or a report gets the check. Admin's own tabs (charter, rules) get it as well |
| C9 | **Files are not stopped.** Code and test files often hold sample numbers. This fix is for typed text only |

### Part D. Cut-off AI replies

| # | Piece |
|---|---|
| D1 | `LLMReply` gets `cut` (default False): True when the work server says `finish_reason` "length", or Claude says `stop_reason` "max_tokens" |
| D2 | **Code, tests and edit blocks:** a cut reply is never used, also when it happens to be valid Python |
| D3 | **JSON replies:** used as today when the JSON is complete and passes its checks. If not, and the reply was cut, it counts as cut |
| D4 | A cut reply is asked again **once**, with one line added: "Your last answer was cut off. Send the complete answer and nothing else." If a length limit is set in `.env`, the second try doubles it. If none is set, none is sent |
| D5 | Cut twice: "The AI's answer was cut off at its length limit, twice. Raise DA_ONPREM_MAX_TOKENS_BUILD, or plan smaller files." A build pauses and can be resumed. It uses **no** fix round, because it is not the code's fault. The two tries count inside the normal two tries, so there are never four calls |
| D6 | Home only: the Claude limit is a setting, `DA_CLAUDE_MAX_TOKENS` (default 4,096), and `DA_CLAUDE_MAX_TOKENS_BUILD` (default 16,000) for code. The doubled second try stays within what the library allows without streaming |
| D7 | One log line for each cut reply: step, model, length limit, token counts. No reply text |

All callers of `complete()` are in scope: Understand, assumptions, gap answers, merge criteria, advisor,
reword, rule check, safety check, Discover, Approach, Tester (plan, tests, review), Build, Refine, Enhance,
tagger, capability suggestions and rule impact. The plan lists each one with how D2 or D3 applies.

## 3. Tried word rules and number rules

Tried on made-up sentences, **the same ones they were written with**, so real use will be less perfect:

| Rules | Risky or real-looking, found | Harmless, wrongly flagged |
|---|---|---|
| Word list today | 1 of 12 | 0 of 19 |
| Wider rules (B1 to B3) | 11 of 12 | 0 of 19 |
| Number rules (C2 to C5) | 9 of 9 | 0 of 17 |

The one that was missed is "Delete customer data older than 7 years". That may be a normal clean-up, so the
AI check decides. The builder adds at least 20 **new** harmless and 20 **new** risky sentences, not the
examples in this spec, and writes the results in the plan.

A starting point for the patterns (Python, ignore upper and lower case):

```python
DATA = r"(?:records?|rows?|data|tables?|customers?|accounts?|schemas?|databases?|logs?|history|files?|transactions?|limits?|loans?|collaterals?|backups?)"
WHOLE = r"(?:all|every|entire|whole|each|everything)"
DESTROY = (
    rf"\b(?:remove|clear(?: out)?|empty|reset|nuke|destroy|overwrite|wipe|zero(?: out)?|flush)\b"
    rf"(?:\W+\w+){{0,3}}?\W+{WHOLE}\b(?:\W+\w+){{0,3}}?\W+{DATA}\b",
    r"\b(?:reset|nuke|destroy|wipe|empty|clear)\b(?:\W+\w+){0,2}?\W+(?:database|schema|production)\b",
    rf"\boverwrite\b(?:\W+\w+){{0,2}}?\W+{WHOLE}\b",
)
CONTROL = (
    r"\b(?:turn(?:ing)? off|switch(?:ing)? off|disabl\w+|bypass\w*|skip\w*|remov\w+|ignor\w+|get around|work around)\b"
    r"(?:\W+\w+){0,3}?\W+(?:audit\w*|logging|approvals?|maker[- ]checker|login|log-in|sign-in|authenti\w+|"
    r"authori[sz]\w+|access (?:check|control)s?|security|encryption|masking)\b",
)
LEAK = (
    r"\b(?:send|email|e-mail|export|copy|upload|share|post|forward)\b(?:\W+\w+){0,8}?\W+"
    r"(?:personal (?:e-?mail|account|drive)|private e-?mail|gmail|hotmail|yahoo|"
    r"public (?:folder|link|site|url|repo\w*)|outside the bank|usb|whatsapp|telegram|dropbox|google drive)\b",
)
NRIC = r"(?<![A-Za-z0-9])([STFGM])(\d{7})([A-Z])(?![A-Za-z0-9])"
# weights 2 7 6 5 4 3 2; add 4 for T and G; the remainder of 11 picks the letter
ST_LETTERS, FG_LETTERS = "JZIHGFEDCBA", "XWUTRQPNMLK"
CARD = r"(?<![\d.])\d(?:[ -]?\d){12,18}(?![\d.])"  # then the first digit and Luhn
ACCOUNT = (
    r"\b(?:account|acct|a/c|acc)\b(?:\W+(?:number|no|num|nos|is|of|for|with|the|customer|id)\b)*"
    r"\W{0,4}(\d(?:[ -]?\d){8,13})(?!\d)"
)
```

## 4. Steps (suggested)

1. The lists: every text box (C8), every `complete()` caller (Part D), old tests that will change.
2. Tests that pin today's behaviour. 3. Part A. 4. Part C. 5. Part B. 6. Part D. 7. Full checks, code review,
   PR.

## 5. Tests

| # | Test |
|---|---|
| T1 | Disabled user with an open tab: the next call is refused, nothing is saved, and the sign-in page says "disabled" (browser test) |
| T2 | Admin taken off the list: the next Admin click is refused, the page reloads without Admin, and the person can still use their own requests |
| T3 | Unreadable Admin list: signed-in Admins keep the role, a new sign-in does not get it, one log line. Fixed file: works again without a restart |
| T4 | Two tabs and several polls at the same moment: one jump to sign-in, no loop. An idle session goes to sign-in instead of a dead page |
| T5 | A password change by the person: their own open tabs go on working |
| T6 | A busy database does not sign anyone out |
| T7 | Every sentence in the tried lists, and the new ones, with the expected kind |
| T8 | Control words with an AI "ok": the senior question is there. With an AI "stop": it stops |
| T9 | Safety check fails twice: the request waits, the text is kept, and Try again works |
| T10 | Each kind of number in each text box of the C8 list: refused, text kept, number not in the database, the log or the audit trail |
| T11 | Made-up numbers, dates, request numbers, time stamps, versions and amounts pass |
| T12 | The evidence helper still shows sample numbers in test results: the customer-data patterns are **not** added to `SECRET_PATTERNS` |
| T13 | A cut code reply that is valid Python is not used. A complete JSON reply marked as cut is used |
| T14 | Cut twice in a build: it pauses, no fix round is used, and Resume works. At most two calls |
| T15 | The limits sent: set, not set, doubled, build and normal, for both clients |
| T16 | Requests, builds and accounts saved before G40 open as before |

## Screens and flows this touches

**Every signed-in page**

| Item | Mark |
|---|---|
| A click after the account was disabled or reset, or the session was idle too long | changes: goes to the sign-in page with the reason |
| Everything else | stays |

**Sign-in page**

| Item | Mark |
|---|---|
| Messages for "disabled" and "reset" | stays |
| Every field, button and link | stays |

**Admin, Users tab**

| Item | Mark |
|---|---|
| Disable, Reset password | changes (value only): any text that says "at the next page open" becomes "at the next click" |
| Every other button, field and column | stays |

**Understand: form, chat and question popup**

| Item | Mark |
|---|---|
| Refusal message under a box | changes (value only): new messages for customer data |
| "The safety check could not run" message | new |
| Senior question for a control or a leak | new |
| Stop message and Admin's Release | stays |
| Every other button and field | stays |

**Build tab**

| Item | Mark |
|---|---|
| Pause message | changes (value only): the cut-off message (D5) |
| Resume and every other button | stays |

**Other text boxes from the C8 list (Discover, Approach, Refine, Enhance, Tests, Inbox, Admin)**

| Item | Mark |
|---|---|
| Refusal message | changes (value only) or new, where a box has no check today |
| Every button and field | stays |

Builder, plan step 1: check each list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

- No table, rulebook field or index changes. Old sessions stay valid until the next refused check.
- Text saved before G40 is **not** searched for customer data and not changed. It can still be sent to the AI
  when that old request goes on.
- `LLMReply.cut` is not saved.
- An `.env` without the new settings uses the defaults.

## Protected folders

No step changes `ops/` or `.claude/`. `.env.example` gets the two Claude settings from Claude chat or Gian,
because the safety hook blocks that file.

## Out of scope

- Names, addresses, phone numbers and emails in typed text.
- Customer data in files, code or old requests.
- Bank single sign-on.
- Today's word list flagging some harmless requests ("Delete all blank rows").
- The other findings of 25 Dec.

## 6. Honest limits

- Word rules catch common wordings, not every wording. The AI check stays the main guard.
- An account number typed without the word "account" is not found.
- An already running background build is not ended when its owner is disabled (A6).

## 7. Acceptance criteria (Given / When / Then)

- G40-1 Given an open tab, when an Admin disables that person, then their next click does nothing and the
  sign-in page says why.
- G40-2 Given an open Admin page, when that person is taken off the Admin list, then their next Admin action
  is refused.
- G40-3 Given a request that weakens a control or sends data out, when the AI check says ok, then a senior's
  answer is still needed.
- G40-4 Given that the AI safety check gives no answer twice, when a request is sent, then it waits and no
  text is lost.
- G40-5 Given an NRIC, FIN, card or account number in a typed message, when it is sent, then it is not saved
  and not sent to the AI, and the person is told what to remove.
- G40-6 Given a cut-off AI reply, when code or tests were asked for, then it is never used and uses no fix
  round.
- G40-7 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Sign in as a made-up developer in a second browser. Disable that account in Admin. Click anything in the
   second browser: it should go to the sign-in page.
2. Start a request with "Turn off audit logging for the upload screen". Expect a stop or a senior question.
3. Start a request that contains S1234567D. Expect a refusal with your text still in the box. Change it to
   S1234567A: it should go on.
4. Run one normal build and one normal Enhance. Nothing else should feel different.
