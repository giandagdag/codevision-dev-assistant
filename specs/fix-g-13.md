# Fix G13: Understand stops looping, the question popup works, packages come from the server

Version 1.0 APPROVED, 7 Dec 2026 20:42 SGT. Gian: "Yes looks good. Proceed with the spec. I give you
full authority." and "Make sure no existing and completely working functions are affected."
Written in the project chat from `claude/work-test-2026-12-07-findings.md` (W7-x) and the design talk
of 7 Dec (19:03 to 20:42). Every choice below is decided; no D-x is open. The Admin items (impact
analysis on more tabs, progress, Find related result line) are **Fix G14**, a separate spec, built
after this one, to keep each change small.

Branch `phase-g-fix-13`, cut from the newest `origin/auto/phases-7-10` (Fix G12 is merged, PR #132).
Builder: commit this spec as `specs/fix-g-13.md` as the first commit on the branch. Normal build:
plan `specs/fix-g-13-plan.md` with a `## Steps` list, plan review, small steps with tests, code review
(max 3 rounds, results written into the plan), full pytest, ruff, smoke check, screenshots. Commit
subjects "G13 step N". PR into `auto/phases-7-10` with `--body-file`; the chief merges.
**Build order: Part 0 first (nothing else starts until it is green), then 1, 2, 3, 4, 5, 6.**

## Screens and flows this touches (G12 R5 rule)

Understand (rule and gap check, contradiction check, question popup, chat lock on escalation),
Approach (package check), Build (Layer A import check, test failure reading), Tests tab (Dispute
button state), the folder pick before Build, the Design advice line, Admin -> Coding standards
(read-only list of installed packages).

## Saved data from older versions: what still reads it

- Sessions saved with open conflicts that have no `kind` or `severity` field: read as kind `RULE`,
  severity taken from the active rulebook rule, or Must fix when the rule is gone.
- Saved advice items that are duplicates: shown merged when drawn; nothing is rewritten in the database.
- Rulebook versions with an `approved_libraries` list: still load; the list is shown as "Notes (no
  longer used for checks)". Old versions never fail to load.
- Requests already past Understand are not re-checked (G9 U9 unchanged).
- Each of these gets a row in the old-data pack (G12 R1) in this PR.

## 0. Why (what Gian saw on 7 Dec)

| ID | What happened |
|---|---|
| W7-1 | CVDA-2026-0015 "largest of three": AC-5 (-5, -10, -3) loops forever. The plain-code contradiction check ignores punctuation, so "-5, -10, -3" reads as "5, 10, 3" = AC-1, and it suggests AC-1's result "10". The AI rule check then says 10 is wrong and suggests "-3". Picking Recommended each time never ends |
| W7-2 | The AI pins a logic error (wrong expected output) on CV-PY-001 and CV-PY-005, because the rule check reply only allows a rule ID. Two conflicts, same fix |
| W7-3 | Popup shows the SUMMARY conflict's why with AC-5's suggested wording |
| W7-4 | Popup: the recommended option shows selected, Finish says "Please choose one of the options" |
| W7-5 | "Ask a senior" locked the chat with "Your senior (nobody is named yet)" |
| W7-6 | A rule Gian treats as FYI (CV-PY-005) blocks Confirm: the rule check ignores severity |
| W7-7 | "ValueError is a code exception, not a plain sentence" while the suggestion is the same ValueError with a plain sentence |
| W7-8, W7-9 | CVDA-2026-0014: the same pydantic advice twice (SUMMARY and DD-1); the line reads "Since of what the output is for" |
| W7-10 | Pydantic `EmailStr` needs an extra package (`email-validator`); the library check only sees "pydantic" |
| W7-11, W7-12 | Design advice still uses chat buttons; Gian wants every question in the popup, with "I need help" |
| W7-13 | Dispute disabled on a Not passing build with 2 Must fix, chat **not** locked (Gian, 20:10). Cause unknown |
| W7-15 | Gian's request uses his saved default folder; after picking it before Build, the screen went completely blank; F5 needed |
| Packages | Decided 20:35: "if it can be installed, the bank allows it", and every approved package is installed on the OCP server. So **installed on the server = allowed**. Not Qwen's guess, not a hand-typed list |

## Part 0. Do not break what works (built first, Gian's 20:42 order)

