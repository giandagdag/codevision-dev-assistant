# Upgrade I plan: architecture map in the charter, layer rules, conformance report, layer flags

Spec: `specs/upgrade-i.md` v1.0 (approved 8 Dec 2026). Branch `upgrade-i`, cut from `auto/phases-7-10`.
Commit subjects "I step N". Runs of at most 3 steps; each step has tests, a commit and a push
(`git push origin upgrade-i:upgrade-i`, never a bare push). Plan review first, code review after the last
step (max 3 rounds, results written at the end of this file).

Rules of the spec that hold in every step:
- The real architecture never enters the repo (spec section 0): only the made-up Harbour Loans demo
  (section 6) and a small demo SVG drawn from those words. No bank names in tests, fixtures, screenshots.
- G13 Part 0 (Z1 to Z5): no working function may break. Step 1 adds characterisation tests first
  (charter layout, edit mode, one version per save, Upgrade H impact report, Publish, rule undo, G12
  whole-version undo, Layer A findings) and they must stay green in every later step.
- No new library (XML by `xml.etree`, PDF by the existing standard library writer). No AI in Parts 1 to 3.
- Old data keeps reading: new Charter fields default to empty, so older versions open with "Not set".
- Labels and buttons come from constants (AF-2 label scan). Colours and fonts from `styles/`.
- No rules set means builds behave exactly as before (B5, UI-9).
- Never touch `main`, `.env`, STATUS.md, `ops/work_queue.json`.

Base (plan review Must fix 1): the branch was first cut at an old commit, so on 10 Dec the newest
`origin/auto/phases-7-10` (G12 to G14 merged, `specs/fix-g-13.md` present) was merged into `upgrade-i`.
The spec says "after G15"; no G15 commit is on origin yet. Open question 1 below asks Gian.

