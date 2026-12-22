# Fix G11: a map you can walk, Find related programs, and how each program was placed

Version 1.0 APPROVED, 29 Nov 2026 01:17 SGT. Gian: "lets go with your recommendations. i give you full
authority". Ideas taken from a demo by Gian's director (29 Nov): click-to-drill dependency views,
capability auto-discovery with a plain reason, and a record of how each mapping was made. Ideas only:
no code, names or data from that demo are used. Every choice below is decided; no D-x is open.

**Queued after Fix G10.** Branch `phase-g-fix-11`, cut from the newest `origin/auto/phases-7-10`
**after the G10 PR is merged**. Builder: commit this spec as `specs/fix-g-11.md` as the first commit on
the branch. Normal build: plan `specs/fix-g-11-plan.md` with a `## Steps` list, plan review, small
steps with tests, code review (max 3 rounds; write the review results into the plan), full pytest,
ruff, smoke check, screenshots of the map at 1366 and 1920 px. Commit subjects "G11 step N". PR into
`auto/phases-7-10` with `--body-file`; the chief merges. Build order: Part 1, Part 2, Part 3.

## 0. Why

Gian (29 Nov): the capability map "looks like a kid's drawing" next to the director's demo. The
director's drawing is not newer technology (his own screenshots show overlapping bubbles too). What
makes it feel good is **how you move through it**: start from one program, see only who calls it and
who it calls, click to go deeper, always know where you are, and see a short card on hover. His
capability screen also **finds related programs** from a few seeds and **says why** each one matched.

AS400 picture: today we have DSPPGMREF printed for the whole library. G11 makes it a screen you can
walk, one program at a time, with F3 (Back) and F12 (Top) that always work.

## 1. Code facts (read 29 Nov at 71a9031)

- Data for the map: `agents/da_capability_map.py` (`readable_view` level 1, `capability_view`
  level 2, `module_view` level 3 = one module, its functions, callers and callees; `focus_panel`,
  `links_table`, `search`). Plain dicts, no drawing library.
- Drawing: `layouts/da_capability_map_view.py` (the ONLY file that imports `dash_cytoscape`, G4b).
  Module bubbles all have `size` 1 and the capability colour. `crumb_text` shows only
  All > capability > module; `go_back` from a module always returns to the capability level, so a
  walk from module to module loses its path. No hover card. The search gives hit buttons only.
- Callbacks: `callbacks/screen_callbacks/da_capability_map_callbacks.py` (`next_state`, `move`,
  `show_map`).
- Links and impact: `agents/da_code_impact_graph.py` (`who_uses`, `impact_of` = 2 levels,
  `with_catalog_tags`). Clusters and link suggestions: `agents/da_code_clusters.py` (needs 3 tagged
  modules in a cluster, `MIN_TAGGED`). Tag store: `agents/da_admin_tag_store.py`
  (`da_module_tags.json`, entry keys `summary`, `proposed_capability`, `confidence`, `reason`, `state`,
  `source`). Approving a card adds an exact path pattern in one rulebook version.
- `dash-cytoscape==1.0.2` has `mouseoverNodeData` (checked 29 Nov), so a hover card needs no new
  library and no JavaScript.
- Parked G9-c: `test_click_on_empty_space_clears_the_focus` flaked on CI (timing).

## Part 1. A map you can walk

| # | Piece |
|---|---|
| W1 | **Role colours at levels 2 and 3** (the capability colour stays at level 1). Roles by plain code from the links: **Focus** (the module you are on, thick border), **Hub** (used by `HUB_MIN = 5` or more modules), **Used by nobody** (no module uses it: an entry point or unused code; never called "dead"), **Normal**, **Outside** (a module or bubble of another capability, faded as today). Colours from `styles/` brand constants only. A one-line **legend** under the map, words from constants |
| W2 | **Size by links** at levels 2 and 3: bubble size by (used by + uses) within the view, same rule as level 1 (`BASE_PX`, never more than 3 times the smallest) |
| W3 | **Hover card** (fixed box at the top right of the picture, not floating; `mouseoverNodeData`). Module: name, file path from `src/` down (never a server path), capability and **how it was placed** (Part 3), "Used by N modules", "Uses N modules", "N functions", "N calls we could not resolve", "Click to open". Capability bubble: name, programs, links in and out (totals), "Click to focus, double click to open". Function: its name and module. The card keeps the last hovered item and clears when the level changes |
| W4 | **Walk history.** The map state gets a `trail` (list of steps). A click on a caller or callee at level 3 opens that module and pushes the one you left onto the trail. **Back** = the previous step (module, previous module, capability, all). New **Top** button = all capabilities, trail cleared. The breadcrumb shows the real trail: "All capabilities > Markdown > md_writer > md_utils", at most 6 steps shown, older ones as "...". Each breadcrumb step is a link that jumps back to it |
| W5 | **Jump to module:** a searchable select next to the search box listing every module name (shows at most 50 matches while typing). Picking one opens it at level 3 and pushes the current step onto the trail. The search box and hit buttons stay |
| W6 | **Status line** under the map. Level 1: "13 capabilities, 18 of 42 links shown". Level 2: "Markdown: 9 programs, 14 links inside, 6 links out". Level 3: "md_writer: uses 4 modules, used by 7, 12 functions, 18 shown" |
| W7 | **Two steps of users** (level 3, switch "Show who is affected 2 steps away", off by default): adds the users of the users from `impact_of`, drawn lighter, with dashed links. The status line adds "N modules affected within 2 steps". Same 300-node cap and note as today |
| W8 | **G9-c fixed:** browser tests that tap the map wait until the tap hook is set (`cy._daBg === true`) before tapping, then tap. The new browser tests use the same wait |

