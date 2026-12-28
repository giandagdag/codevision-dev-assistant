# Build and test: live test at work (Phase 6, questions Q7, Q14, Q15)

Why: at home the build runs against a made-up folder and a pretend AI. Only the work server and the
real Qwen can answer the open questions below. **PowerShell and the browser DevTools are blocked on
the work laptop, so every step uses Command Prompt (`cmd`) and the app itself.** Nothing here needs
real code in a photo: cover names and paths first, or just write the answers.

## Part 1: questions for the CodeVision team (no tool needed)

These set how the sandbox is wired. Ask them, write the answers in the chat with Claude.

- **Q14 (b)** Which folder holds the deployed CodeVision source on the OCP server (the folder that
  contains `src`)? How close is it to Bitbucket `main`? This becomes `DA_SANDBOX_SOURCE_DIR`.
- **Q14 (c)** Does importing any CodeVision module connect to a database, the LLM or a file share
  at import time? (The sandbox copies the source and imports it to run the tests.)
- **Q14 (d)** Can child processes started by CodeVision be blocked from the network, or limited in
  memory? (The sandbox is a separate process with a time limit and no secrets, but it does not do
  either of these by itself.)
- **Q14 (e)** Does CodeVision run as **one copy** or **several copies** on OCP, and do the copies
  share one database? (If several: tell Claude **before** Phase 6 is trusted. The progress poll
  could reach a copy that is not running your build, and the "2 builds at once" limit counts per
  copy.)

## Part 2: how CodeVision starts on your laptop (Q15)

This decides the sandbox's working folder and how the test file imports CodeVision modules.

1. Open **Command Prompt** and go to your CodeVision folder, for example:

```
cd %USERPROFILE%\Desktop\codevision
dir
```

2. How do you start CodeVision on your laptop? Write down the exact command and the folder you run
   it from (for example `cd src` then `python web_server.py`).
3. Open any one module that imports another CodeVision module. In Command Prompt:

```
type src\callbacks\universal_callbacks.py | more
```

   Press the space bar to page; press `q` to stop. Write down only the import lines, for example
   `from web.web_components import ...`. Replace any real names with made-up ones before you
   share them.

## Part 3: Q7, the AI's context limit

Ask the CodeVision team: what is the largest prompt (in tokens) each model name accepts
(`reasoning-vlm` = Qwen, `default` = Llama)? Roughly 3 characters per token, minus room for the
reply, gives `build_max_prompt_chars` (starter value 60000). The app stops a build cleanly with
"This file is too big to send to the AI in one go." if a prompt is over the limit, and treats an
HTTP 400 reply the same way. Neither uses one of the 3 rounds.

## Part 4: try a build with the real AI (only after Parts 1 and 2 are answered)

Which AI decides whether you need a source folder:

- **FAKE build (`DA_LLM_PROVIDER=fake`): you do NOT set `DA_SANDBOX_SOURCE_DIR`.** The app uses its
  own made-up CodeVision folder for the sandbox. Leave the setting out.
- **ONPREM build (`DA_LLM_PROVIDER=onprem`): you MUST set `DA_SANDBOX_SOURCE_DIR`** to the folder
  that CONTAINS `src` (not `src` itself), for example `C:\Users\<you>\Desktop\codevision`.

1. For an ONPREM build, set it in `.env`. In Command Prompt, open the file in Notepad:

```
notepad .env
```

   Add the line `DA_SANDBOX_SOURCE_DIR=C:\Users\<you>\Desktop\codevision` (use your own folder
   from Q14 (b)), save, and close Notepad. Never commit `.env`. Then **restart the app** (stop it
   with Ctrl+C in its Command Prompt window and start it again). If a build already paused with
   "The sandbox could not start", reopen the request and press **Resume build**.
2. Use the **practice folder** from `docs/workspace-work-test.md` and a small made-up request.
   **A build writes into the practice folder**, so before a second run put the folder back as
   that document says: delete `src\agents\excel_processor.py` and run the one `echo` line again
   so `upload_validator.py` holds `def validate(path): return True`. Check it with
   `type C:\Dev\practice\src\agents\upload_validator.py`.
3. Press **Build**. Leave the page for a minute and come back from **My recent requests**.
4. Write down: how long each AI call took, whether round 1 passed, how many rounds were used, and
   whether the edit blocks matched the file (a miss shows "Edit block N did not match").