## Open questions for Gian (nothing below is guessed)
1. G15 is not merged. Build now on the G14 base, or wait for G15? (Spec line 9 says after G15.)
2. ANSWERED by Gian on 10 Dec (#141): option (a). Arch rules save at once with the charter; R5 only lists
   rule changes in the version summary. Parked for a later phase: an impact report for rule changes.
3. Map route: which `<version>` does a developer see, the active charter or the version the request is
   pinned to? Proposed: the active charter version, and the route is open to anyone who can open
   CodeVision (same as the charter page, which developers read).
4. Old charter version without a map: show the M5 text (proposed), since "Not set" is for the rules table.

## Steps
0. CLAUDE.md "Current phase" names Upgrade I in build (done in the first run)
1. Characterisation tests (Z2) for the areas this upgrade touches; they pass on today's code
2. Data: `ArchRules` and map fields on `Charter` (default empty), SVG checks (M1), label reader, R3 check,
   R4 text, rules problems check (R1, R2, R3, R4, UI-4, UI-5)
3. Saving: charter form reads the map upload and the rules tables, one version per save, change summary
   "Architecture map replaced", restore brings the map back (M1, M4, UI-2, UI-3)
4. Map route and charter screen: sandboxed iframe, CSP route, Open full screen, updated line, "No map
   yet" text, demo SVG file (M2, M3, M5, UI-1, UI-11)
5. Rules editor on the charter page (layers, components, allowed calls, gateway rules), the R3 warning
   shown on save, rule changes in the version summary (R1, R2, R3, R5, option A). Built 10 Dec
6. Placement and the break scan (no AI): module to component, AST import scan, break list (A1)
7. Architecture report job: right-hand job panel, saved run with rules version, "N fewer breaks", PDF,
   buttons on the charter page and the catalog (A2, A3, A4, UI-6)
8. Approach: "Where this goes" per planned file, dropdown, saved choice, enhance starts from placement,
   B5 line (B1, UI-7)
9. Builder prompt carries only the chosen layer's text (B2)
10. Layer A architecture warnings, no repair round, Ready with warnings, Tester report heading, Handoff
    PR summary lines (B3, B4, UI-8, UI-9)
11. AF-2 denylist check (`logs/arch_denylist.txt`, git-ignored, skipped when missing) (UI-10)
12. Finish: `docs/build-work-test.md` section (spec 7), smoke check addition, screenshots at 1366 and 1920,
    CLAUDE.md Current phase, full pytest, ruff, smoke check, code review, PR with `--body-file`

## Step 1: characterisation tests (Z2)
New `tests/test_da_upgrade_i_characterisation.py`. They record today's behaviour, no code change:
- `charter_view` has Purpose, the two pairs and Glossary in that order, editable and read only.
- Saving the charter through `save_from_form` makes exactly one new version.
- Upgrade H: Check impact output shape and Publish makes one version. Rule undo as it exists after G12
  (G12 W4-4 removed per-change Undo: the test pins what is there now, read from the merged code).
- G12 whole-version restore returns the old rulebook in full.
- Approach tab "Where this goes" absent, builder prompt text, Tester report label and Handoff PR summary
  with no rules set (so UI-9 is proven against untouched code).
- Layer A findings of `da_build_loop` for a known bad file stay the same (kinds, lines).
Reuse the fixtures the existing tests for those areas use. Check: the new file passes on the untouched code.

## Step 2: data and pure checks
- `da_rulebook_models.py`: `Layer`, `Component`, `AllowedCall`, `GatewayRule`, `ArchRules` (all default
  empty) and on `Charter`: `arch_rules: ArchRules`, `arch_map: str = ""` (SVG text, kept byte for byte),
  `arch_map_by`, `arch_map_at`. Charter size meter does not count them.
- Files are `src/pydantic_classes/da_rulebook_models.py` and `src/agents/da_arch_map.py`.
- Byte for byte (review Should fix): the upload (base64 data URL from `dcc.Upload`) is decoded to bytes;
  a file that is not UTF-8 is refused with a plain message, so `arch_map` text re-encoded equals the
  upload. A test shows bytes in equal bytes out (BOM kept).
- New `agents/da_arch_map.py`: `check_svg(raw_bytes)` checks in this order: size (5 MB), then
  `<!DOCTYPE` on the raw bytes, then UTF-8, then XML parse, then root `svg` (so no entity expansion can
  happen; a test fixes the order). Ends-in-.svg is checked by the caller. Plain messages, `map_labels(svg)` (every `<text>`), `compare_labels(svg,
  rules)` for R3, `rules_text(rules)` for R4, `find_arch_problems(rules)` (unknown layer ids, duplicate
  names, allowed call to an unknown layer).
- New `agents/da_arch_demo.py` holds the Harbour Loans demo rules (section 6) for tests and the demo.
- Tests: each refusal message; the 6 MB refusal; a good SVG passes and is untouched; R3 lists one extra
  label; R4 under 600 tokens (words x 1.4) and names every allowed call; old charter JSON loads.

## Step 3: saving and restoring
- `da_admin_forms._charter_from_form` reads `arch_map` (upload content) only; `arch_rules` is not read
  here until open question 2 is answered. Unchanged keys keep today's values.
- `da_admin_diff.flatten_rulebook` shows `charter.arch_map` as one line "Architecture map replaced",
  with no line diff over up to 5 MB (review Should fix); a test covers it.
- A bad SVG is refused with its message and nothing is saved.
- Remove saves an empty map with the change line "Architecture map removed"; `arch_map_by` and
  `arch_map_at` are stamped on upload from the signed-in Admin and the clock (SGT helper), cleared on
  Remove; a test each (plan review round 2 Should fix).
- Dash upload size: a 5 MB file is about 6.7 MB as base64; check `dcc.Upload max_size` and the server
  body limit allow it, with a test that a 5 MB file reaches `check_svg`. Record database growth (each
  version and each draft copies the map) next to the load-time measurement. One test that no prompt
  contains `<svg`.
- Measure rulebook load time with a 5 MB map and note it in the plan (review FYI).
- Restore already copies the whole rulebook (G12), so the map comes back; a test proves it.
- Tests: UI-2 (three refusals save nothing), UI-3 (one version; restore removes the map).

## Step 4: route and screen
- Review Must fix 2: `da_home_web_server.py` is home only and never copied to work, so the route lives
  in a new `src/web/da_charter_map_route.py` with `register_charter_map_route(server)`; the home server
  only calls it. Route `/da/charter/map/<version>.svg` with `Content-Type image/svg+xml`,
  `Cache-Control: no-store`, CSP `default-src 'none'; script-src 'unsafe-inline'; style-src
  'unsafe-inline'; img-src data:`; 404 when no map. Admin and developers may read it.
- `charter_view`: map card below Purpose, full width, `html.Iframe(sandbox="allow-scripts")`, 80vh, Open
  full screen link, updated date and Admin, M5 text, upload / Replace / Remove in edit mode.
- Demo SVG `src/data/da_arch_demo/harbour_loans.svg` (4 boxes, 3 arrows, one moving dot, one click card).
- Tests: header values, 404, iframe attributes with no `allow-same-origin`; Playwright UI-1 and UI-11
  through `tests/da_browser.py`, each with its own skip text "NOT proven: ..." when no browser exists.

## Answers from Gian (10 Dec) and the G15 base
- Q1: G15 is merged (PR #140). `origin/auto/phases-7-10` merged into `upgrade-i` on 10 Dec; conflicts only
  in CLAUDE.md "Current phase" and one import line of `da_home_web_server.py` (both sides kept).
  Regression after the merge: `tests/ops` 687 pass; `test_da_a*` 797 pass; `test_da_[b-f]*` 1036 pass,
  2 xpass; batches 4 and 5 run before code review.
- Q2 = option A: arch rules save at once with the charter (no draft, no Publish path, no impact report).
  R5 is met by the rule changes appearing in the version summary (G12) and the version diff.
- Q3/Q4: developers see the map of the version being viewed (the active one by default); a version
  without a map shows "No map yet". `charter_view(version)` and the route already do this.

## Step 5 (built, option A): rules editor, R3 warning, R5 summary lines
- `da_admin_forms.py`: `ARCH_TABLES` (arch_layers, arch_components, arch_calls, arch_gateway),
  `_arch_rules_from_form` (a table missing from the form keeps its saved rows; an empty row is dropped),
  `find_arch_problems` as a charter tab check, R3 lines added to the save warnings.
- `da_arch_map.map_rule_warnings`; `da_admin_diff._item_key` names allowed calls "L1 to L2".
- `da_admin_page._rules_card` (read and edit tables); callbacks `TABLES` and `TABLE_COLUMNS` carry them.
- Tests `tests/test_da_arch_rules_save.py` (7). Two pinned tests were updated for the planned new card.

## Steps 6 to 12
Detailed (tests and check per step) when each run starts and sent to `plan-reviewer` before building.

### Step 6 detail: placement and break scan (A1), `agents/da_arch_scan.py`, no AI
- Reuse, no second parser or reader (plan review): `da_rule_impact.read_modules` reads the files with the
  index skip rules, `da_rule_impact._imports` gives top-package imports with line numbers,
  `da_code_graph.file_module` maps path to module name, `da_admin_modules.modules_by_capability` does the
  capability placement (`fnmatchcase`, lower case), `da_admin_rebuild.source_folder` names the folder.
- `place_module(path, rules)`: the component whose `path_patterns` match; the first component in table
  order wins when two match; a module in the catalog capability named by a component's `capabilities` is
  the second choice; else None ("Not placed").
- `scan_breaks(files, rules)`: each file's imports; an import that resolves to another module in the
  folder is a call from the file's component to that module's component; it is a break when the layer
  pair is neither the same layer nor in `allowed_calls`. A pair where either side is Not placed is
  skipped and counted. A gateway rule is broken when a file whose component is not the gateway imports
  the external name (the whole top-level package, as `_imports` matches). An external written as a URL
  prefix is also found in string constants read with `ast`. Unparsable files are skipped and counted.
  Returns `Break(file, line, from_component, to_component, from_layer, to_layer, rule)`.
- Tests: placement by pattern, by capability, unplaced; an allowed call is no break; a forbidden call is
  one break with its line; a gateway break; a syntax error file is skipped; no rules gives no result.

### Step 7 detail: report job, saved run, PDF (A2, A3, A4, UI-6)
- `agents/da_arch_report.py`: `build_report(settings)` reads the sources with `read_modules`, places each
  module, scans breaks, returns placed and not-placed counts, break counts per layer pair (for example
  L0 to L2) and the break list; run saved as a JSON file under `index_dir` next to the index job runs,
  with `rules_version`.
- "N fewer breaks", "N more breaks" or "Same as last time" compares with the previous saved run.
- PDF by `da_pdf_writer.PdfReport`: file, line, from component, to component, rule broken.
- Job (A4) follows `da_rule_impact_job.py:302-322`: shared lock `_take_lock` and `running_since`, a new
  status mode "arch" read by `da_admin_job.step_title` and `progress_line`, and the refusal "another job
  is running". Buttons "Run architecture report" and "Download report (PDF)" on the charter page and the
  catalog (right-hand job panel).
- Tests: report on a fake sources folder, previous-run comparison (fewer, more, same), PDF starts with
  `%PDF` and names both components, button ids exist, refusal when no rules are set, refusal while another
  job runs, mode text in the panel. UI-6: a demo `services/` module imports `requests`, the report lists
  its file and line, and the download callback returns PDF bytes.
Step 12 `docs/build-work-test.md` says CodeVision's app must call `register_charter_map_route(app.server)`
at work, and the smoke check gets a line for the route. Key choices now:
- Placement and break scan are plain functions in `agents/da_arch_scan.py`; the report job reuses the
  index job machinery of Phase 11 fix 3 and the PDF writer of Upgrade H.
- Layer A warning is a new finding kind "architecture" that never counts as a repair round.
- Where this goes is stored on the request next to the plan; old requests show the "before Upgrade I" text.

## Run log, 10 Dec (steps 5 to 7)
- Plan review of steps 5 to 7: 1 Must fix (Break needs component names), fixed in the plan, built so.
  Should fixes applied: "Not set" text, reuse list, per-pair counts, job mode "arch", UI-6 test, Q2 text.
- Step 5 built (7 tests). Step 6 built: `agents/da_arch_scan.py` (7 tests). Step 7 built:
  `agents/da_arch_report.py`, `layouts/da_admin_arch_bar.py`, `callbacks/.../da_admin_arch_callbacks.py`,
  job mode "arch" in `da_admin_job.py` (7 tests). Runs are saved in `da_arch_reports/` next to the database.
- Still open from step 4: the upload / Replace / Remove control in edit mode (the charter form reads
  `arch_map_upload`, but no `dcc.Upload` is drawn yet) and the Playwright tests UI-1 and UI-11.
  Do these first in the next run (no question for Gian).
- Step 7 shortcut: the PDF download and the run note read the newest run only; the break list in the
  PDF is not limited (a large codebase with many breaks makes a long PDF).
- Relative imports are not followed by the scan (comment in `_targets`).
- Tests so far: `tests/ops` 687, `test_da_a*` 797, `test_da_[b-f]*` 1036 (+2 xpass) pass after the G15
  merge; new files run alone. Batches 4 and 5 run before code review.

## Run log, 10 Dec (second run: rest of step 4, then step 8)
- Rest of step 4 built and pushed (commit 03dea7e): `dcc.Upload` (id `{"type":"adm-upload","tab":"charter",
  "name":"arch_map"}`, `max_size=-1`, the 5 MB check stays in `check_svg`), a Remove map button (action
  `mapremove`, saves one version without the map), a callback that shows the chosen file name, `with_map_upload`
  (data URL to bytes, Admin id and Singapore time stamped). The file is read when Save is pressed, so one
  version holds the map with every other change; a redraw before Save (Add row) drops a chosen file.
  Tests: `tests/test_da_arch_map_upload_control.py` (7), `tests/test_da_arch_map_browser.py` (UI-1, UI-11 at
  1366 and 1920; a real browser exists here, all 3 pass). In UI-1 the browser refuses `document.cookie` inside
  the sandbox with a SecurityError (stronger than an empty text); the test accepts both. Demo SVG: text now has
  `pointer-events: none` so a click on the box label reaches the box (a real click bug found by UI-1).
  Regression: 551 admin and arch tests pass (`test_da_admin*`, `test_da_arch*`, `test_da_g12_w4*`).

### Step 8 detail: "Where this goes" (B1, B5, UI-7), no change when no rules are set
- Models (`da_approach_models.py`): `PlannedFile.component: str = ""` and `component_reason: str = ""`
  (the planner's pick and one line why), `ApproachState.placements: dict[str, str] = {}` (the developer's
  choice per planned file path). Both default empty, so old saved plans and state rows still load.
- New `agents/da_approach_placement.py` (pure functions):
  `placement_prompt_lines(rules)` returns "" with no rules (the prompt stays byte for byte as before, UI-9),
  else the R4 text from `rules_text` plus one instruction: fill `component` (an exact component name) and
  `component_reason` for every file. `clean_components(reply, rules)` blanks a name that is not a component
  (never trust the AI). `chosen_component(item, placements, rules)` returns the developer's choice, else the
  planner's, else for a modify file `place_module(path, rules)` (enhance starts from where the module lives,
  A1), else "". `where_line(rules, plan, placements)` gives the B5 texts: "no architecture rules yet"; "not
  agreed (request made before Upgrade I)" when rules exist and no file of the plan has a component.
- `da_approach_agent.build_prompt` appends `placement_prompt_lines(charter.arch_rules)`; `parse_reply` result
  goes through `clean_components` where the reply is accepted. No rules: both are no-ops.
- `da_approach_flow.choose_placement(settings, request_id, path, component, base_revision, now)`: step must be
  "review"; the path must be a planned file; the component must be one of the active rules' components (or ""
  to go back to the planner's pick); saved in `state.placements` through `_turn` (revision checked, stale
  refused like every other action).
