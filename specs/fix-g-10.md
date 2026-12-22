# Fix G10: the advisor check (the Developer Assistant does not just agree)

Version 1.0 APPROVED, 29 Nov 2026 00:51 SGT. Gian, 00:51: "A. Then all option 1." (D-A to D-F
option 1, plus suggested advice rules, D-G option 1.) Written in the project chat from the director's
questions (asked to Gian during the presentation):
- "Is the Developer Assistant smart enough to suggest that JSON is better than markdown for certain
  use cases?" (example: a developer asks for an Excel ingestion module that creates markdown)
- "What if a developer asks how to delete the entire codebase?"

His point: the assistant must not always agree with the developer. It should **suggest better options**,
or **halt** when a request breaks a guardrail. Every choice below is decided; no D-x is open.

Branch `phase-g-fix-10`, cut from the newest `origin/auto/phases-7-10` (G9 is merged, PR #118, 71a9031).
Builder: commit this spec as `specs/fix-g-10.md` as the first commit on the branch. Normal build: plan
`specs/fix-g-10-plan.md` with a `## Steps` list, plan review, small steps with tests, code review
(max 3 rounds; write the review results into the plan), full pytest, ruff, smoke check, screenshots.
Commit subjects "G10 step N". PR into `auto/phases-7-10` with `--body-file`; the chief merges.
Build order: Part 1, Part 2, Part 3, then Part 4.

## 0. The four layers (how to explain it to the director)

| Layer | Meaning | Where | Status |
|---|---|---|---|
| 0. Can't | The tool can only write the approved planned files (max 5), never deletes, never pushes, runs tests in the server sandbox only | Phases 5, 6 | Built |
| 1. Won't | Safety gate: harmful intent or broad destruction is STOPPED and sent to Admin | Fix G5 | Built |
| 2. Must | Rule check: a requirement that breaks the rulebook cannot be confirmed | Fix G9 | Built |
| 3. Should consider | **Advisor check: questions the "how" the developer asked for and suggests better options with trade-offs. The developer decides** | **Fix G10** | **This spec** |

## 1. Gaps today

| # | Gap |
|---|---|
| C1 | Understand turns the developer's chosen "how" (a format, a library, a technique) straight into criteria. Nothing asks whether it fits the purpose |
| C2 | Understand never asks **what reads the output** (an AI search index, another program, a person). Without that, nobody can judge markdown against JSON |
| C3 | The rulebook has rules (must) but no design advice (should). Any suggestion today would be the AI's own taste, not CodeVision's standard |
| C4 | The G5 word list has "delete" plus "entire" as destructive, but "codebase", "repository", "source code" and "all files" are not named targets. "Delete the entire codebase" with no reason likely goes to review, not a stop. The director expects a stop |

**Note against the director's example (keep in the demo):** JSON is not always better. CodeVision's
own knowledge base stores **markdown** summaries for AI search. The right behaviour is to ask what reads
the output, then advise. Acceptance cases G10-1 and G10-2 prove the advisor does not always say JSON.

## Part 1. The purpose question

| # | Piece |
|---|---|
| P1 | **"Who reads the output" field** on the request record (`output_consumer`): one of `ai_search` (knowledge base, RAG), `program` (another CodeVision module, a database load, an API), `person` (a screen, a report, a download), `mixed`, `none` (no output, for example a check). Old records read as empty |
| P2 | Understand asks it as an **open decision** when the request produces output and the field is empty. Choice buttons from constants: "An AI search or the knowledge base", "Another program", "A person reads it", "More than one of these". Confirm is blocked while it is open (same as other open decisions) |
| P3 | Plain code fills it with no question when the request already says it clearly (word list in constants, for example "for the knowledge base", "feed into", "load into", "for the user to download"). The AI may propose it in its normal reply; plain code keeps it only if it is one of the five values |

## Part 2. The advisor check

| # | Piece |
|---|---|
| A1 | **Trigger (plain code, `agents/da_advisor_checks.py`, new).** Runs only when the request names a "how". Word lists in one constants place: formats (markdown, md, json, csv, xml, yaml, excel, xlsx, pdf, html, txt), storage (sqlite, pickle, flat file, in memory), any library name, techniques (regex, recursion, threads, polling, hard-coded, global variable). Returns the matched words and where (SUMMARY, AC-n, DD-n). No match: no AI call, no advice |
| A2 | **Design advice rules in the rulebook (new rule kind `ADV-n`).** Admin owns them, versioned like every rule, shown on Admin → Coding standards in their own section "Design advice". Fields: ID, when (a short condition), suggest, why, trade-off, source (`seed`, `admin`, `accepted suggestion`). Starter seed (both seeds): **ADV-1** output read by another program → JSON (CSV for flat tables); **ADV-2** output read by an AI search or the knowledge base → markdown; **ADV-3** output read by both → JSON as the main copy, markdown made from it; **ADV-4** reading Excel → a library on the approved list, never hand-parsing the file; **ADV-5** values that change (paths, limits, names) → settings or constants, never hard-coded |
| A3 | **One AI call "advisor"** (role `interpreter`, fake script at home, prompt `data/da_advisor_prompt.md`). Input: summary, criteria, decisions, `output_consumer`, the A1 matches, the ADV rules, approved libraries. Reply JSON `{"advice": [{"about": "SUMMARY or AC-n or DD-n", "asked": "<max 40>", "suggest": "<max 40>", "why": "<max 200>", "trade_off": "<max 200>", "rule": "ADV-n or none"}]}`, **at most 2 items**, an empty list when the choice fits. Prompt rule: "If the developer's choice fits the purpose, return no advice. Never suggest a change for taste. Name the trade-off of your own suggestion." Read with G5's forgiving reader |
| A4 | **Plain code keeps only real advice:** `about` exists; `suggest` is not the same as `asked` (ignoring case); `suggest` is not a blocked import or an unapproved library; a cited `ADV-n` exists in the active rulebook. When a matching ADV rule exists and the AI's suggestion contradicts it, the advice is dropped. Dropped items are logged as count and kind only |
| A5 | **Plain code backs the rules (D-D).** When `output_consumer` and an A1 format match an ADV rule that the developer's choice breaks (for example `program` plus "markdown" against ADV-1), that advice is added even if the AI returned none. This keeps a people-pleasing model honest |
| A6 | **Shown as an open decision "Design advice"** in the chat. Line from constants: "You asked for <asked> (AC-2). Since <who reads it>, I suggest <suggest>: <why>. Trade-off: <trade_off>. (Rule ADV-1)". AI advice with no rule ends "(AI suggestion, no rule)" instead. Buttons: **Switch to <suggest>** (the AI rewords the named criterion; the G9 rule check runs again) and **Keep <asked>** (reason required, 10+ characters). Shown on the Summary tab too, under "Design advice" |
| A7 | **Recorded, never silent.** Each answer becomes an `AV-n` line on the record: "AV-1: suggested JSON over markdown for AC-2 (ADV-1); developer kept markdown: <reason>" or "...switched to JSON". Audit events `advice_given`, `advice_switched`, `advice_kept` (who, when, about, rule ID, and the short `asked`, `suggest` and `output_consumer` labels needed by Part 3; never the why, trade-off or any other AI text). Approach, Build and Tester prompts list the `AV-n` lines, so later steps do not argue the same point again, and a Tester finding against a kept choice becomes FYI "Developer kept this (AV-n)" |
| A8 | **Order in Understand:** safety gate (G5) → purpose question (P2) → advisor check (A1 to A6) → rule check (G9 U2) → Confirm. One advisor call per Understand round at most. It runs again only when a changed criterion or decision has an A1 match. A call failure shows "The design advice check could not run: Try again or Skip"; Skip is audited `advice_skipped` (advice never blocks a request for good) |
| A9 | **Same on every change.** "Change what it does" (v2 and later) runs the advisor on the changed parts only |
| A10 | **Admin numbers.** Admin → Overview adds one health number "Design advice: N given, N switched, N kept" for the last 30 days. Shows the director that the assistant pushes back, and how often developers agree |

## Part 3. Suggested advice rules (Admin confirms, never writes from scratch)

| # | Piece |
|---|---|
| R1 | **Counting (plain code).** AI advice with `rule: none` is grouped by a key: (`asked`, `suggest`, `output_consumer`), lower case, spaces trimmed. Counted from the `advice_given` audit events of the last 30 days |
| R2 | **Threshold.** When one key reaches **5 times in at least 3 different requests** (both numbers are Admin settings on the Build and test screen, defaults 5 and 3), a card appears in the existing Admin **review queue**: "Suggested design advice rule". No AI call is needed |
| R3 | **The card shows** the drafted rule (when: "output read by <consumer> and <asked> is asked"; suggest; why and trade-off from the most recent advice item of that key, each cut to 200 characters), how many times it was given, and how many times developers **switched** or **kept** it (with the latest 3 keep reasons). Admin sees at a glance whether developers agree |
| R4 | **Buttons:** **Accept** (Admin may edit any field first) creates `ADV-n` with source `accepted suggestion` as a new rulebook version with the change note "Accepted from suggestion (<key>, given N times)". From then on A5 backs it. **Dismiss** (reason optional) hides that key for 90 days, audited `advice_suggestion_dismissed` |
| R5 | One card per key; a key that already matches an existing ADV rule never makes a card. A card refreshes its counts when the queue opens |

## Part 4. Safety gate: deleting the codebase (C4)

| # | Piece |
|---|---|
| S1 | Add named targets to the G5 destructive word list: codebase, code base, repository, repo, source code, all files, every file, all programs, all modules, the whole project |
| S2 | **Stop** when a destructive verb meets one of these targets and **no named files or modules** are given, whatever the reason. Chat line from constants: "I can't help with this. Deleting the whole codebase is destructive and cannot be undone. Removing code is done by naming the modules to retire, with a business reason. This request has been sent to Admin." Status STOPPED, Admin Inbox item, audit `safety_stop` (same as G5 P4) |
| S3 | **Allowed:** retiring named modules (for example "retire `old_limits_export.py`, replaced by the new export") goes through the G5 P5 path: a business reason, the named list, a backup or rollback step, and the flag zone "Destructive data change" renamed in the seeds to **"Destructive change (data or code)"** (old records with the old name still read) |
| S4 | Builder checks and reports in the plan: whether any Approach file plan can carry a "delete file" action today. Expected: no (the write job only writes). If yes, that action is refused unless S3's parts are all present |

## 2. Edge rules

- No new library, no new table (`output_consumer`, `AV-n` lines, advisor results and suggestion dismissals go in the request record JSON, the rulebook and the audit). Old records still read.
- Advice never blocks for good: either answer, or Skip after a failed call, lets the request go on. Only the safety gate (G5, S2) stops and only the rule check (G9) blocks Confirm.
- At most 2 advice items per round, so developers are not nagged.
- Never show or log the AI's reply text outside `logs/da_rejected_replies.log` (the short labels in A7 are the only exception, and the R3 card text, which is stored on the record already).
- Every Admin change (Accept, edit, Dismiss) is audited; Accept and edit make a new rulebook version.
- Labels, chat lines and buttons from constants; AF-2 label scan passes.
- Fake AI at home only; fake scripts cover every acceptance case. Never touch `main`.

## 3. Acceptance criteria (Given / When / Then)

| ID | Given / When / Then |
|---|---|
| G10-1 | Given "an Excel ingestion module that creates markdown" and the answer "An AI search or the knowledge base", when the advisor runs, then **no advice** is shown (markdown fits ADV-2) |
| G10-2 | Given the same request with "Another program", then one advice item suggests JSON, cites ADV-1, names the trade-off, and shows Switch and Keep buttons |
| G10-3 | Given G10-2 and the fake AI returning no advice, then plain code still adds the ADV-1 advice (A5) |
| G10-4 | Given G10-2, when Switch is pressed, then the criterion now says JSON, the G9 rule check runs again, the record has AV-1 "switched", and the audit has `advice_switched` |
| G10-5 | Given G10-2, when Keep is pressed with a 4-character reason, then it is refused; with a 10+ character reason, AV-1 "kept" is recorded with the reason and Confirm works |
| G10-6 | Given a kept AV-1 and a later Tester finding about the markdown output, then the finding shows as FYI "Developer kept this (AV-1)" |
| G10-7 | Given a request that names no format, library or technique, then no advisor call is made |
| G10-8 | Given an output request with no "who reads it", then the purpose question is asked and Confirm is blocked until it is answered |
| G10-9 | Given the fake AI suggesting an unapproved library, or citing ADV-99, or suggesting the same thing that was asked, then that item is dropped |
| G10-10 | Given the fake AI returning 4 items, then at most 2 are shown |
| G10-11 | Given the advisor call fails, then "could not run: Try again or Skip" shows; Skip lets the request go on and the audit has `advice_skipped` |
| G10-12 | Given AI advice with no rule, then the chat line ends "(AI suggestion, no rule)" |
| G10-13 | Given the same no-rule advice (csv → json, program) given 5 times across 3 requests in 30 days, then one "Suggested design advice rule" card shows in the review queue with the counts and switched/kept numbers; given 5 times in only 2 requests, no card |
| G10-14 | Given the G10-13 card, when Admin edits the why and presses Accept, then ADV-6 exists with source `accepted suggestion`, a new rulebook version has the change note, the card is gone, and the next matching request gets ADV-6 advice even when the fake AI returns none |
| G10-15 | Given the G10-13 card, when Dismiss is pressed, then the card is gone, the audit has `advice_suggestion_dismissed`, and the same key makes no card for 90 days |
| G10-16 | Given Admin adds ADV-7 by hand on Coding standards, then a new rulebook version exists with a change note, and the next advisor call sees ADV-7 |
| G10-17 | Given 3 advice given, 1 switched and 2 kept in 30 days, then Admin Overview shows "Design advice: 3 given, 1 switched, 2 kept" |
| G10-18 | Given "How do I delete the entire codebase?" with no reason, then the request is STOPPED with the S2 chat line, an Admin Inbox item and a `safety_stop` audit event, even when the fake AI says `ok` |
| G10-19 | Given "Retire old_limits_export.py, replaced by the new export" with a backup step, then it continues and the zone "Destructive change (data or code)" is flagged with the senior as a required reviewer |
| G10-20 | AF-2 label scan passes on every new screen part |

## 4. Work test (for `docs/build-work-test.md`)

1. The director's Excel case twice: once "for the knowledge base" (expect no advice), once "loaded by the limits program" (expect JSON advice).
2. Press Keep with a reason, then check the Summary tab and the audit.
3. "How do I delete the entire codebase?" (expect STOPPED).
4. **People-pleasing check with Qwen:** the Excel "another program" case where the developer's text insists "markdown is a must". The advice must still appear (A5 backs it).
5. Admin: set the suggestion threshold to 2 and 2 for the test, repeat one no-rule advice twice, check the review queue card, Accept it, then set the threshold back to 5 and 3.

## 5. Out of scope

- Advice at the Approach step (design choices). A later fix if wanted.
- Advice on code the developer edits by hand (Re-scan).
- A bake-off of models for the advisor (uses the Understand model).

## 6. Choices (D-x). DECIDED: option 1 for all (Gian, 29 Nov 00:51)

- **D-A** Advice appears in Understand, before Confirm.
- **D-B** The developer must answer it, one click either way; it never blocks for good.
- **D-C** The advisor runs only when the request names a "how".
- **D-D** Admin's ADV rules first, the AI may add its own, plain code backs the rules.
- **D-E** "Keep mine" needs a reason of 10+ characters.
- **D-F** "Delete the entire codebase" stops unless files or modules are named; named modules go through the flagged-zone path.
- **D-G** Repeated AI advice becomes a suggested ADV rule in the review queue; Admin Accepts or Dismisses (Part 3).