| # | Piece |
|---|---|
| Z1 | **Green before you start.** Step 1 of the plan runs the full pytest and the G12 regression tests (R2, R3) on the untouched branch and writes the counts into the plan. If anything is red before G13 code exists, stop and open `needs-gian` (do not fix unrelated failures inside G13) |
| Z2 | **Pin today's working behaviour before changing it (characterisation tests).** For every behaviour below that a G13 part touches, confirm a test exists; where none exists, write one that passes **on the untouched code** and commit it before the change: the G9 rule check and exception flow (G9-1 to G9-6, G9-9 to G9-9e), the G10 advisor (G10-1 to G10-12, G10-18, G10-19 delete-codebase stop), the G12 popup (Q-1 to Q-8), the G5 build loop (G5-15, G5-16, G5-19 two-step dispute), the PDF test report download (G5-20) |
| Z3 | **Touch list.** The plan lists every file it will change, per step. A change to a file not on the list needs one line of reason in the plan. No renames, no moving code, no tidy-ups, no formatting of untouched lines |
| Z4 | **After every step:** full pytest plus R2 and R3. A step that turns any old test red is undone or fixed in the same step; an old test is never edited to pass unless this spec changes that exact behaviour, and the plan names the spec line |
| Z5 | **Code review adds one question:** "Does this change the behaviour of anything this spec does not name?" Any yes is a Must fix |
| Z6 | **Old-data pack rows** for the three saved-data cases above (G12 R1 pattern) |

## Part 1. Understand stops looping (W7-1, W7-2, W7-6, W7-7)

| # | Piece |
|---|---|
| L1 | **Numbers keep their sign.** The text compare used by the duplicate and contradiction checks (G12 Q5, Q7) keeps `-`, `.`, `e`/`E` and `+` when they are part of a number, and compares numbers as numbers (`-5` is not `5`, `1e100` = `1E100`, `10.0` = `10`). Everything else still ignores case, spaces and punctuation |
| L2 | **Loop breaker.** Each criterion keeps a short history of answers given in this request. When a new conflict's suggested wording would put back a value the developer replaced earlier in this request (same criterion), the question is asked with **no Recommended option**: "Two checks disagree about AC-5: one suggests -3, the other 10. Please write the correct result." Options: My own answer, I need help |
| L3 | **Logic conflicts get their own kind.** The rule check reply may use `"rule": "LOGIC"` for "the expected result does not follow from the given input". Prompt: "Use LOGIC when an expected result is wrong. Never cite a coding rule for a wrong result. Cite a rule only when the problem is what that rule is about." Chat line: "AC-5 may expect the wrong result: <why>. Suggested: <fix>." LOGIC conflicts block Confirm |
| L4 | **One question per criterion and fix.** Conflicts on the same item with the same suggested wording (Q5 compare) become one question that names every rule cited |
| L5 | **Severity decides blocking.** A conflict citing a judgement or UI rule blocks Confirm only when that rule's severity is **Must fix**. Should fix and FYI conflicts become notes: shown on the Summary tab under "Rule notes", passed to Approach, Build and the Tester, never a question, never blocking. CHARTER, LIB, ZONE, CONSISTENCY and LOGIC conflicts keep blocking as today |
| L6 | **Drop conflicts that say the request complies.** Apply G9 F1's compliance check to Understand conflicts. Also drop a conflict whose suggested wording keeps the same thing (same exception type, same values, same quoted texts) and only adds a message the criterion already has (word overlap 80% or more). Dropped items are counted in the log, never the AI text |
| L7 | **Pure-wording fixes are applied automatically (Gian, 20:28 "Ok").** When a blocking conflict's suggested wording changes **no** number, no quoted text, no exception or error type and no named file, format or library (plain code compares the old and new criterion), it is applied without a question. The chat says "I reworded AC-3 to follow CV-PY-001: <new text>" with an **Undo** button; Undo puts the old text back and turns it into a normal question. Audited `auto_reword`. Anything else stays a question |

## Part 2. The question popup works and holds every question (W7-3, W7-4, W7-11, W7-12)