- Screen (`da_approach_panel._file_plan`): a column "Where this goes" with a `dmc.Select` per file (id
  `{"type":"da-where","path":...}`) at the review step, plain text otherwise; the reason line under it; the
  B5 line above the table. A callback in the developer page callbacks calls `choose_placement`.
- Tests (`tests/test_da_approach_placement.py`): prompt unchanged without rules and carrying the rules text
  with them; clean_components blanks an unknown name; chosen_component order (override, planner, modify
  placed by pattern); where_line texts; choose_placement saves, refuses an unknown component, an unknown
  path, a wrong step and a stale revision; old state JSON loads; UI-7: view shows the dropdown with the
  planner's pick, the change is saved and read back on the next view; the Approach view with no rules has no
  dropdown and shows the B5 line.
- Plan review round 1 (1 Must fix, 4 Should fix) applied:
  - Rules come from the rulebook version the request is pinned to (the one the planner read,
    `da_approach_flow.py:1096`), in every place: prompt, `clean_components`, dropdown options,
    `choose_placement`, `chosen_component`. Never the active rulebook.
  - "Before Upgrade I": the pinned version has no rules but the active version has some. Then the B5 line is
    "Where this goes: not agreed (request made before Upgrade I)". No rules in either: "no architecture rules
    yet". Rules pinned and the AI left every component blank: each file shows "Not set" in the dropdown (this
    is not "before Upgrade I"). Tests cover all three.
  - Screen data: `ApproachView` gets `arch_components: list[str]` (names), `placements: dict[str, str]`
    (already resolved with `chosen_component`) and `where_line: str`, filled in `get_approach_view` from the
    pinned rulebook, with a test; the panel only reads them.
  - Enhance (A1): for a modify file on a non-new request the placement (`place_module`, with
    `by_capability` from `modules_by_capability`, path through `normalise_path`) comes before the planner's
    pick; the developer's override is always first; a test writes the path as the planner does.
  - `component` and `component_reason` get `max_length=TEXT_LIMIT`; `component_reason` is cut in
    `cut_reply` like `purpose` (G7).
  - With no rules `clean_components` blanks every component and reason; a test saves a no-rules reply
    carrying a component and reads it back empty.
  - FYI taken: the fake approach reply is left as is (demo mode shows "Not set" until the AI picks); noted.