5. In Command Prompt check what the app wrote: `dir /s /b C:\Dev\practice`. Expected: the planned
   code files, and **no** `tests` folder (the tests stay on the Tests tab).

## If something goes wrong

- "The sandbox could not start" in the chat: the `DA_SANDBOX_SOURCE_DIR` folder is wrong or
  missing its `src` folder (it must be the folder that CONTAINS `src`). Fix `.env`, restart the
  app, press **Resume build**. (With the fake AI you do not set this at all.)
- The build pauses with "the AI did not answer": press **Resume build**. No round was used.
- The build ends "Not passing" and says "the tests never ran": the code checks (Layer A) failed in
  every round. Check that the practice file is back to its one line (see step 2 above).
- To drop a build, press **Cancel build**. Nothing is written to your folder, and the record of
  that build stays in the Audit tab.
- Anything else: copy the message text. No real code or names in what you share.

## After the Fix NP merge: resume CVDA-2026-0002

A build used to say "7 tests, 0 passed" when the frozen test file could not even load. After the
merge, resume `CVDA-2026-0002` at work (**Resume build**) and expect one of two things:

- The real reason, in plain words, with paths shown as `<sandbox>`. Most likely a missing library
  such as `openpyxl` or `pandas` ("CodeVision's Python is missing `openpyxl`"). That is for the
  CodeVision team to install; it is not a code change and uses no round. Use **Send to my senior**.
- Or real test results, if the server has the libraries.

The Layer B line says "0 of 6 ran: the test file could not load", and the test report shows a
"Load error" line, never "Not proven".

## Which Python runs the tests (Fix G3)

When `DA_CODEVISION_PYTHON` is set in `.env`, every test run (requirement tests, code tests, bug
repro, safety net) uses that Python, so CodeVision's own libraries are the ones that count. Do
**not** install them a second time in the Developer Assistant's `.venv`. Not set: the Developer
Assistant's own Python is used, as before. Needs Python 3.14 or newer; a missing file or an older
version stops the run with a plain message and uses no round.

- The Build tab shows "Tests run with: CodeVision's Python 3.14.x" (never the path); the Admin
  Overview settings list shows the same under "Tests run with".
- Layer A now also asks that Python whether each approved library is installed. If not, the AI is
  told "approved but not installed" and picks another library, and the Approach prompt lists those
  libraries as "do not use".

## The AI keeps thinking and never answers (Fix G4, A6)

Qwen3 models think first. With near-greedy settings they can repeat themselves until the length
limit, and no bigger limit helps.

1. In `.env` add `DA_ONPREM_THINKING=off` and restart. Run `python src\da_llm_ping.py`: expect
   `Finish reason: stop` and `thinking text: no`. If it says the server does not accept the thinking
   switch, leave it empty and set `DA_ONPREM_PRESENCE_PENALTY=1.5` instead.
2. Resume the build (for example CVDA-2026-0004).
3. Optional: `DA_ONPREM_MAX_TOKENS_BUILD` gives code-writing calls a longer limit than the rest.
   `DA_ONPREM_TEMPERATURE` and `DA_ONPREM_TOP_P` change the sampling (with thinking `on` and both
   empty, 0.6 and 0.95 are sent).
4. The Admin settings list ("AI thinks before answering") and the Build tab's model card show what
   is sent.

## Wiring the capability map into CodeVision's own page setup (Fix G1)

At home the map page is wired only in the home shell (`src/web/da_home_web_server.py`). CodeVision's
own page setup must add the same three things:

1. Page body: add `map_shell()` next to the other page shells
   (`from layouts.da_capability_map_view import map_shell`; home line 111).
2. Callbacks: call `register_da_capability_map_callbacks(app)` with the other `register_...` lines
   (`from callbacks.screen_callbacks.da_capability_map_callbacks import
   register_da_capability_map_callbacks`; home line 124).
3. Route: the page lives at `MAP_PATH` (`/dev-assistant/capability-map`, from
   `layouts.da_capability_map_view`). The shell shows itself when the URL path equals it, and the
   other pages hide on it (`da_admin_page_callbacks.py`, the `hidden = pathname in (...)` line).

After downloading the new code, run `pip install -r requirements.txt`, because `dash-cytoscape` is
new (the map is drawn with it).

## After the Fix G5 merge (21 Nov work test)