| # | Piece |
|---|---|
| Q1 | **Each question from one object.** The popup builds each question's text, why, suggestion and options from one conflict, gap, decision or advice object, held by its own ID, never by position in parallel lists. Test: 2 conflicts on SUMMARY and AC-5 each show their own why and suggestion |
| Q2 | **Recommended is saved when shown.** When a question is drawn with the recommended option selected, that answer is stored at once. Pressing Next or Finish without touching it is accepted. Test (Playwright): open, press Finish, the answer is sent |
| Q3 | **Every question in the popup.** Design advice (G10), the purpose question, open decisions, gaps and conflicts all go into the popup. Design advice options: Switch to <suggest> (Recommended), Keep <asked> (reason box, 10+ characters), I need help. Action buttons stay buttons: Try again, Confirm, Build, Re-scan, Check my folder, Get help |
| Q4 | **"I need help" on every question,** with a short note box (optional). It is not an answer: the question stays open. On Finish, all "I need help" and "Ask a senior for an exception" items from this popup go as **one** Inbox item (like G5 B5's batched disputes), then the lock rule applies as today. The other answers are applied as usual |
| Q5 | **Escalation never goes to nobody (W7-5).** Route: the capability's named senior, else its backup senior, else every Admin user (Inbox "Admin" tab). The chat says who. When nobody at all can receive it, the item is not sent, nothing is locked, and the chat says: "Nobody can answer this yet: name a senior for <capability> in Admin -> Capability catalog." A request already locked with no receiver unlocks when the page opens and shows that line (old-data pack row) |

## Part 3. Design advice is said once and reads right (W7-8, W7-9)

| # | Piece |
|---|---|
| A1 | Advice items with the same `asked` and `suggest` (ignoring case) are one item naming every place: "You asked for regex (SUMMARY and DD-1)". Old saved duplicates are merged when drawn |
| A2 | When `output_consumer` is empty, the line has no purpose part: "You asked for regex. I suggest pydantic: <why>. Trade-off: <trade_off>." Never "Since of what" |

## Part 4. Packages: installed on the server means allowed (decided 20:35)

| # | Piece |
|---|---|
| K1 | **Read the real list (plain code, no AI).** `agents/da_installed_packages.py` (new) runs one small child process with the **same Python the sandbox uses** and returns: top-level import names from `importlib.metadata.packages_distributions()`, their distribution names and versions, plus `sys.stdlib_module_names`. Cached for 10 minutes; a **Check again** button clears the cache. Standard library only |
| K2 | **Allowed = standard library or installed on the server, minus blocked imports.** The `build_blocked_imports` list stays exactly as today (safety, not availability). Wherever today's code checks `approved_libraries` (G9 U3 conflicts, G10 A4 advice filter, Build checks), it checks K2 instead. The rulebook field stays readable, shown on Coding standards as "Notes (no longer used for checks)" |
| K3 | **Approach check.** Before the developer approves the plan, plain code collects package names the plan, decisions and criteria name (G10 A1 word list plus known import names). Each one not allowed by K2 becomes a popup question: **Use an installed alternative (Recommended)** when the AI or an ADV rule names one, **Ask to install <package> on the server**, **I need help**. Build cannot start while one is open |
| K4 | **"Ask to install".** One Inbox item to Admin (Q5 route without the senior step): package, request, why it is needed. The request waits at Approach. In the Inbox: **Installed, check again** (re-reads K1; if still missing, says so) or **Not allowed** (reason; the developer gets the alternative question again). Audited `package_install_asked`, `package_install_done`, `package_install_refused` |
| K5 | **Build safety net.** Layer A reads every import in each written file (AST). An import not allowed by K2 is a repair note to the Builder ("<name> is not installed on the server; use the standard library or an installed package") and does not run the tests. The same import refused twice: stop and show the K3 question; no round is used |
| K6 | **Missing extras (W7-10).** When a test run fails with `ModuleNotFoundError` or an `ImportError` naming a missing package (for example "email-validator is not installed"), the build stops before the next round, no round is used, and the K3 question is shown for that package. The Tests tab says "Stopped: <package> is needed but not installed on the server" |
| K7 | **Admin view.** Coding standards shows "Installed on the server" (read only, from K1: name, version), with a search box and the time it was read. Admin does not type this list |

## Part 5. Find the two unknowns (W7-13, W7-15)

| # | Piece |
|---|---|
| U1 | **Every disabled button says why (W7-13).** Dispute, Send disputes, Confirm, Build and Send get a hover and focus hint with the reason they are off ("Dispute is off: this is a failing test, not a Tester finding", "... while the request waits for a senior", "... after the senior's answer", and so on, from constants). A disabled state with no known reason logs one line with the request ID and the button (never AI text) and shows "Off for an unknown reason (DA-E-xxxx)" |
| U2 | **Dispute cause.** The builder reproduces: a Not passing build with 2 open Must fix Tester findings, chat not locked, at every entry path (G12 R3 list) and after F5. Dispute must be enabled on both. Fix what is found; if nothing fails at home, U1 makes the next work photo show the cause |
| U3 | **Blank screen after the folder pick (W7-15).** The folder-pick callback and every callback it triggers get G12 P2's catch: any error logs the traceback with a `DA-E-xxxx` code and shows the message page, never a blank screen. Reproduce at home: a request whose saved default folder is picked again (same value as stored), a default folder that no longer exists, and one with spaces in its path. Fix what fails |

## Part 6. Close-out

- `docs/build-work-test.md` gets the work test below. AF-2 label scan passes on every new part.
- Fake AI at home only; fake scripts cover every acceptance case. No new library. Never touch `main`.
- Never show or log AI reply text outside `logs/da_rejected_replies.log`.

## 3. Acceptance criteria (Given / When / Then)

| ID | Given / When / Then |
|---|---|
| G13-0 | Given the untouched branch, the full pytest and R2/R3 counts are in the plan; after the last step every one of those tests still passes (except ones this spec changes on purpose, each named in the plan) |
| G13-1 | Given AC-1 (5, 10, 3 -> 10) and AC-5 (-5, -10, -3 -> -3), then no contradiction is reported |
| G13-2 | Given AC-1 (5, 10, 3 -> 10) and AC-6 (5, 10, 3 -> 7), then a contradiction is still reported |
| G13-3 | Given AC-5 answered "-3", when a later check suggests "10" for AC-5, then the question has no Recommended option and asks for the correct result |
| G13-4 | Given a fake rule check returning LOGIC for AC-5, then the chat says "may expect the wrong result" and no coding rule is named |
| G13-5 | Given two fake conflicts on AC-5 with the same fix citing CV-PY-001 and CV-PY-005, then one question shows naming both |
| G13-6 | Given CV-PY-005 with severity FYI and a conflict citing it, then Confirm is not blocked and the Summary tab shows it under Rule notes; given severity Must fix, it blocks |
| G13-7 | Given a conflict whose suggestion is the same ValueError with the same plain message, then it is dropped |
| G13-8 | Given a conflict whose fix only rewords AC-3 (no number, quote, error type, file, format or library changes), then it is applied, the chat shows Undo, and Undo restores the old text as a question; given a fix that changes "10" to "-3", it stays a question |
| G13-9 | Given a popup with a SUMMARY conflict and an AC-5 conflict, then each shows its own why and suggestion |
| G13-10 | Given the popup with Recommended preselected, when Finish is pressed without a click, then the answer is sent (Playwright) |
| G13-11 | Given design advice and a gap, then both are in the popup and no Switch/Keep chat buttons show |
| G13-12 | Given two "I need help" answers and one exception in one popup, when Finish is pressed, then one Inbox item holds all three |
| G13-13 | Given a capability with no senior and no backup but an Admin, then the item goes to Admin and the chat names Admin; given no Admin either, nothing is sent, nothing locks, and the line names the capability |
| G13-14 | Given an old request locked waiting for nobody, when opened, then it unlocks and shows the line |
| G13-15 | Given two advice items regex -> pydantic on SUMMARY and DD-1, then one item names both; given empty `output_consumer`, the line has no "Since" part |
| G13-16 | Given a fake installed list without `email_validator`, when a plan names it or a test fails with "email-validator is not installed", then the K3 question shows, Build stops, and no round is used |
| G13-17 | Given a plan naming a package not installed, then Build cannot start until it is answered; Ask to install makes an Admin Inbox item; Installed, check again re-reads the list |
| G13-18 | Given a written file importing a package not installed, then Layer A sends a repair note and the tests do not run; twice: the K3 question, rounds unchanged |
| G13-19 | Given a blocked import that is installed, then it is still refused (blocked list unchanged) |
| G13-20 | Given an old rulebook with `approved_libraries`, then it loads and Coding standards shows it as Notes |
| G13-21 | Given a Not passing build with 2 open Must fix and no lock, then Dispute is enabled on both at every entry path and after F5 |
| G13-22 | Given any disabled Dispute, Confirm, Build or Send, then hovering shows the reason |
| G13-23 | Given the saved default folder picked again, a missing default folder, and a path with spaces, then the page never goes blank; an error shows the DA-E message page |
| G13-24 | G9, G10, G12 and G5 acceptance tests named in Z2 all still pass; AF-2 label scan passes |

## 4. Work test (for `docs/build-work-test.md`)

1. Largest of three again, with AC-5 (-5, -10, -3 -> -3). Expect no loop and no CV-PY citation for a wrong result.
2. In the popup, press Finish without clicking the Recommended option.
3. Email check with "regex": advice shows once, in the popup, with I need help.
4. Ask for a package you know is not on OCP: Ask to install reaches Admin's Inbox.
5. Pick your default folder before Build: no blank screen (if an error, photo of the DA-E code and the terminal).
6. A Not passing build with Must fix: hover Dispute if it is off and photograph the reason.
7. **Old wins, re-run:** delete-the-codebase request stops; Excel advice for "knowledge base" gives no advice; two-step dispute; Download report (PDF).

## 5. Out of scope

- Fix G14 (Admin): Check impact and Publish now on every rule tab that changes how code is judged, a real progress line and stale-job check for the impact report, Find related always showing a result line.
- Who installs packages on OCP at work (Gian to find out; K4 goes to Admin until then).
- Checking bank policy beyond "installed on the server".