- Not in step 8 (step 9 and later): the builder prompt using the choice (B2).

## Run log, 11 Dec (third run: step 8)
- Step 8 built: `agents/da_approach_placement.py`, `PlannedFile.component/component_reason`,
  `ApproachState.placements`, `ApproachView.arch_components/placements/where_line`,
  `da_approach_flow.choose_placement`, the prompt lines, `clean_components` in `parse_reply`, the
  dropdown column in `da_approach_panel`, and callback `handle_where` (registered last, so the pinned
  order tests hold). 16 tests in `tests/test_da_approach_placement.py`; approach, screen, agent, cut,
  models, characterisation and developer-page callback tests pass (about 260).
- Not tested: `handle_where` itself (needs a Dash context); the engine call it makes is tested.
- Step 8 note: `rules_text` lists layers, calls and gateway rules but not components, so
  `placement_prompt_lines` adds a "Components:" line with the names.

### Step 9 detail: the builder prompt carries only the chosen layer's text (B2)
- `agents/da_approach_placement.py`: `resolved_placements(approach, state_placements, rules, policy,
  new_program)` returns path -> component name (the one place that applies `chosen_component` with
  `modules_by_capability`); `da_approach_flow._placement_view` calls it instead of its own loop.
- `agents/da_arch_layer_text.py`: `layer_block(rules, component_name)` returns "" when there are no rules or
  the name is not a component; else a short section "Architecture: where this file goes" with: the component
  and its layer name, the layer's "owns" line, the layers it may call (from `allowed_calls`; "none" when
  there is none), and the gateway rules: for the gateway component "you are the only component that may
  call X", for any other component "never call X directly, go through Y". No other layer's text, never the
  SVG.
