# Fix G38 plan: an agent as one item, in the catalog and in Enhance

Spec: `specs/fix-g-38.md` (v1.0). Branch `phase-g-fix-38`, cut from `origin/main` at 147b4de (G31 is merged, PR #222). PR
goes into `main`. Six steps, commit subjects "G38 step N". A builder run does at most three steps. Z1 to Z5 of G13 Part 0
apply. No new library. No step changes `ops/` or `.claude/`.

## Checks at branch start

**Z1, green before the start.** The full batches run on the untouched branch before step 1 (only the spec and this plan differ from
`main`). The counts are in Results.

**Z4, after every step.** The full batches (they hold R2 and R3 of G12: `test_da_g12_every_page_opens.py`,
`test_da_g12_click_paths_browser.py`, `test_da_g12_w41_orders_browser.py`), ruff and the smoke check, all green, with the counts written
into Results before the next step starts. Batch 4 is split in `g[0-2]*` and `g[!0-2]*` with `[h-q]*`, batch 5 in `[r-s]*` and `[t-z]*` with
`test_d[!a]*`, because of the time limit.

**Panel check against the code.** Every listed item exists:
- Capability catalog (`da_admin_catalog_tab.py`): the two view buttons `:238-243, :276-285`, search box `:198`, "+ Add capability" in the
  edit form `:179` and "New capability" on a queue card `:711`, Suggest `:265`, Find related `:386`, map link `:222`. Also there and not listed, so they stay: the tab's
  own Edit button, the job bars, the starter card, the "Missing backup" chip, the "last tagged" line, the architecture report line.
- Enhance, find the program (`da_enhance_panel.py`): search text and Search `:126-135` (a second search uses the same box and is "Search again" of the list),
  candidate table `:245`, capability pick `:216-228` and the pick buttons `:94-96`, "Yes, that's it" `:92`, "This is a fix" `:97`, tick boxes `:232-238`. Also there and
  not listed, so they stay: "Yes, these are the programs" and Get help.
- Understand and Approach: no control or text changes. The AI messages are `da_today_prompt.md` (`da_enhance_agent.py:169`) and
  `da_approach_prompt.md` (`da_approach_agent.py:210`).
Nothing listed is missing.

**What G37 left (section 1 of the spec).** A tab is built at its first open (`open_tab_body`), and only what is on the page is redrawn after a job. So the
Agents view is filled when it opens, not when the catalog tab opens. Only its count is read with the tab.

**Z2, what already pins today's behaviour.** `test_da_admin_catalog_*.py`, `test_da_admin_tag_cards.py`, `test_da_admin_modules.py`, `test_da_g4_*.py`, `test_da_g5_*.py`,
`test_da_g6_*.py`, `test_da_g11_find_actions.py`, `test_da_g14_*.py`, `test_da_g37_*.py`, `test_da_admin_address.py`, `test_da_admin_tab_address_browser.py`,
`test_da_enhance_*.py`, `test_da_approach_*.py`, `test_da_g31_*.py`. Step 1 adds the characterisation tests of T3 and T9.

## Choices this plan makes where the spec leaves room

1. **What is added to `da_agent_links.json` (A1).** The file already holds name, on or off, Module, and for each file its agents and whether it is a workflow.
   So the workflow file and the step files of an agent are read from there and are not written a second time. New per agent: `description` and
   `needs` (the listed prerequisites). The version number in the file goes from 1 to 2.
2. **The description** is the field `description` of the entry, in capitals or not, because the Agent standard card has no setting for it
   and `description` is one of the default required fields. Without it the screen says "No description in the agent list." The PR body names this for Gian's work test.
3. **A links file from G31** (agents without `description`) keeps working for the impact card, the map and the report. Only the Agents view and the Enhance card treat it as
   "no agent items yet".
4. **The lines of B6, in this order.** Standard off: line 1. No file, or a file from G31: "Rebuild the index to see your agents." No agents in the file and the card changed since:
   the same line, because the saved reason belongs to the old card (this covers an index that was built while the standard was off). No agents and the same card:
   the saved line with the reason, for example "Agent links: none, the agent list is not valid YAML". Agents and a changed card: G31's sentence above the list.
   In the first four cases N is 0 and there is no search box.
5. **The warning mark (B2, B4, G38-2).** The amber sentences "Reads X, but the agent list does not name it." stand in the row itself, so they are seen without opening
   it. The grey notes "The list names X, ..." stand only in the opened row and give no mark, because the spec calls them a note.
6. **Opening a row (B3)** is an accordion in the browser. All rows are sent when the view opens, so a click needs no server call. The calls that do exist
   (opening the view, search, refresh after a job) refuse everybody who is not an Admin.
7. **"No Edit here" (B5).** The view itself has no button that changes something. The Edit button of the whole tab, top right, stays as it is on every view (it is not
   on the change list). It opens the edit form of the Capabilities view, as it does from the Review queue today.
8. **The capability of a file** is the first catalog pattern that matches (`lookup_capability`, the rule Enhance uses), on the path as it stands in the index. It is only read.
9. **Which agents get a card (C1), best match first, at most 2.** First one agent that owns the best match of the search (when it has more owners, one that his text names goes before the others).
   Then the agents his text names, in the order of the text. Then the agents of the other found files, in the order of the results. So the ticked file has its card, and a single named agent always
   has one. A name counts as a whole word. When one name lies inside a longer one ("RATE" in "rate check"), only the longer one counts.
10. **The best match (C3).** The best matches of the search stay ticked as today (there can be more than one). When the search has none and his text names an agent, the workflow file of the
    first named agent that has one becomes the best match. When no agent is named, nothing is ticked, as today.
11. **What is saved (C5).** The names of the cards go into `EnhanceState.agent_cards` (empty by default, so old requests open). The files go into the
    candidates of that search; a file the search had already found keeps its own "how found". The description, on or off and which file belongs to which card are read from the index when the
    page is drawn. When the index then has no agent items, there is no card and the files stand in the list.
12. **Agent files without a quick button.** Each candidate has its own button "Yes, that's it: <path>" under the chat. An agent can bring many files, so a file that came
    only from the card gets no such button, unless it is the best match. It is confirmed with its tick box. All buttons of today stay.
13. **The candidate table** keeps the rows of the search and the best match. Files that came only from the card show in the card, with their capability, and not a second time in the table.
14. **When the cards show.** At `e_pick` before a program is confirmed, the tick part shows when there is more than one candidate (as today) or when there is a card. So an agent with one file gets its card
    with that file ticked. A named agent without a file he may pick (not in the index, or held back by the safety filter): when nothing else was found the step stays `e_find`, as today, and the card shows by itself,
    without ticks and without a confirm button, with "None of its files can be picked here." The chat then says "The agent list names <AGENT>, but none of its files can be picked here. Try a file name, or
    describe what the program does." in place of "I could not find that program".
    The number of searches counts as today.
15. **Switch from card 1** (`switch_to_enhance`): the offered file is a found file, so its agent card shows there too (C1).
16. **Background (C7).** The other files of the agents that own a confirmed program: those files that his last search showed on a card and that he did not tick, workflow
    file first, at most 20, then "and N more". The files of a second card on which he ticked nothing are not sent. A request from before G38 has no cards, so its AI messages do not change.
17. **Understand (C7)** means the one Understand call that sees the program, the "what does it do today" draft. The interpreter of the form gets no code of the program
    today, so it gets no background either. When the draft message is too big with the background, the background is left out first; then today's rule applies. **Approach** means every planning call of the
    Generator (`_generate`), also after a Refine.
18. **Functions in the facts** are the functions, classes and methods from the piece list of the index, at most 30 names per file.
19. **The index folder** may be `src` or the folder above it. `source_path` (G31) gives both one name. The candidates use the path as it stands in the index. A file that is not in the
    piece list cannot be ticked and is left out.
20. **The safety filter of Enhance holds for card files too.** `safe_index_files(directory)` reads the piece list and leaves out every file that is deprecated, restricted or secret-looking, by the same three
    rules as `drop_unsafe_hits`. Only files it gives can become a candidate, and the background facts check them once more when the AI message is made, because the index may be newer than the search. A piece list that is missing or damaged gives no file: no card, no background, and Enhance
    works as today. It never raises.
22. **After a rebuild** the page shows a saved candidate in a card only when the index of now still has that agent and that file in it. Every other saved candidate stands in the list, so none disappears.
21. **The capability dropdowns** of files in no capability stand once per file, under the cards and the list, where they stand today. Step 4 looks at a card with five such files at 1366 px.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, `da_agent_links.py`, `da_agent_links_store.py`, new `src/agents/da_agent_items.py`, new `tests/test_da_g38_items.py`, new `tests/test_da_g38_pins.py`, `tests/da_g31_demo.py` |
| 2 | `da_agent_items.py`, new `src/layouts/da_admin_agents_view.py`, `da_admin_queue_ids.py`, `da_admin_address.py`, `da_admin_catalog_tab.py`, `da_admin_page_callbacks.py`, `tests/test_da_g29_admin_gates.py`, new `tests/test_da_g38_agents_view.py` |
| 3 | `da_agent_items.py`, `da_admin_agents_view.py`, `da_admin_page_callbacks.py`, `tests/test_da_g38_agents_view.py`, new `tests/test_da_g38_agents_browser.py` |
| 4 | `da_enhance_models.py`, new `src/agents/da_enhance_agents.py`, `da_enhance_flow.py`, `da_enhance_panel.py`, new `tests/test_da_g38_enhance_card.py`, new `tests/test_da_g38_enhance_browser.py` |
| 5 | `da_enhance_agents.py`, `da_enhance_agent.py`, `da_enhance_flow.py`, `da_approach_agent.py`, `da_approach_flow.py`, `src/data/da_today_prompt.md`, new `tests/test_da_g38_background.py` |
| 6 | new `docs/g38-*.png`, `specs/parked-items.md` when needed |

This plan changes in every step. **Not in any commit:** `docs/g16-card-*.png` and `docs/g36-full-list-1366.png` (browser tests rewrite them), `ops/work_queue.json` and the
stray `specs/parked-items.md.add`.

## Steps

### Step 1. Part 1: agents as items, and the pins
1. `CLAUDE.md` Current phase: G38 in progress; G31 (PR #222) and G37 (PR #221) as the merged ones; G36 goes.
2. Characterisation tests first, green on the untouched source: the catalog tab with its two buttons, their counts and every button on both views (T3), and one Enhance search from
   the text to the saved candidates, the page and the today prompt and Approach prompt (T9). Steps 2 to 5 keep them green.
3. `read_links` adds `description` and `needs` per agent (choices 1 and 2). `da_agent_items.py`: `agent_items(data)` gives, for each agent, name, on or off,
   description, needs, workflow file ("" when not found) and step files; None when the file has no agent items (choice 3).

Callers: `read_links`: `da_agent_links_store.py:60`, `da_agent_gone_fields.py`, `test_da_g31_links.py:232-299`, no change (they read single keys). The saved `agents` part:
`da_agent_links_store.py:135` (needs `module` and `enabled` only, so a G31 file still loads), `:186`, `:200`, `da_agent_gone_fields.py:75`, `da_rule_impact_risk.py:121`,
`test_da_g31_map.py:132, :188`, `test_da_g31_report.py:89`, `test_da_g31_index.py:63-303`, no change. `"version"` is read nowhere.

Tests: T1 (two agents in one folder, a step file in two agents, an entry without a workflow file, an agent that is off), a G31 file, the description on more lines.

### Step 2. B1 to B3 and B7: the third button and the list
1. `VIEW_AGENTS`, `CAT_PANE_AGENTS` and the id of the search box in `da_admin_queue_ids.py`; the address word `agents` in `VIEW_KEYS`, which the browser script also uses (B7).
2. `agent_rows(data, capabilities, paths)` in `da_agent_items.py`: sorted by name; per agent its files with capability and written fields, what it reads, who reads it, and its links with field, file and line.
3. `da_admin_agents_view.py`: `agents_pane(policy, paths, search)` and `agents_list(rows, search)`.
4. `catalog_view` gets the third pane, filled only when the view is `agents`. `view_options(queue, agents=0)` gets the third button. `on_view_switch` gets the third
   style. A new callback fills the pane when the view opens, a second one filters the list. Both start with `admin_or_refuse`.

Callers: `view_options`: `da_admin_catalog_tab.py:240` and `da_admin_page_callbacks.py:1970` change; `test_da_g5_watcher.py:42, :43`, `test_da_g6_cards.py:168` no change (default, position 1 stays the queue).
`catalog_view`: `da_admin_page.py:367`, `test_da_admin_catalog_*.py`, `test_da_admin_modules.py:98, :100`, `test_da_admin_label_scan.py:174`, `test_da_arch_report.py:123`,
`test_da_g29_catalog_seniors.py:62`, `test_da_g4_review_queue.py:52`, `test_da_screen_hints.py:38`, no change (same arguments). `on_view_switch` is a callback with no other caller. `VIEW_KEYS`: `da_admin_address.py:27, :35`,
no change. `review_from_states` (`da_admin_page_callbacks.py:1791`) hands the view on as text, no change. `redraw_catalog_after_job` keeps its four answers: `:2077`, `test_da_g5_watcher.py:50, :69`, `test_da_g37_callbacks.py:44`, `test_da_g29_admin_gates.py:74`, no change.

Tests: T2 (count, sorted, search, opened row), T3 (the pins of step 1), T4 for the address and for both new calls (new rows in `test_da_g29_admin_gates.py`), G38-6 (the saved rulebook
and the tags file are the same before and after the view is opened and searched).

### Step 3. B4 to B6: the lines, the warnings, the refresh
1. `agents_state(directory, policy)` in `da_agent_items.py`: the line and the data (choice 4). The two kinds of disagreement in words (choice 5).
2. After a job the open Agents view is drawn again with the text of the search box kept. When it is not open, it is fresh at the next open. The count is refreshed
   with the other two labels.

Callers: only functions of step 2 change; they are used in `da_admin_catalog_tab.py` and `da_admin_page_callbacks.py`.

Tests: T2 (each line of B6, both kinds of disagreement), T10 in a browser at 1366 px (click, F5, shared address, nothing overlaps, no console error). G38-1, G38-2, G38-3.

### Step 4. C1 to C6: the agent card
1. `HowFound` gets "agent"; `EnhanceState.agent_cards: list[str]`, empty by default.
2. `da_enhance_agents.py`: `safe_index_files(directory)` (choice 20), `named_agents(text, names)`, `with_agent_files(text, candidates, policy)` (the candidates with the card files and the names of the cards) and
   `agent_cards(names, candidates, policy)` for the page. All but the first two give "nothing" when the pinned rulebook has the standard off or the index has no agent items (C9).
3. `find_program` and `switch_to_enhance` use it. The audit row of the search gets `agents` only when there are cards. `EnhanceView.agent_cards`.
4. `multi_pick` draws the cards inside the one tick group, so two boxes of one file share one tick (C4), then the files outside any card as today, and the C6 line once.
   `enhance_buttons` and `candidate_table` follow choices 12 and 13.

Callers: `find_program`: `da_developer_assistant_page_callbacks.py:990`, `da_smoke_check.py:620`, `test_da_b1_no_index.py:38`, `test_da_enhance_discover.py:58`, `test_da_enhance_flow_find.py:76-270`,
`test_da_enhance_flow_fresh.py:46, :244`, `test_da_enhance_help.py:116`, `test_da_enhance_screen.py:44`, `test_da_enhance_screen_routing.py:115`, `test_da_enhance_understand.py:39`, no change (same arguments and answer).
`switch_to_enhance`: `da_developer_assistant_page_callbacks.py:837`, `test_da_enhance_flow_find.py:330, :349, :370, :378, :380`, no change (same arguments and answer). `_found_message`: `da_enhance_flow.py:261` changes (choice 14), `:735` no change.
`_search`: `da_enhance_flow.py:250` only, no change.
`HowFound`: `FOUND_BY` in `da_enhance_panel.py:32` changes, `da_enhance_flow.py:326` (audit) no change. `EnhanceState`: made in `da_enhance_flow.py:219` (no change) and `:736` (changes), `test_da_enhance_storage.py:72, :224`, `test_da_enhance_models.py:139, :146`, `test_da_enhance_screen.py:215` (no change); read in
`db_tbl_da_enhance.py:167`, no change (default). `EnhanceView`: made in `da_enhance_flow.py:773` (changes), `test_da_enhance_screen.py:100, :113, :119` no change. `find_panel`: `da_enhance_panel.py:47`; `multi_pick`: `:187`; `candidate_table`: `:185`,
`test_da_enhance_screen.py:82, :91`; no change outside the file. `enhance_buttons`: `da_developer_assistant_page_callbacks.py:995`, `da_enhance_panel.py:124`, `test_da_enhance_screen_actions.py`, `test_da_safety_net_screen.py`, no
change: the page and the click use the same list. `confirm_picked` and `confirm_targets`: no change (they get paths, and refuse unknown ones).

Tests: T5, T6 (also in a browser), T7, T9, an old saved state, more ticks than the limit (C8), an agent with one file and with none (choice 14), the order of the cards (choice 9), one deprecated, one restricted and one
secret-looking agent file that never becomes a candidate and is refused (choice 20), a missing and a damaged piece list with `find_program` and with `switch_to_enhance`, an agent that is gone after a rebuild (choice 22). G38-4, G38-6 (the saved rulebook and the tags file are the same before and after a search and a confirm; the Unassigned row he makes with a
pick is today's behaviour).

### Step 5. C7 to C9: background for the AI
1. `background_facts(settings, request_id)` in `da_enhance_agents.py` (choices 16 and 18). "" when there is nothing. It never raises for a missing index file.
2. `build_today_prompt(..., background="")` and `draft_today(..., background="")`; `{{background}}` in `da_today_prompt.md`, placed so that the prompt is the same text as
   before when it is empty. `ApproachContext.background`, written by `format_enhance` and filled in `_generate`. Both prompts say: these files are not part of the change.

Callers: `draft_today`: `da_enhance_flow.py:374` changes, `test_da_enhance_agent.py:130-169` no change (default). `build_today_prompt`: `da_enhance_agent.py:237` changes, `test_da_enhance_agent.py:112, :121, :327` no change.
`format_enhance`: `da_approach_agent.py:223`, `test_da_enhance_approach.py:128, :139`, no change. `ApproachContext`: `da_approach_flow.py:1416`, `test_da_approach_agent.py:32`,
`test_da_approach_cut.py:22, :122`, `test_da_approach_g19_characterisation.py:22`, `test_da_approach_g19_lists.py:106`, `test_da_approach_g19_messages.py:39`, `test_da_approach_placement.py:256`, `test_da_enhance_approach.py:123, :137`,
`test_da_g33_characterise.py:99`, `test_da_g33_readers.py:69`, `test_da_g3_installed.py:68`, `test_da_g7_library_and_kinds.py:59`, no change (default). `_generate`: `da_approach_flow.py:281, :956, :1072`, `da_refine_approach.py:81`,
`da_refine_revision.py:172`, `test_da_guidance.py:155, :156`, no change (same arguments; without an Enhance state there is no background).
The scripted replies read `Symbol:`, `File:`, `[n]` and `- Target (` lines, so the facts use none of these.

Tests: T8 (facts, never code, never a target, at most 20), a file that became restricted after the search is not in the facts (choice 20), T9 (no cards: both prompts equal to the pins of step 1), too big. G38-5.

### Step 6. The finish
1. The denylist check (`test_da_arch_denylist.py`, `test_da_g30_demo.py`). When `logs/arch_denylist.txt` is not on this machine they skip; then a text search over the new files for names that are not
   Harbour names, and the PR body says that the list was not there.
2. Screenshots at 1366 px with the demo agents (`docs/g38-*.png`), parked items, full batches, ruff, smoke check, code review with the Z5 question, PR.

Callers: none, no source change.

## Known limits (for the PR body)
- The description must be in a field called `description` (choice 2).
- An agent whose name is one everyday word gets a card whenever that word is in the text.
- When two agent cards show and he ticks files on one of them, the AI gets background facts about that agent only (choice 16).
- A request saved by G38 with agent files cannot be read by code from before G38, because "agent" is a new "how found" value.
- PyYAML is not installed at home, so the tests give the agent list to the code in a readable form instead of reading the YAML file.

## Results
- **Z1, the untouched branch (24 Dec, 1865623, only the spec differs from `main`):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 817 passed;
  `g[!0-2]*` with `[h-q]*` 1154 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6550 passed, 2 skipped, 2 xpassed, 0 failed. Ruff clean, smoke check passed.
  The 2 skipped are the denylist tests (no list on this machine). Batches 3, 4 and 5 need a longer time limit than the default 15 minutes.
- **Plan review round 1: CHANGES NEEDED, 2 Must fix, 3 Should fix, 4 FYI.** All taken. Must fix: the files of a card now pass the same safety filter as every search result (choice 20, with
  a test for each of the three rules), and the missing callers are listed. Should fix: when the cards show for one file or none (choice 14), the best match's agent comes first (choice 9), and the counts of
  Z1 stand above. FYI: a test for G38-6, the refusal tests move to step 2, the place of the capability dropdowns (choice 21), and "best matches" in plural (choice 10).
- **Plan review round 2: APPROVED, 0 Must fix, 1 Should fix, 4 FYI.** All taken: a missing or damaged piece list means today's Enhance, with tests (choice 20); neutral words when no file can be picked
  (choice 14); what happens after a rebuild (choice 22); the other makers of `EnhanceState`; the second card without ticks is named under Known limits.
- **Step 1 checks:** `tests/test_da_g38_pins.py` (T3, T9), 4 tests, green on the untouched source before any source line changed. New `tests/test_da_g38_items.py` (T1, A1 to A3), 9 tests. New
  behaviour, so there is no red-first run. With the G31 files around it: 190 passed. Ruff clean.
- **Step 1, how it was built where the plan left room.** A file is under an agent when G31 saved that agent for the file; the rule of A2 (the workflow imports the step file) is applied there. The descriptions
  are kept on one line. The demo entries of G38 stand in `tests/da_g31_demo.py`.
- **Step 1, full batches on fd4eb29 (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1167 passed, 1 skipped;
  `[r-s]*` 1107 passed (the smoke check tests are in it); `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6563 passed, 2 skipped, 2 xpassed, 0 failed (13 more, the new tests). One browser test was flaky and passed on
  its retry: `test_da_double_click_browser.py::test_a_second_click_while_the_first_still_runs_does_nothing` (the developer page, not touched here).
- **Step 2 checks:** new `tests/test_da_g38_agents_view.py` (B1 to B3, B5, B7, T2, T4, G38-6), 10 tests, and two new rows in `test_da_g29_admin_gates.py` (T4). New behaviour, so there is no red-first run. All passed in the
  first run, with the pins of step 1 and the catalog tests around them (145 passed together). Ruff clean.
- **Step 2, two files that were not on the touch list.** `src/styles/da_admin_styles.py`: the widths of the row, because Admin styles live only there. `tests/test_da_admin_card.py`: this old test lists the panes of the
  catalog tab by name, and spec Part 2 (B1) adds a third one, so it got one line for the new pane. Nothing it checked before is checked less.
- **Step 2, how it was built where the plan left room.** (1) The search also looks in the description. (2) An agent that is off has "(Switched off)" behind its name in the "Reads" and "Read by" lists, as on the
  impact card. (3) A link without a clear field shows its file and line too. (4) "Writes: ... (not every write is clear)" stands behind a file whose writes G31 could not read fully.
- **Step 2, full batches on 4f93ac5 (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed; `g[!0-2]*` with `[h-q]*` 1177 passed, 1 skipped;
  `[r-s]*` 1107 passed (the smoke check tests are in it); `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6575 passed, 2 skipped, 2 xpassed, 0 failed (12 more, the new tests). One browser test was flaky and passed on
  its retry: `test_da_refine_e2e.py::test_8_42_his_edit_survives_a_bug_lane_rebuild_in_a_real_browser` (Refine, not touched here).
- **Step 3 checks:** 9 more tests in `tests/test_da_g38_agents_view.py` (B4, every line of B6, the count after a job, G38-2, G38-3) and new `tests/test_da_g38_agents_browser.py` (T10), 4 tests at 1366 px without
  a console error. The first run had 1 failure, in a test of step 2: it compared the whole row of ANSWER_WRITER, and that demo agent now rightly shows a warning. The test now expects it. A picture at 1366 px was looked at too:
  nothing overlaps. Ruff clean.
- **Step 3, how it was built where the plan left room.** The view is drawn again after a job by the same callback that fills it at the open. It closes an opened row then, because the rows may be other ones.
- **Step 3, full batches on 81ae7ba (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed; `g[!0-2]*` with `[h-q]*` 1190 passed, 1 skipped;
  `[r-s]*` 1107 passed (the smoke check tests are in it); `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6588 passed, 2 skipped, 2 xpassed, 0 failed (13 more, the new tests).
- **Step 4 checks:** new `tests/test_da_g38_enhance_card.py` (T5, T6, T7, T9, C1 to C6, C8, C9, the safety filter), 34 tests, and new `tests/test_da_g38_enhance_browser.py` (T6 and choice 21 at 1366 px, no console
  error), 2 tests. New behaviour, so there is no red-first run. The first run had 3 failures, all one mistake in the test: it looked for the capability in the page text, but it stands in the description of the tick box. The pins of
  step 1 stayed green. Two pictures of a card with six files, five of them in no capability, were looked at: everything is readable and nothing overlaps. Ruff clean.
- **Step 4, files that were not on the touch list.** `tests/da_g38_enhance.py` holds what the Enhance tests share. `da_agent_items.py` and `da_admin_agents_view.py`: the sentence "No description in the agent list." moved to
  the first one, so that both screens use the same words.
- **Step 4, how it was built where the plan left room.** (1) When only the agent's name matched, the workflow file is taken from the agents that have a card, so the tick always stands in a card. (2) When a card brings files but the
  search found no program of its own and there is no best match, the table says "No single program matched. Tick the files below." (3) For the switch from card 1, his text is everything he typed on the request, as for the offer itself.
- **Step 4, full batches on 0a06851 (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed; `g[!0-2]*` with `[h-q]*` 1226 passed, 1 skipped;
  `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6624 passed, 2 skipped, 2 xpassed, 0 failed (36 more, the new tests). Smoke check passed.
- **Step 5 checks:** new `tests/test_da_g38_background.py` (C7, T8, T9, G38-5), 14 tests, all passed in the first run. New behaviour, so there is no red-first run. The pins of step 1 (both AI messages) stayed green. Ruff clean.
- **Step 5, how it was built where the plan left room.** The facts of one file stand on one line, and white space inside a field name is made one space, so that text from the code can never start a line that looks like a target.
- **Step 5, full batches on cbc60be (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed; `g[!0-2]*` with `[h-q]*` 1240 passed, 1 skipped;
  `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6638 passed, 2 skipped, 2 xpassed, 0 failed (14 more, the new tests). Smoke check passed, ruff clean.
- **Step 6.** `logs/arch_denylist.txt` is not on this machine, so the two denylist tests skip. The agent names, paths and texts in the new files were read by eye: only the made-up Harbour names and the made-up limits
  program of this repo. Pictures at 1366 px with the demo agents: `docs/g38-agents-list-1366.png`, `docs/g38-agents-row-1366.png`, `docs/g38-enhance-cards-1366.png`. One older problem seen in the last picture is parked as G38-a.
  No source change, so the batches of step 5 count for this step.
- **Code review round 1 (c0230a0): PASS, 0 Must fix, 2 Should fix, 3 FYI. Z5: no, nothing that stays changed or broke.** Both Should fix items are done, each with a test that was red first.
  (1) A file of two agents showed "Writes: none" under the agent that does not own the field. Now every field shows, with the other agent behind it: "ok (RATE_CHECK)". Red:
  `test_b3_a_file_of_two_agents_shows_every_field_it_writes`, `AssertionError: assert ('harbour_steps/rate/step_check.py\nUnassigned\nWrites: ' + 'ok (RATE_CHECK)\n') in ...`. Green after the change in `da_agent_items.py`.
  (2) The background facts left out a read of the file's own agent, because that is no link. The links file now also holds `reads`, every read of each file. Red: `test_c7_a_field_of_its_own_agent_counts_as_read_too`,
  `...fields it writes: none; fields it reads: none`. Green after the change in `da_agent_links.py` and `da_enhance_agents.py`. The agent, map, report and impact tests around it: 257 passed.
  Callers of `read_links`: `da_agent_links_store.py:60` (saves what it gets) and `da_agent_gone_fields.py:38, :39` (reads single keys), no change; no test compares the whole answer.
  FYI: the browser test now counts one dropdown for each of the five files. The second card without ticks stays as choice 16 says and is named in the PR body. The reason line of B6 stays: the spec asks for "the reason".
- **Code review round 2 (c02a4d1): FAIL, 1 Must fix, 1 Should fix, 1 FYI.** Both fixes of round 1 are right. The Must fix is in a test, not in the source:
  `test_da_g38_agents_browser.py::test_t10_a_shared_address_opens_the_view_and_nothing_overlaps` was not in the 257 tests above, and it failed. It looked for the row of RATE_CHECK by any text in the row. Since fix (1) the row of
  ANSWER_WRITER holds "ok (RATE_CHECK)" too, so the test opened the wrong row. It now finds the row by the name at the start of its button. The file again: 4 passed. FYI: an index that was built between two commits of this branch
  has no `reads`; no such index exists outside the tests. The Should fix was about this plan: round 1 above said "257 passed" without saying that this browser test was not among them. This item says it now.
- **Code review round 3 (2724a26): PASS, 0 Must fix, 1 Should fix, 1 FYI.** Both done: the Should fix of round 2 is described above, and `test_t2_b2_one_row_per_agent_sorted_by_name` now also checks the whole line of RATE_CHECK.
- **Last full batches on 1ded459, after the last change of source and tests (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed;
  `g[!0-2]*` with `[h-q]*` 1242 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6640 passed, 2 skipped, 2 xpassed, 0 failed. Ruff clean, smoke check passed. One browser test was flaky and
  passed on its retry: `test_da_refine_e2e.py::test_8_42_his_edit_survives_a_bug_lane_rebuild_in_a_real_browser` (Refine, not touched here; the same one as after step 2). `origin/main` had not moved.