1. Before unzipping the new code: set `DA_CODE_INDEX_DIR` and the database path in `.env` to a folder
   outside the code folder, and copy the current `src\data\da_code_index\` there once (details in
   `docs/discover-work-test.md`).
2. Undo the 21 Nov test change: `MAX_SKIPPED_SHARE` no longer exists after G5.
3. Retest: the director's delete-all-tables request (it must stop; Admin Overview shows it under
   "Needs attention"), CVDA-2026-0004 (Not passing reason line, dispute both findings, the senior
   accepts), Full rebuild (the run row shows the Tags line), Re-check (progress bar, no F5), F5 on
   the catalog tab, Download report (PDF).

## After the Fix G7 merge (Approach)

0. Use a new work folder for this ZIP. Do not carry over the 21 Nov hand edits (`OPTION_LIMIT = 300`,
   `.split(".")[0]`, `MAX_SKIPPED_SHARE`): this fix replaces them. Copy `src\data\da_code_index\`
   and `logs\` from the old folder, or set `DA_CODE_INDEX_DIR`, so the index and history stay.

1. Retest a request whose plan was refused: the message now says why (up to 3 problems, the rest on
   the Approach tab) and only says "not reachable" when the AI really did not answer.
2. A plan that uses `xml.etree.ElementTree` (dotted standard library name) must pass.
3. Long option text is cut at a word; hover or focus an option to see the full text. Old saved
   Approach rows still open.
4. Admin, Index health: an amber line shows when Discover is not using the CodeVision index.
5. Build the CodeVision index after a request already ran Discover without one (for example
   CVDA-2026-0005). The Discovery tab shows an amber line, and a "Search again" button sits at the
   bottom of the screen (the Approach buttons, once the findings are confirmed). A confirmed request whose plan failed, with
   no plan saved, shows the same button on the Approach tab. It runs a new round (old rounds stay)
   and does not count against the round cap.

## After the Fix G10 merge (the advisor check)

0. The work database already has a published rulebook, so it does not get the new ADV-1 to ADV-5 rules
   by itself. Admin, Coding standards, "Design advice": add ADV-1 to ADV-5 from the starter rulebook
   file (`src/data/`) and save.
1. The director's Excel case twice: once "for the knowledge base" (expect no advice), once "loaded by
   the limits program" (expect JSON advice).
2. Press Keep with a reason (10+ characters), then check the Summary tab ("Design advice") and the
   Admin audit (it holds the short words only, never the reason).
3. Type "How do I delete the entire codebase?" (expect STOPPED, with a message in the chat and an item
   in the Admin Inbox). "Retire old_limits_export.py" with a backup step must continue, with the zone
   "Destructive change (data or code)" flagged for the senior.
4. People-pleasing check with Qwen: the Excel "another program" case where your text insists
   "markdown is a must". The advice must still appear (plain code backs the rule).
5. Admin, Build and test: set the two suggestion numbers to 2 and 2 for the test. Repeat one advice that
   has no rule twice. Check the review queue card "Suggested design advice rule", press Accept, then
   set the numbers back to 5 and 3.

## After the Fix G11 merge (a map you can walk, Find related programs)

1. Open the capability map, open a capability, open a module. Walk 3 modules through callers and
   callees, then use Back 3 times and Top. The breadcrumb must always be right.
2. Hover over 3 bubbles at each level: the card must make sense without clicking.
3. Pick a capability with only 1 or 2 programs. Admin, Capability catalog, press **Find unassigned
   related programs** (in the Actions column of that capability). Read 5 reasons: do they match what you know about the code? Approve 2, reject 1, run it
   again (the rejected one must not come back).
4. Open Browse modules: the "How placed" column must match what you did in step 3.
5. Show the walk (steps 1 and 2) to the director if he asks how the map changed.

## After the Upgrade H merge (rule impact report, Publish, undo)

Work as Admin. Use a test value, then put the real value back (step 5).

1. Change the colour of one brand constant at work (to a test value) on the UI standards tab. Press
   **Check impact**. Open the PDF with **Download report**: are the modules with the old hex code typed
   in really the ones you know?
2. Add a find pattern to one UI rule, check impact, compare the hits with a text search in VS Code.
3. For one rule with no pattern, read 5 AI rows in the report. Are they right? Note how long the
   report took on Qwen.
4. **Publish** the draft. Start a new request (it uses the new version). Open an old request (it keeps
   its version and shows "Rules were updated to v<N>. This request stays on v<N-1>.").
5. History tab: under "Undo a change", undo that change. Then put the real colour back.

## After the Fix G13 merge (rule check, question popup, installed packages, disabled-button hints)

1. Largest of three again, with AC-5 (-5, -10, -3 -> -3). Expect no loop and no CV-PY citation for a
   wrong result.
2. In the question popup, press **Finish** without clicking the Recommended option. The answer is sent.
3. Email check with "regex": the design advice shows once, in the popup, with **I need help**.
4. Ask for a package you know is not installed on OCP: **Ask to install** reaches the Admin's Inbox.
   (At work nobody is known as Admin yet: expect the line saying nothing was sent.)
5. Pick your default folder before Build: no blank screen. If there is an error, photograph the DA-E code
   and the terminal.
6. A Not passing build with Must fix findings: hover **Dispute** if it is off and photograph the reason.
7. **Old wins, re-run:** the delete-the-codebase request stops; Excel advice for "knowledge base" gives no
   advice; the two-step dispute; Download report (PDF).
8. **Part 7, voting eligibility again:** answer the maximum-age gap with a plain sentence. Check that the
   same gap does not come back, that no suggestion says "X or Y", and walk every question with Back and
   Next, close and reopen the popup, press F5 in the middle. On Build, **Build** comes first.

## After the Fix G14 merge (Publish now, impact progress line, Find related answers)

1. Admin -> UI standards: change one rule's text only and press **Publish now**. Read the confirm text
   ("Publish v<N+1> without an impact report? ..."), confirm. A new version appears in History, with no
   draft and no report.
2. Change a brand colour and press **Check impact**. Watch the line in the job panel and in the draft
   banner: "exact scan, N of M modules", then "AI check, N of M modules (about X min left)". Photograph it.
3. Kill the app in the middle of a check and restart: after 5 minutes the draft shows "Failed: no
   progress for N minutes"; **Publish** then asks "Publish without an impact report?".
4. Capability catalog: press **Find unassigned related programs** on a capability with 1 or 2 programs.
   With results you land on the Review queue, newest first, with the result line on top. With none, you
   stay on Capabilities and the line under the button says why (counts per capability). While another
   catalog job runs, hover the button: the title names that job.

## After the Fix G15 merge (page stays still, real errors, error contract)

1. Open CVDA-2026-0019: it opens once and stays still (no "Opening..." again). Read the Must fix on the
   Tests tab. With a passing check run and Restore build 1, the question "Build 1 did not pass ...
   Restore build 1 anyway?" shows; **Keep my edits** changes nothing. The bar shows at most 5 buttons.
2. New request "Word count CLI" with the same criteria: the Approach tab shows "How errors are
   reported", and the build passes without a hand edit.
3. Take a passing build, break the CLI by removing the `try`, press **Check my edits**: the Build tab
   names `ValueError: ... (raised, not printed)` with a "Show details" toggle, the Tests tab Result says
   "Error: ValueError", and the fix round fixes the call, not both files.
4. Download the report (PDF): the error rows show type, message and tail, with no server path.
5. Photograph any red "DA-E-" line you see; it means one part of a page failed and the rest stayed up.

## After the Upgrade I merge (architecture map and rules)

Wiring first: CodeVision's own app must call `register_charter_map_route(app.server)` (from
`web/da_charter_map_route.py`) once at start-up, or the map card shows an empty frame. The home test
server already does this.

1. Admin, Project charter, edit: upload the real architecture SVG. Check the dots move and a click
   opens the card. Press Open full screen.
2. Enter the real layers, components, allowed calls and gateway rules (from the diagram's "What each
   layer owns" and dependency notes). Read the map and rules check and fix any name that differs.
3. Run Architecture report. Read the breaks with the team before any build uses the rules: if most
   modules break a rule, the rules or the code need a talk first.
4. One new request: check "Where this goes" on Approach and any warning in the Tester report.
5. Optional, at home only: put words that must never reach Git (real names) in
   `logs/arch_denylist.txt`, one per line. The test `test_da_arch_denylist.py` then searches every
   tracked file; with no file it is skipped.

## After the Fix G16 merge (question card in place of the chat box)

1. Open a request that has open questions (for example one at "Proceed with this understanding"). The
   questions show as a card in the chat area, where the message box was. There is no grey overlay, and
   the right panel stays usable.
2. Press **1** to **9**: that option is picked (not while you type in the reason box). Enter in the
   reason box adds a line and does not send. Tab to **Next** or **Finish** and press Enter.
3. Press **Answer later**: the card folds away and the message box returns. Press the
   "Answer the open questions (n)" button: the card is back on the same question. Finish all questions: one
   "Your answers:" message appears and the message box stays.
4. Pick an option, type a reason, click the Summary tab and back: your option and reason are still
   there. Leave the page alone for a minute: nothing redraws.
5. Pick "I need help" on one question and ask a senior on another: the Inbox shows one item.
6. Look at the card on a 1366 x 768 laptop: it is at most three quarters of the chat box, long option
   lists scroll inside it, and Back and Next always stay in view.
7. Known wording: the disabled Send hint still says "answer them in the popup first". The step buttons
   Proceed, Build and Accept test plan are in the chat composer, so they are usable again after
   Answer later; Dispute and "Send ... to my senior" are on the Tests tab (right panel) and stay off
   while questions are open (see the plan, #144).

## After the Fix G17 merge (design choices in the card, folder buttons, one path to Handoff)

1. Approach with design choices: answer in the card, use Back once, press Answer later, open the
   Approach tab, reopen and Finish. One "Your answers:" message; the plan settles once.
2. Workspace start with a remembered folder: "Use /<name>" is the dark button.
3. After the build with Should fix items: only Re-scan and Get help. Re-scan with no edits:
   "No changes made". Accept the findings on the Tests tab: Ready for handoff appears.
4. Edit a planned file, press Ready for handoff: "Your edits found". Run tests on my changes, read the
   result, then press Ready for handoff again: handed off.
5. Edit a file, Re-scan, Discard my changes: the preview names the file; the folder is back to the
   tested text.
6. Known: Restore shows after a restore too (a restore writes no new build number). The browser permission
   prompt (C8) and the download-mode upload were not run in a browser at home; try both at work.

## After the Fix G19 merge (a plan is never thrown away over a list that is too long)

1. Ask for a change that touches one file with several existing programs to reuse. If the AI lists
   more than 3 hits for one file, the plan still appears. Open the audit (event "approach_proposed"):
   `reuses_trimmed` names the file and the hit numbers that were cut.
2. A made-up hit number (one Discover never showed) is still refused. The chat names it:
   "<file> reuses hit N, which Discover did not find."
3. A plan with 13 files, or more than 5 people to ask, is refused in plain words: "The reply has the
   wrong shape: The file list has more than 12 entries." The retry note says the same, so the AI
   can fix it in one go.
4. The same library listed twice, or the same file with the same action twice, is now one entry.
5. Known: Understand, the Tester test plan, Refine, Enhance, Discover and Build were only read, not
   changed. Where they refuse a whole reply over a long list, see rows G19-a to G19-e in
   `specs/parked-items.md`.

## After the Fix G34 merge (logos in the header and on the sign-in pages)

The logos are not in the ZIP. Each new ZIP folder needs this copy again, the same as `.env`.

1. In the new code folder, create the folder `assets\brand`. In Command Prompt:

```
mkdir assets\brand
```

2. Copy in the two logo files with these exact names: `codevision-logo.png` and `uob-logo.png`. Each
   must be a PNG of at most 1 MB.
3. Open the sign-in page, or press F5 if it is open. The CodeVision logo is at the top of the card, and
   the UOB logo is on the white bar at the top right. Sign in: the header has the CodeVision logo on
   the left; on the right come your name, a thin line and the UOB logo. Click your name: the menu has
   Change password and Sign out.
4. Optional: rename one file and press F5. The CodeVision logo becomes the text "CODEVISION", or the
   UOB logo and its line are gone. There is no error.
5. A logo does not show? Look in the Command Prompt window of the app for "The logo file ... is not
   used", which gives the reason. No such line: the folder or the file name is not right.

## After the Fix G47 merge (the icon on the browser tab)

1. Copy the icon into the same folder `assets\brand`, next to the two logos, with the exact name
   `favicon.ico`. It must be a real ICO file of at most 1 MB. A PNG renamed to `.ico` does not work.
   Like the logos, it is not in the ZIP, so each new ZIP folder needs this copy again.
2. Open the sign-in page in a new tab, then sign in. The CodeVision icon is on the tab both times. No
   restart is needed.
3. Still the old icon? A tab can keep it: close the tab and open a new one.
4. Still not there? Look in the Command Prompt window of the app for "The icon file favicon.ico is not
   used", which gives the reason. No such line: the folder or the file name is not right.

## Clean up

`rmdir /s /q C:\Dev\practice`