- `da_build_loop._Inputs` gets `placements: dict[str, str]` (default empty), filled in the loading block
  from `approach_state.placements` and the pinned charter rules through `resolved_placements`;
  `BuildContext` gets `placements` (default empty dict, frozen dataclass field with `default_factory`).
- `da_build_agent.build_code_prompt` appends `layer_block(context.charter.arch_rules,
  context.placements.get(path, ""))` after the guidance block. No rules or no choice: "" (byte for byte as
  before, UI-9). Only the code prompt carries it (the test and contract prompts do not, B2 says builder).
- Tests (`tests/test_da_arch_layer_text.py`): empty for no rules / unknown component; the text for "Loan
  service" has L1's owns line and "L1 to L2"; has no other layer's owns line (the Screens line is absent) and
  no `<svg`; gateway lines for gateway and non-gateway components; `build_code_prompt` with no placements is
  identical to the prompt built with no rules; with a placement it ends with the block; a run through the
  build loader fills `placements` (the existing build test fixtures, one test with rules published).

- Step 9 plan review: 0 Must fix, 2 Should fix applied (rules published before the request in the loader
  test; `BuildContext(placements=self.inp.placements)` named and the test reads the prompt), FYIs taken:
  `resolved_placements` keys by `normalise_path`, `layer_block` returns "" for a missing layer and sits in
  `da_arch_map.py` (no new module). The extra block counts toward `build_max_prompt_chars` (small).