## Part 2. Find related programs (Admin)

| # | Piece |
|---|---|
| F1 | Button **"Find related programs"** on each capability in Admin → Capability catalog. Plain code, no AI: new file `agents/da_find_related.py`. Disabled while another catalog job runs (same rule as the other job buttons) |
| F2 | **Seeds:** the modules already placed in that capability (`with_catalog_tags`: approved tags plus path patterns). With no seed, the line "Assign one or two programs to this capability first, then Find related." and nothing runs |
| F3 | **Walk:** breadth first along module links in both directions (uses and used by), up to `FIND_STEPS = 3` steps. **Walls:** the walk never passes through a module of a Shared foundation capability or of another Business capability (they are not proposed either). Candidates are modules that are unplaced, or only carry an undecided proposal for this same capability |
| F4 | **Order:** fewest steps first, then the most seed modules linked directly, then the most matching words. **Words:** the capability's name and description split into words (lower case, letters only, 3+ letters, a small stop-word list in constants), found in the module's file name, its function names, or its saved one-line summary. No synonym list, no AI |
| F5 | **Cards, never saved by themselves.** At most `FIND_MAX = 30` per run. Each becomes a card in the existing review queue with `source: "find"`, `proposed_capability` = this capability, confidence **high** (1 step and at least one word), **medium** (1 step, or 2 steps and a word), **low** (the rest). Same Approve / Assign to / Reject buttons as today. Approve adds the exact pattern in one rulebook version with the note "Find related from <capability>: <path>, <N> step(s) from <seed>" |
| F6 | **Why it matched** (plain code, on the card under "Why?"): "1 step from md_writer (md_writer calls it). Words: markdown, export (function names, summary)." Paths from `src/` down |
| F7 | **No clashes:** a module with an open card for a **different** capability is skipped and counted. The result line says it: "Find related for Markdown: 7 suggestions, 2 programs skipped (they already have an open suggestion)." An open card of ours for the same capability is refreshed, not doubled |
| F8 | **Reject remembers** (path, capability) in `da_find_rejects.json` next to the index (written like `da_cluster_rejects.json`), so the card does not come back for that capability. Admin can still assign the module by hand |
| F9 | **Evidence on the other cards too:** AI tag cards and code-link cards get the same plain-code evidence line under "Why?" ("Linked to 3 Markdown programs: a, b, c. Words: markdown"), labelled **"Evidence from the code"**, next to the AI's own reason labelled **"AI says"** |
| F10 | Audit event `find_related_run` (capability, number of seeds, cards, skipped). No code, no summaries in the audit or the log |

**F vs the G6 link suggestions:** the G6 cards need 3 tagged modules in one cluster and run across the
whole catalog. Find related works from **one** seed, for one capability, when Admin asks. Both feed the
same review queue.

## Part 3. How each program was placed

| # | Piece |
|---|---|
| H1 | **`placed_by(path)`** (plain code, no new table) from the active rulebook's patterns and the tag store: **"Folder pattern (Admin)"** (a pattern with `*` or `?` matched), **"AI tag, confirmed by Admin"**, **"Code links, confirmed by Admin"**, **"Find related, confirmed by Admin"**, **"Added by Admin"** (an exact pattern with no card behind it), **"Suggested, waiting for Admin"** (an open card; says which source), **"Not placed yet"**. When a card is approved, the tag entry keeps its `source` and gains `decided_at` (UTC, shown in Singapore time); the builder checks whether this is already stored and adds it only if missing. Old entries with no date read "confirmed by Admin" with no date |
| H2 | **Shown** in the W3 hover card, in the level 3 details ("Placed by: AI tag, confirmed by Admin, 27 Nov"), and as a **"How placed"** column in Admin → Browse modules |
| H3 | Level 1 focus panel adds one line: "Placed: 4 by folder pattern, 3 AI tag, 2 code links, 1 Find related" |

## 2. Edge rules

- No new library, no AI call, no new database table (two small JSON files next to the index only:
  `da_find_rejects.json`, plus the `decided_at` field if missing). Old tag files still read.
