# Fix G11 plan: a map you can walk, Find related programs, how each program was placed

Spec: `specs/fix-g-11.md` v1.0 (approved). Branch `phase-g-fix-11`, cut from `origin/auto/phases-7-10`
after G10 (PR #124) was merged. Commit subjects "G11 step N". Runs of at most 3 steps; each step has
tests, a commit and a push. Build order as the spec says: Part 1, Part 2, Part 3.

Edge rules of the spec apply to every step: no new library, no AI call, no new table (only
`da_find_rejects.json` next to the index, plus `decided_at` on tag entries if missing); old tag files
still read; `dash_cytoscape` is imported in `layouts/da_capability_map_view.py` only; data stays plain
dicts in `agents/`; module paths from `src/` down, never a server path; colours and fonts from `styles/`;
labels, buttons and lines from constants (AF-2 label scan); fake data only. Never touch `main`.

Push: every push names the target, `git push origin phase-g-fix-11:phase-g-fix-11`. Never a bare
`git push`.

## Steps
0. CLAUDE.md "Current phase" (Step 0 below)
1. G9-c flake fixed first: tap hook wait in browser tests (W8, G11-18)
2. Role colours, size by links and the legend at levels 2 and 3 (W1, W2, G11-1, G11-2)
3. Status line at every level (W6, G11-7)
4. Two steps of users switch (W7, G11-8)
5. Walk history: trail, Back, Top and the real breadcrumb (W4, G11-4, G11-5)
6. Jump to module (W5, G11-6)
7. Hover card for module, capability and function bubbles (W3, G11-3 without "how placed")
8. `placed_by` and `decided_at` (H1, G11-16)
9. How placed shown: hover card, level 3 details, Browse modules column, level 1 line (H2, H3)
10. Find related: seeds and the walk with walls (F2, F3, F4, G11-9, G11-11)
11. Find related cards: confidence, why, clashes, audit (F5, F6, F7, F10, G11-10, G11-12)
12. Find related button, Approve note, Reject remembers (F1, F5 approve, F8, G11-13, G11-14)
13. Evidence line on AI tag cards and link cards (F9, G11-15)
14. Finish: label scan, docs (`docs/build-work-test.md`), screenshots at 1366 and 1920 px, measure test
    (G11-17, G11-19), full pytest, ruff, smoke check, code review (max 3 rounds), PR with `--body-file`

## Step 0: CLAUDE.md "Current phase" says Fix G11 in build (spec, plan, branch), G10 merged (PR #124).
Keep CLAUDE.md under 6,000 bytes (a test checks it).

## Part 1. A map you can walk

### Step 1 (W8): fix the G9-c flake
- Browser tests that tap the map first wait until `document.getElementById('da-map-graph')._cyreg.cy._daBg
  === true`, then tap. One shared helper in the browser test file; the parked G9-c test
  (`test_click_on_empty_space_clears_the_focus`) uses it; remove its park mark.
- Check: that test passes 5 runs in a row locally.

### Step 2 (W1, W2): roles, size by links, legend
- `agents/da_capability_map.py`: `HUB_MIN = 5`; node gets `role` ("focus", "hub", "nobody", "normal",
  "outside") and `size` = used by + uses within the view at levels 2 and 3 (min 1). Role from the module
  links; "Used by nobody" = no module uses it. Level 1 is unchanged (capability colour).
- `layouts/da_capability_map_view.py`: colour by role at levels 2 and 3 from `styles/` brand constants
  (new constants there), focus gets a thick border class; sizes use the existing `BASE_PX` and the 3x cap.
  Legend line under the map, role words from constants, shown only at levels 2 and 3.
- Tests: fake graph module used by 6 modules is Hub; module nobody uses is "nobody"; largest bubble at
  most 3x the smallest at level 2; legend words present; level 1 colours unchanged.

### Step 3 (W6): status line
- Pure function `status_line(view, state, ...)` in the layout file with the three texts of W6 using
  numbers from the view (level 1: capabilities and links shown of all; level 2: programs, links inside,
  links out; level 3: uses, used by, functions, shown). New output `MAP_STATUS_ID` in `show_map`.
- Tests: one per level with the exact text.

### Step 4 (W7): two steps of users
- Switch `MAP_TWO_STEPS_ID` "Show who is affected 2 steps away" (off by default), shown at level 3.
  `module_view(..., two_steps=False)` adds `impact_of` users of users as faded nodes with `dashed` edges
  and `lighter` role; same 300 cap and note. Status line adds "N modules affected within 2 steps".
  Stylesheet gets a dashed class for these edges (reuse `.also`).
- Tests: users of users appear lighter, edges dashed, count in the status line, cap kept.

### Step 5 (W4): walk history
- State gets `trail` (list of steps; a step is `{"cap","module"}`). A click on a caller or callee at level
  3 pushes the module left onto the trail and opens the new one. `go_back` pops the trail (module, previous
  module, capability, all). New `Top` button (`MAP_TOP_BUTTON_ID`) resets to `START_STATE`.
- `crumb_text` / new `crumb_steps` shows the trail: "All capabilities > Markdown > md_writer > md_utils",
  at most 6 steps, older as "...". Each shown step is a link (pattern id `da-map-crumb-step`) that jumps
  to it and cuts the trail there. Old state without `trail` still reads (default empty).
- Tests: G11-4 walk, Back, Back, Top; G11-5 eight steps show 6 with "..."; click on a step.

### Step 6 (W5): Jump to module
- `dmc.Select(searchable=True)` `MAP_JUMP_ID` listing every module name, `limit=50`. Picking opens level 3
  and pushes the current step onto the trail. Search box and hit buttons stay (hit button also pushes the
  trail). Select options come from the graph in `show_map`.
- Tests: G11-6, pushes trail, Back returns.

### Step 7 (W3): hover card
- `MAP_HOVER_ID` input `mouseoverNodeData` on the graph; one small state store `MAP_HOVER_STORE_ID` keeps
  the last hovered item and is cleared when the level changes. Fixed box top right of the picture
  (`position: absolute` inside the picture box). Text by a plain function `hover_lines(kind, ...)`:
  module (name, file path from `src/` down, capability, used by N, uses N, functions N, unresolved N,
  "Click to open"), capability (programs, links in and out, "Click to focus, double click to open"),
  function (name and module). The "How placed" line is added in step 9.
- Tests: lines per kind; cleared on level change; no absolute path.

## Part 3 first half (needed by the hover card and by Find related approve)

### Step 8 (H1): `placed_by` and `decided_at`
- New `agents/da_placed_by.py`: `placed_by(path, rulebook patterns, tag store)` returns
  `{"how": ..., "date": ...}` with the seven words of H1 as constants; wildcard pattern means "Folder pattern
  (Admin)"; exact pattern without a card means "Added by Admin"; open card names its source.
- Builder checks `da_admin_tag_cards.approve_card` / `approve_pairs`: if the tag entry does not already keep
  `decided_at` it is added (UTC ISO), `source` is kept. Shown in Singapore time via the existing
  `sgt` helper. Old entries without a date read "confirmed by Admin" with no date.
- Tests: all seven outcomes; old entry no date (G11-16); `decided_at` written on approve.

### Step 9 (H2, H3): shown
- Hover card line, level 3 details line "Placed by: ...", Browse modules "How placed" column, level 1 focus
  panel line "Placed: 4 by folder pattern, 3 AI tag, ...".
- Tests: each shown; G11-3 complete.

## Part 2. Find related programs

### Step 10 (F2, F3, F4): seeds and the walk
- New `agents/da_find_related.py` (plain code): `FIND_STEPS = 3`, `FIND_MAX = 30`, stop-word constants.
  `find_related(graph, tags_with_catalog, capability, capabilities)` returns candidates (module, steps,
  seed, direct seed links, matched words and where). Seeds = modules placed in the capability; none returns
  the "Assign one or two programs ..." line. Breadth first both directions; never walks through or proposes
  a module of a Shared foundation or another Business capability; candidates are unplaced or only carry an
  undecided proposal for this capability. Order: steps, seed links, words.
- Tests: G11-9, G11-11, order, words (name, function names, summary), walls.

### Step 11 (F5, F6, F7, F10): cards
- Each candidate becomes a review-queue card with `source: "find"`, confidence high/medium/low per F5,
  "Why?" text per F6, capped at `FIND_MAX`. A module with an open card for a different capability is
  skipped and counted; the result line text of F7. An open card of ours for the same capability is
  refreshed. Never saved by itself. Audit event `find_related_run` with counts only.
- Tests: G11-10, G11-12, refresh not double, audit has no code and no summaries.

### Step 12 (F1, F5 approve, F8): button, approve, reject
- "Find related programs" button on each capability in Admin → Capability catalog, disabled while another
  catalog job runs. Approve adds the exact pattern in one rulebook version with the note "Find related
  from <capability>: <path>, <N> step(s) from <seed>". Reject writes (path, capability) to
  `da_find_rejects.json` (like `da_cluster_rejects.json`); the next run skips it.
- Tests: G11-13, G11-14, button disabled while a job runs.

### Step 13 (F9): evidence on the other cards
- AI tag cards and code-link cards show "Evidence from the code" (plain code: linked programs, words) and
  "AI says" (the AI's own reason) separately under "Why?".
- Tests: G11-15.

### Step 14: finish
- AF-2 label scan on all new parts (G11-19); `docs/build-work-test.md` gets the spec's work test;
  Playwright measure at 1366 and 1920 px for levels 1 to 3 (G11-17) and screenshots; full pytest, ruff,
  smoke check; code review rounds written below; PR into `auto/phases-7-10` with `--body-file`.

## Plan review results
Round 1: 0 Must fix, 6 Should fix (taken in, SO-4), 5 FYI. Decisions:
- Step 1: the tap-wait helper lives in `tests/conftest.py` (or the shared browser helper) and is used at
  every map tap, including `test_da_admin_screens_browser.py` lines 154 and 184. Close the G9-c row in
  `specs/parked-items.md` (line 54).
- Step 5: the new Top button gets its own id (`da-map-top-button`); `da-map-top` is the "Top 3 links" switch.
- Step 3: `readable_view` gains a total-links count (for "18 of 42"); the capability count includes the
  foundation chips.
- Step 8 order of checks: an approved tag card beats "Added by Admin"; a wildcard pattern that matches
  gives "Folder pattern (Admin)"; an exact pattern with no card gives "Added by Admin"; a tag entry with no
  `source` is an AI tag.
- Steps 10 to 12 share one made-up test graph and catalog (`md_writer`, `md_utils`, a Config foundation,
  a Limits card) in a tests helper; used also by the level 2 and 3 measure in step 14 (several modules per
  capability).
- Step 11: a Find card is a tag store entry with `source: "find"`, `steps`, `seed`, `words`, and the
  undecided AI tag it covers under an `ai` key (like `write_suggestions`). A G6 links rerun must leave an
  open Find card alone (guard in `_is_untagged`, test).
- Step 12: Approve on a Find card uses the F5 note, not "AI scan: ..."; "Approve all high-confidence" does
  not include Find cards (a test for each). Reuse `add_admin_event` and the `LOCKED_BUTTONS` rule.
- Step 10 open points: Find related on a Shared foundation capability runs like any other (no special
  case); a module with a rejected AI tag counts as unplaced.