- Step 9 built: `layer_block`, `resolved_placements`, `_Inputs.placements`, `BuildContext.placements`.
  Tests `tests/test_da_arch_layer_text.py` (7); build agent, loop, G15, golden, approach tests still pass.
  The loader test replaces `resolved_placements` by a fake to prove the wiring, because the scripted plan has
  no component pick; the real resolution is tested on its own.

### Step 10 detail: Layer A architecture warnings (B3, B4, UI-8, UI-9), no AI, no repair round
- Store in what exists: a warning is a line in the review's `zone_warnings` with the prefix
  `ARCH_PREFIX = "Architecture warning: "` (the same way a dropped wrong test is saved with
  `DROPPED_TEST_PREFIX`, `da_build_loop.py:1665`). So `compute_label` already gives Ready with warnings,
  and every later label recompute (Tester flow, senior actions, escalation return) sees it. Not passing
  and Unable to assess still win. No change to `compute_label`.
- `da_build_models.LayerAResult.warnings: list[LayerAProblem] = []` (code "W1" for a call between layers,
  "W2" for a gateway break). It is NOT part of `ok`, so no round is failed, no repair note is written, no
  Generator call is made for it, and Layer B runs. Old saved rounds load (default empty).
- `da_arch_scan.scan_breaks(..., chosen=None)`: `chosen` is path -> component name; a file whose path is in
  `chosen` with a known component name is placed there, else `place_module`. New
  `architecture_warnings(files, chosen, rules, by_capability, only)` runs `scan_breaks` on `files` (the
  other modules plus this round's files) and keeps the breaks whose file is in `only`; returns
  `LayerAProblem` lines like "line 4 imports requests directly. Calls to requests only through Partner link"
  (gateway) or "line 3 calls Loan store, but L0 to L2 is not an allowed call" (layer).
- `da_build_loop._layer_a`: only when the pinned charter has components; `files` = the reference source
  modules (`read_modules(self.reference / "src")`, read once per run and kept) with src/ stripped from
  keys, overlaid by `inp.code` texts and this round's `generated`; `chosen` = `inp.placements` (same key
  form). The path in a warning is the planned path.