- `dash_cytoscape` stays imported in `layouts/da_capability_map_view.py` only (G4b). Data stays plain
  dicts in `agents/`.
- AI never places a program. Every placement is an Admin click and one rulebook version.
- Never a server or absolute path on screen; module paths from `src/` down.
- Colours and fonts from `styles/` brand constants; labels, buttons and lines from constants; AF-2
  label scan passes.
- Fake data only at home (`da_fake_catalog_13.json`, the fake graph). Never touch `main`.

## 3. Acceptance criteria (Given / When / Then)

| ID | Given / When / Then |
|---|---|
| G11-1 | Given the fake graph at level 3 on a module used by 6 modules, then it is drawn as Hub; a module nobody uses is drawn as "Used by nobody"; the legend shows the role words |
| G11-2 | Given level 2, then bubble sizes follow the number of links and the largest is at most 3 times the smallest |
| G11-3 | Given the mouse over a module bubble, then the hover card shows its path from `src/`, capability, how placed, used by N, uses N and functions N; over a capability bubble, its programs and links |
| G11-4 | Given All > Markdown > md_writer, when md_utils (a callee) is clicked, then the breadcrumb is "All capabilities > Markdown > md_writer > md_utils"; Back returns to md_writer; Back again to Markdown; Top to all capabilities |
| G11-5 | Given a trail of 8 steps, then the breadcrumb shows the last 6 with "..." before them, and clicking a shown step jumps to it |
| G11-6 | Given Jump to module with "md_ut" typed, when md_utils is picked, then level 3 opens on it and Back returns to the step before |
| G11-7 | Given each level, then the status line shows the W6 numbers |
| G11-8 | Given "Show who is affected 2 steps away" on, then users of users appear lighter with dashed links, and the status line counts them |
| G11-9 | Given Find related on a capability with no placed program, then the "assign first" line shows and no card is made |
| G11-10 | Given Markdown with one seed md_writer, when Find related runs, then a module 1 step away with the word "markdown" in a function name is a **high** card with the F6 reason, and a module 3 steps away with no word is **low** |
| G11-11 | Given a path from the seed that passes through a Shared foundation (Config), then modules reached only through Config are not proposed |
| G11-12 | Given a module with an open AI card for Limits, when Find related runs for Markdown, then it is skipped and counted in the result line |
| G11-13 | Given a Find related card, when Approve is pressed, then one rulebook version adds the exact pattern with the F5 note, and that module's "How placed" says "Find related, confirmed by Admin" |
| G11-14 | Given a rejected Find related card, when Find related runs again for the same capability, then that card does not come back |
| G11-15 | Given an AI tag card, then "Why?" shows "AI says" and "Evidence from the code" separately |
| G11-16 | Given a module matched by a `*` pattern, then "How placed" says "Folder pattern (Admin)"; given an old approved tag with no date, it says "confirmed by Admin" with no date |
| G11-17 | Given the map at 1366 and 1920 px at levels 1, 2 and 3, then no label overlaps a bubble or another label (Playwright measure, as G6-14) |
| G11-18 | Browser tests tap only after the tap hook is set (W8); `test_click_on_empty_space_clears_the_focus` passes 5 runs in a row locally |
| G11-19 | AF-2 label scan passes on every new part |

## 4. Work test (for `docs/build-work-test.md`)

1. Open the capability map, open a capability, open a module. Walk 3 modules through callers and
   callees, then use Back 3 times and Top. The breadcrumb must always be right.
2. Hover over 3 bubbles at each level: the card must make sense without clicking.
3. Pick a capability with only 1 or 2 programs. Press **Find related programs**. Read 5 reasons:
   do they match what you know about the code? Approve 2, reject 1, run it again.
4. Open Browse modules: the "How placed" column must match what you did in step 3.
5. Show the walk (steps 1 and 2) to the director if he asks how the map changed.

## 5. Out of scope (candidates for later, only if Gian asks)

- Process flow screens and an "ask about the code" chat (those belong to CodeVision itself).
- A per-module knowledge card with "what is proven, what is not known" (needs one AI call per module).
- Requirement-to-code tracing with a cheap search first and the AI only for unclear cases.
- Keyword (BM25) search blended into Discover.
- A synonym list for Find related words.

## 6. Choices (D-x). DECIDED: the recommended option for all (Gian, 29 Nov 01:17)

- **D-A** Role colours at levels 2 and 3; capability colours stay at level 1.
- **D-B** Hover card in a fixed box (no floating tooltip, no JavaScript).
- **D-C** Find related walks 3 steps, both directions, with other capabilities and Shared foundations
  as walls.
- **D-D** Find related cards go to the same review queue; never saved by themselves.
- **D-E** "How placed" is worked out from the rulebook and the tag store; no new table.
- **D-F** Parked G9-c is fixed here, since G11 touches the same tests.