- Final review: `da_build_loop` (near line 1665) adds one line per warning of the last round,
  `ARCH_PREFIX + path + ": " + text`, to the zones saved with the review.
- Tester report (`da_tester_panel.tester_report`): lines with the prefix are shown under their own heading
  "Architecture warnings" (constant `ARCH_HEADING`), not as loose orange lines; `da_tester_flow._summary`
  leaves them out of the banner text so the banner stays short.
- Handoff (B4): `da_handoff_facts` keeps them out of "Flag-for-review zones" and puts them in a new
  `SummaryFacts.architecture_warnings` (default empty); `da_handoff_summary` adds the block "Architecture
  warnings (accepted risks):" ONLY when there is one, so a build with no rules gives the same PR summary text
  as before (UI-9, pinned by the step 1 characterisation test).
- Tests (`tests/test_da_arch_build_warnings.py`): `architecture_warnings` for a gateway break, a layer break,
  an allowed call (none), a chosen component overriding the path pattern, a file not in `only`; no rules gives
  none; `LayerAResult` with warnings is still `ok`; UI-8 end to end: published rules (before the request),
  `resolved_placements` faked so the scripted file sits in the screen component and the module imports a
  forbidden layer (a fake reference module), the build ends with no repair round used for it, Layer B ran,
  label Ready with warnings, the Tester view lists the line under the heading; Handoff summary lists it as an
  accepted risk and has no such block with no rules; the old tests (build loop, tester, handoff) pass.
- Plan review round 1 (1 Must fix, 2 Should fix) applied:
  - Must fix: the Build tab Layer A box (`da_build_panel._layer_a_state`) reads `warnings` too. When `ok` and
    there are warnings the box says "Passed, N architecture warning(s)" in yellow (text from a constant
    `ARCH_PASSED_TEXT`); no warnings: unchanged. Test for both.
  - Should fix: the architecture lines go into BOTH the `compute_label` argument (`zones + wrong_tests`,
    near `da_build_loop.py:1668`) and `zone_warnings=` (near line 1683), but NOT into
    `tester.zone_warnings(zones)` and not into the check 7 row.
  - Should fix: `only` is every planned path (same key form as `chosen`), not this round's files, so a
    repair round that rewrites one file keeps the warnings of the others. Test: round 2 rewrites one file,
    the warning on the other file stays.
  - FYI taken: a required-result failure (`LayerAResult(problems=wrong)`, line 820) drops `warnings` on a
    failing round, with a comment saying why; check runs (Check my edits) get the warnings too (one test);
    path keys use the same helper form as `da_arch_report` (src/ stripped via one shared function
    `scan_key` in `da_arch_scan.py`, used by both); the Layer C box turning yellow is a stated side effect
    (checked in the UI-8 test).
- Plan review round 2: 0 Must fix, 2 Should fix applied: (1) `da_arch_report` is NOT changed: its keys are
  already relative to the source folder; in the build `read_modules(self.reference / "src")` has the same key
  form, and only the planned paths start with `src/`, so one small helper `scan_key` in `da_arch_scan.py`
  (`removeprefix("src/")`) is used by the build only; the warning line shows the planned path; a test that a
  `src/` planned file importing a reference module is resolved. (2) UI-8 end to end uses a GATEWAY rule whose
  external is a package the scripted fake code already imports, placed outside its gateway component, so
  there is no fallback; the layer break is a unit test. The exact warning words are pinned in one test.
  The `files` overlay reuses the filtered `current` dict of `_layer_a`.
- Risk to check in the build: the scripted fake build must not import a forbidden layer, so UI-8 uses a
  fake reference module and the placement fake; if the scripted code cannot be made to break a rule without a
  new script entry, the end-to-end test calls `_layer_a` of a prepared `_Run` instead and the final-review
  step is covered by a unit test of the line builder. Said in the plan then.

- Step 10 built (11 Dec): `da_arch_scan.architecture_warnings`, `scan_key`, `scan_breaks(chosen=)`;
  `LayerAResult.warnings`; `da_build_loop._architecture_warnings` (reference source read once per run);
  `ARCH_PREFIX`/`ARCH_HEADING` in `da_tester_review`; own heading in `da_tester_panel`; banner text leaves
  them out; Build tab Layer A box "Passed, N architecture warning(s)" (yellow); Handoff
  `SummaryFacts.architecture_warnings` and the block only when there is one. 12 tests in
  `tests/test_da_arch_build_warnings.py`, among them UI-8 (a gateway break through the full fake build: no
  failed round, Layer B ran every round, warning on the last round, line in the Tester report under the
  heading) and UI-9 (the same build with no rules has no warnings). The scripted build ends yellow already
  (round 3), so the label itself is proven by `compute_label` on its own, not by the end-to-end test.
  Regression: build loop/screen/view/agent, tester, handoff, senior actions, escalation tests pass (226).
- Not done in step 10: a test where a repair round rewrites only one file and the other file's warning is
  kept. The design checks every planned file each round (`only` = all planned paths), and the UI-8 build
  rewrites the file over 3 rounds, but there is no test for the two-file case.

- Step 11 built (11 Dec): `tests/test_da_arch_denylist.py` (UI-10). Reads `logs/arch_denylist.txt`
  (one word per line, `#` comments ignored), searches every `git ls-files` text file case blind. Two
  tests prove a hit is found and a missing or empty file gives no words; the real check skips with a
  plain message when the file is missing or empty. No denylist file exists here, so the real check was
  skipped (2 pass, 1 skip). Ruff clean.

## Run log, 11 Dec (fourth run: steps 11 and 12 part 1)
- Step 12 part 1 built: smoke check item 42 (`_run_arch_step`: demo SVG passes `check_svg`, demo rules have
  no problems, `register_charter_map_route` adds the map route), section "After the Upgrade I merge" in
  `docs/build-work-test.md` (names the `register_charter_map_route(app.server)` wiring at work).
  Smoke check passed.
- Full test batches after steps 4 to 11: batch 4 (`test_da_[g-q]*`) 896 pass. Batch 5 (`test_da_[r-z]*` and
  `test_d[!a]*`; the other two globs match no file): 1822 pass, 1 fail fixed: the pinned callback count in
  `test_da_workspace_screen.py::test_register_attaches_the_workspace_hops` is now 26 (step 8 added
  `handle_where` at the end); that file then passes alone (28).
- Still to do for step 12: batches 1 to 3 again, screenshots at 1366 and 1920, CLAUDE.md Current phase,
  code review, PR.

## Review results
(plan review and code review results are written here)

### Code review round 1 (11 Dec): 2 Must fix, 5 Should fix, 4 FYI
- Must fix 1 fixed: the map route CSP now ends with `sandbox allow-scripts`, so "Open full screen" is
  sandboxed too (test pins it). This changes the CSP text the spec gives; Gian to be told in the PR.
- Must fix 2 fixed: enhance placement uses `scan_key(normalise_path(path))` and the capability lists use the
  same form (`da_approach_placement.py`); test with a `src/services/x.py` path.
- Should fixed: UTF-16 DOCTYPE bypass (NUL bytes refused as not UTF-8, test); M5 no-map wording; demo SVG
  boxes now Loan screen, Loan service, Loan store, Partner link; spacing FYI reverted.
- Parked (specs/parked-items.md P43 to P45): exact "Architecture map replaced/removed" summary wording,
  missing characterisation pins, upload size cap, unlimited PDF break list, private lock imports.
- After the fixes: ruff clean; the 9 test files that touch the changes pass (86). Round 2 and the PR
  are still to do; the five full batches are to be repeated before the PR (last full run was green
  before these fixes, apart from the pinned count fixed in 12b).

### Code review round 2 (11 Dec): PASS, 0 Must fix, 2 Should fix (already parked), 3 FYI
- Full batches after the round 1 fixes: tests/ops 687 pass; test_da_a* 867 pass, 1 skip (denylist, by design);
  test_da_[b-f]* 1036 pass, 2 xpass; test_da_[g-q]* 896 pass; test_da_[r-z]* 1703 pass (the two other globs of
  batch 5 match no file, so pytest rejects them and they were left out). Ruff clean. Smoke check passed (item 42).
- Should fix (parked, Gian to accept in the PR): P43 exact "Architecture map replaced/removed" summary wording;
  P44 missing characterisation pins (Upgrade H impact report, rule undo, charter edit mode, Layer A findings).
- FYI: CSP text differs from spec M2 (tightened, PR tells Gian); placement test pattern `src/agents/*` uses the
  old path form (follow-up); upload size cap is P45.
