# Fix G31 plan: show which agents read each other's results

Spec: `specs/fix-g-31.md` (v1.0). Branch `phase-g-fix-31`, cut from `origin/main` at fbc6f43 (G37 is merged,
PR #221). PR goes into `main`. Seven steps, commit subjects "G31 step N". A builder run does at most three
steps. Z1 to Z5 of G13 Part 0 apply. No new library. No step changes `ops/` or `.claude/`.

## Checks at branch start

**Z1, green before the start.** The full batches ran on this branch at 693fe44, where only the spec and this plan
differ from `main` (23 Dec): ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `[g-q]*` 1788
passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6367 passed, 2 skipped, 2 xpassed,
0 failed. Ruff clean, smoke check passed. R2 and R3 of G12 (`test_da_g12_every_page_opens.py`,
`test_da_g12_click_paths_browser.py`, `test_da_g12_w41_orders_browser.py`) are in the `[g-q]*` batch. Batch 5 is split in two by letter range for the
time limit. Batch 3 needs a longer time limit than the default 15 minutes.

**Z4, after every step.** Every step below ends with the same check: the six batches above (they hold R2 and R3), ruff and the smoke
check, all green, with the counts written into Results before the next step starts.

**Panel check against the code.** Every listed item exists:
- Enhance, impact card (`da_enhance_panel.py:295-331`): the callers table, the two-level users, the "could not be
  checked" text. Also there and not listed, so they stay: the summary line, "N more not shown" and the limits line.
- Capability map (`da_capability_map_view.py:452-507`): Back, Top, breadcrumb, search, Jump, filter, Map / Links view,
  sort, chips, panel, details, Show unassigned, Top 3 links, two steps, calls slider, Open, Clear focus, hover card,
  legend. Also there and not listed, so they stay: the search hits, the "N programs unassigned" line, the note and
  the status line. The note line gets the S4 sentence when the card changed (S4 names "the places in Part 4").
- Rule impact report (`da_rule_impact_pdf.py`): six pages, the Modules table with 9 columns, risk and reason. The report has
  no page of its own on the screen: `report.json` and the PDF are the report. So V5 changes the PDF and the saved rows.
- Build tab warnings (`da_build_panel.py:313`), handoff summary (`da_handoff_facts.py:161-167`), index job panel
  (`da_admin_index_panels.py:55` status line, `:91` progress, `:221` recent refreshes).
Nothing listed is missing.

**Z2, what already pins today's behaviour.** `test_da_code_graph.py`, `test_da_code_impact_graph.py`,
`test_da_capability_map*.py`, `test_da_g6_*.py`, `test_da_g11_*.py`, `test_da_rule_impact_*.py`, `test_da_enhance_screen.py`,
`test_da_enhance_discover.py`, `test_da_enhance_storage.py`, `test_da_index_builds.py`, `test_da_index_rollback.py`,
`test_da_build_code_index.py`, `test_da_delta_rebuild.py`, `test_da_admin_rebuild*.py`, `test_da_g5_run_rows.py`,
`test_da_g30_*.py`, `test_da_arch_build_warnings.py`. Step 1 adds the characterisation tests of T5.

## Choices this plan makes where the spec leaves room

1. **How the setting patterns and index paths are matched (S6).** The index folder is either CodeVision's `src` (paths like
   `harbour_flows/rate/flow_check.py`) or the folder above it (`src/harbour_flows/...`). Every agent file is saved under one
   name that always starts with `src/`: `src/` is put in front when it is missing. The setting patterns are matched on that
   name. The agent list is looked for at its full path under the index folder, then without `src/`. Screens match a
   saved link to an index file through `file_module`, which already drops `src/`, so both kinds of path meet there.
2. **Which files are read.** The files the index itself may read: skipped folders, secret-looking names, `da_` files and the
   Admin exclusions stay out. Files are found on disk, not in the piece list.
3. **What "K not clear" counts:** reads through a variable agent name, links whose field is not clear, clear reads in a file
   whose agent cannot be found, and agent files that do not parse. "N links between M agents" counts the saved links,
   the ones without a clear field included, and the different agents in them.
4. **The writes rule for "not clear".** In a step file every `return` must be empty, a constant, or a dictionary with only plain text keys whose
   result keys have the L2 shape. Other returns make the file "writes not clear", except in a helper: a function that
   the same file calls. A result key written in another way (`state["step_results"][...] = `, a named dictionary
   that holds a result key) makes any agent file not clear. A named inner dictionary counts only when it is set
   once from plain text keys and is afterwards only returned or read, so an `out["x"] = 1` makes it not clear.
5. **The reads rule for a local name.** A plain test (`if looked_up:`, `is None`, `in`, `not`) is no read of a field and gives
   nothing. A name passed on as a whole gives "field not clear". A name set more than once is not followed.
6. **Several files of one agent write the same field:** the writing file stays empty (L5). A reader then shows at every
   program of that agent that writes the field.
7. **"Agents that read this program's results"** for a step file: links to its agent whose field it writes, or where the field
   or its writes are not clear. For a workflow file: every link to its agent.
8. **S3 and G31-6.** With the standard off, S3 and T4 ask for a job panel line with the reason. That one line is the only
   difference with the standard off, because the spec names it. The line stands in the status line next to the
   buttons and in the run's row under Recent refreshes. An old run without it shows nothing.
9. **The command line build** (`python src\da_build_code_index.py`) has no rulebook. It removes the old links file, so old links can never stand
   next to a new index (S2, "together or not at all"), and says that Admin's rebuild reads them.
10. **Going back to an older build.** The links file is copied with each numbered build when it exists. "Use build K" puts it back,
    or removes the current one when build K has none. A build without it can still be used (S5).
11. **The card changed (S4).** The fingerprint covers every `agent_*` setting of the card. After a change the places in Part 4 show the
    sentence and still show the links of the last rebuild. Standard off in the active rulebook: nothing is shown.
12. **Which rulebook the screens use:** the active one, because the index is built with it. Only the build warning uses the
    pinned one (Q12).
13. **The map (V2 to V4).** Agent lines and the extra bubbles they need are kept in fields of their own in `MapView`, apart from
    `nodes` and `edges`. So sizes, roles, counts, the Top 3 cut, the slider and the status line cannot change. An extra
    bubble is drawn as small as the smallest one. At the top level a line shows only when both bubbles
    show. At level 2 and 3 a missing other end is added. An arrow points from the reader to the writer, like a call.
14. **The risk (V5).** Users for the risk = modules that use it directly + agents that read it directly. The reason names agents only
    when there is at least one, so all other reasons keep their words.
15. **Part 5 compares every planned agent file, not only those written in this round.** The Build tab and the handoff show the
    warnings of the last round, and a last round may rewrite only one file. The architecture warnings do the same.
16. **Part 5 without a links file:** no warning, as today (S5).

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, `da_capability_map_callbacks.py`, `tests/test_da_g11_hover_card.py`, new `tests/test_da_g31_pins.py` |
| 2 | new `src/agents/da_agent_links.py`, new `tests/test_da_g31_links.py` |
| 3 | new `src/agents/da_agent_links_store.py`, `da_build_code_index.py`, `da_admin_rebuild.py`, `da_index_builds.py`, `da_index_rollback.py`, `da_admin_index_panels.py`, new `tests/da_g31_demo.py` (shared demo), new `tests/test_da_g31_index.py` |
| 4 | `da_enhance_models.py`, `da_enhance_flow.py`, `da_enhance_panel.py`, `da_agent_links_store.py`, new `tests/test_da_g31_impact_card.py` |
| 5 | `da_styles.py`, `da_capability_map.py`, `da_capability_map_view.py`, `da_capability_map_callbacks.py`, new `tests/test_da_g31_map.py`, new `tests/test_da_g31_map_browser.py` |
| 6 | `da_rule_impact_risk.py`, `da_rule_impact_job.py`, `da_rule_impact_pdf.py`, new `tests/test_da_g31_report.py` |
| 7 | new `src/agents/da_agent_gone_fields.py`, `da_build_checks.py`, `da_build_loop.py`, new `tests/test_da_g31_gone_fields.py`, `specs/parked-items.md`, new `docs/g31-*.png` |

This plan changes in every step. **Not in any commit:** `docs/g16-card-*.png` and `docs/g36-full-list-1366.png` (browser
tests rewrite them), `ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. Part 1: the hover bug, and the pins
1. `CLAUDE.md` Current phase: G31 in progress; G37 (PR #221) and G36 (PR #220) as the merged ones; G35 goes.
2. Red first: a test that calls the registered hover callback for a module, a capability, a function and an unknown bubble.
   It checks that two values come back and that the second is the scope. The failing run goes into Results. Then H1:
   the last line of `show_hover` returns the lines and `scope`.
3. Characterisation tests (T5) on the Harbour demo folder as an index: the code links, Find related programs, the cluster
   suggestions, the three map levels and the impact risk. Step 3 runs them again with agent links saved.

Callers: `show_hover` (`da_capability_map_callbacks.py:195`) is a Dash callback; nothing else calls it.
`test_da_g11_hover_card.py:46` only registers it and needs no change.

Check: the new tests pass; G31-1.

### Step 2. Part 2: read the links (L1 to L6)
`da_agent_links.py`, plain `ast`, no files and no index:
1. `file_writes(tree, policy, strict)`: the fields per agent and whether the writes are clear (L2, choice 4).
2. `file_reads(tree, names, policy)`: found reads (agent, field or empty, line) and the count of variable agent names
   (L3, L4, choice 5). Result keys that are also reserved state keys are left out (L6).
3. `file_agents(texts, entries, policy)`: the agents of every workflow and step file. It parses each workflow once, because
   `agents_using_step` parses all workflows again for every step file.
4. `read_links(texts, entries, policy)`: links (L5, L6), the writes per file, the "not clear" count and the disagreements (L7,
   with the prerequisites read by `_needs` of `da_agent_list`).

Callers: no existing function changes. Used as they are: `agent_entries`, `agent_for_module`, `dotted_module`,
`_imported_modules`, `_needs`, `matches_any`, `normalise_path`.

Tests: T1 (each shape and its unclear twin, and a text that only equals an agent name), T2 (two agents in one folder; one step
file of two agents), own results, reserved keys, L7 (a) and (b), a file that does not parse, and the Harbour demo files:
RATE_CHECK reads `rate` from RATE_LOOKUP.

### Step 3. Part 3: save them with the index (S1 to S6)
1. `da_agent_links_store.py`: `make_links(texts, policy)` gives the data with its line or its reason (S3), `card_fingerprint(policy)`
   (S4), save, and `load_links(directory)` (None when missing or damaged). It imports nothing from `da_build_code_index.py`, which
   imports the store.
2. `da_build_code_index.py` finds the files (`_agent_texts`, choices 1 and 2), because the index's own skip rules live there. So no
   circular import.
3. `build_index(..., agent_policy=None)`: works the links out after the code links in Full and Delta, and hands them to `_save`, which
   writes them next to the other files with the same `.new` then replace habit. The call to itself at line 141 passes the policy on.
   `BuildSummary` gets `agent_line`. What happens to the links file at a saved rebuild:

   | Case | Links file | Line |
   |---|---|---|
   | Links worked out | replaced | the numbers |
   | Policy given but no links (standard off, list not found, list broken, no PyYAML) | replaced by one without agents and links, with the reason and the fingerprint | the reason |
   | Reading fails in a way nobody expected | the same, with the kind of error | the reason |
   | The links file cannot be written | the old one is removed, the index is still saved | the reason |
   | No policy (command line) | the old one is removed | says that Admin's rebuild reads them |

   So links of an earlier rebuild never stay. A rebuild that is not saved leaves every file as it was.
4. `_run` in `da_admin_rebuild.py` passes `policy` and keeps `agent_line` in the run row. `rebuild_status` and `recent_refreshes` show it.
5. The builds: `OPTIONAL_COPY_NAMES` in `da_index_builds.py`, used by `save_build`, `_drop_old_copies` and `roll_back` (choice 10).

Callers: `build_index`: `da_build_code_index.py:141, :213` and `da_admin_rebuild.py:123` change; `da_smoke_check.py:374`,
`test_da_admin_rebuild.py:53, :60`, `test_da_build_code_index.py:29-91`, `test_da_delta_rebuild.py:33, :98, :107`,
`test_da_code_index_search.py:21`, `test_da_discover_flow_start.py:217` need no change (the argument has a default).
`_save`: `da_build_code_index.py:163` only, changes. `BuildSummary`: made in `da_build_code_index.py:130, :145, :154, :164`, the last one
changes. `rebuild_status`: `da_admin_index_panels.py:157`, `da_admin_page_callbacks.py:1106`, `test_da_admin_rebuild_screen.py:46`,
`test_da_g5_run_rows.py:20`, no change. `recent_refreshes`: `da_admin_repo_tab.py:157`, `test_da_g5_run_rows.py:36`,
`test_da_g_review_fixes.py:76`, no change. `save_build`: `da_admin_rebuild.py:171`, no change. `roll_back`:
`da_admin_builds_callbacks.py:33`, `test_da_index_rollback.py:54-106`, no change. `COPY_NAMES`, `has_copy`: unchanged.
`start_rebuild` (`da_admin_page_callbacks.py:1093` and the nightly job, `da_admin_scheduler.py:38`) already gets the active policy, no change.

Tests: T3, T4, T5 again with links saved, S6 with both kinds of index folder, the fingerprint, every row of the table above
(a good build first, so that old links are there), a build that is not saved keeps the old links file, build copies and going
back (with and without links). G31-2.

### Step 4. V1: the impact card
1. `shown_links(directory, policy)` in the store: the data and the S4 sentence; nothing when the standard is off, the policy or
   the file is missing. `links_of(data, path)`: the agents of a program, the links it reads and the links that read it (choice 7).
2. `ImpactResult` gets `agent_lines: list[str]` and `agent_note: str`, both empty by default, so old saved results open. `impact_for_record` fills
   them with the active rulebook. `impact_card` shows the part only when one of them is filled.

Callers: `impact_for_record`: `da_discover_flow.py:320`, no change. `ImpactResult`: made in `da_impact.py:48, :61`; field of
`DiscoveryResult` in `da_discovery_models.py:117`; saved in `db_tbl_da_discovery.py:118`; **old saved results are read in
`db_tbl_da_discovery.py:243`**, which fills missing fields with their defaults; read by `da_discover_flow.py:385` (audit
numbers) and `da_impact.py:231` (chat line), which use `rows`, `more` and `available` only; and the tests `test_da_code_impact_graph.py:80, :82`, `test_da_enhance_approach.py:117`,
`test_da_enhance_screen.py:187, :204`, `test_da_enhance_storage.py:184`, no change (defaults). `impact_card`:
`da_developer_assistant_page_callbacks.py:392` and the same tests, no change. The AI prompt (`da_approach_agent.py:290`), the zone check
(`da_approach_checks.py:341`), the build (`da_build_loop.py:460`), the safety net (`da_safety_net_flow.py:197`) and the
handoff (`da_handoff_facts.py:234`) read `rows` and `available` only, so nothing changes there.

Tests: T6 for the card (with links, without, switched off, field not clear, card changed, standard off), an old saved
result without the new fields read back through `db_tbl_da_discovery.py:243`. G31-3.

### Step 5. V2 to V4: the map
1. `da_styles.AGENT_LINK`, one new colour that no role uses. A dotted line style, the legend entry.
2. `MapView.agent_edges` and `MapView.agent_nodes`; `add_agent_links(view, graph, tags, data, state, switch_on)` in `da_capability_map.py` fills them
   (choice 13). `_elements` draws them. `legend_view(state, agent_lines=False)` adds the entry.
3. The switch "Show agent links", off at the start, in a box that is hidden when there is no agent data (V6). `show_map` gets the
   switch as an input and the box style as an output, in all three of its answers (`:245` another page, `:252` the Links view,
   `:275` the picture). The S4 sentence goes to the note line.
4. `hover_lines(..., agent=())`: the agent lines of a module go before "Click to open".

Callers: `MapView`: `da_capability_map.py:100, :101, :116, :278, :316, :321`, `test_da_g11_map_roles.py:106`,
`test_da_g11_placed_shown.py:35`, no change (defaults). `_elements`: `da_capability_map_view.py:449`, `test_da_g11_map_roles.py:81, :88`,
`test_da_g11_two_steps.py:24`, no change. `legend_view`: `da_capability_map_callbacks.py:278` changes,
`test_da_g11_map_roles.py:110, :112` no change. `hover_lines`: `da_capability_map_callbacks.py:206` changes, `test_da_g11_hover_card.py:26-40`,
`test_da_g11_placed_shown.py:33` no change. `show_map` is a callback with no other caller. `map_shell`: `da_home_web_server.py:157`,
`test_da_capability_map_page.py:36, :47, :89, :130, :143`, `test_da_admin_label_scan.py:194`, `test_da_g11_hover_card.py:45`, no change:
the switch goes inside the existing switch bar, so the shell's own list of children stays the same (`:130` reads it), and no
callback is added (`:145` counts five). `pick_view`, `render_map`, `module_view`, `status_line`, `links_table`: unchanged.

Tests: T6 for the map (off, on, level 3 without the switch, switched-off agent, no agent data, the Links view, another page), V4 (all numbers equal with
and without lines), T9 in a browser at 1366 px with the hover card and no console error. G31-1, G31-4.

### Step 6. V5: the rule impact report
1. `risk_for(change_kind, users, zone="", agents=0)` (choice 14). `module_rows(..., agent_links=None)` adds `agent_readers`, the number of different agents
   that read the module. Without agent data the key is not in the row.
2. `build_report` loads the links with the active policy and adds the S4 sentence to the report as `agent_note`.
3. The PDF gets the column "Agent readers" only when the rows have the key, with column widths that still add up to 100. The
   S4 sentence goes to the Notes page.

Callers: `risk_for`: `da_rule_impact_risk.py:113` changes, `test_da_rule_impact_risk.py:28-39` no change. `module_rows`
(this file): `da_rule_impact_job.py:185` changes, `test_da_rule_impact_risk.py:83` no change; the function of the same name in
`da_admin_modules.py` is another one. `_row`: `da_rule_impact_risk.py:98` only, changes. `MODULE_COLUMNS` and `_module_rows` of the PDF:
`da_rule_impact_pdf.py:115` only, changes. `build_pdf`: `da_rule_impact_job.py:240`, `da_smoke_check.py:333` (its report has no rows and no new
key), `test_da_rule_impact_pdf.py`, no change: an old report has no such key and gives the same PDF. `build_report` (this file; the test
report has another function of that name): `da_rule_impact_job.py:257`, no change, it hands the report on. The saved shape: `save_report`
(`da_rule_impact_job.py:263`, `test_da_rule_impact_job.py:123, :126`) writes what it gets, and `read_report` (`:85, :96, :105`,
`test_da_rule_impact_job.py:150`) reads only `published_version`, `base_version` and `draft_id`, no change. `estimate`: unchanged, so hours do not change.

Tests: T6 for the report and the PDF (with links, without, switched off, an old report), the risk goes up at 5 users and agents
together, the reason in words, hours equal, all column widths add up to 100.

### Step 7. Part 5, then the finish
1. `da_agent_gone_fields.py`: `gone_field_warnings(files, context)` (W1 to W3, choices 15 and 16). Before = the agent files without the files this
   request creates, with `start_texts` on top. After = the agent files with this round on top. Readers = the links read fresh from
   "after", and the saved links of files that are not in "after".
2. `LayerAContext.agent_links: dict | None = None`; `check_layer_a` adds the lines as warnings with the new code A14, only
   when the pinned policy has the standard on (W5). `_layer_a` in `da_build_loop.py` loads the file only then.
3. The denylist check (`test_da_arch_denylist.py`, `test_da_g30_demo.py`) on everything this branch adds. When `logs/arch_denylist.txt` is not on this
   machine those two tests skip; then a text search over the new files for anything that is not a Harbour name, and the PR body says that the list was not there.
4. Screenshots at 1366 px (`docs/g31-*.png`, Harbour names only), parked items, full batches, ruff, smoke check, code review with
   the Z5 question, PR.

Callers: `LayerAContext`: `da_build_loop.py:1158` changes; the tests that make one (`test_da_build_checks.py:49, :272`,
`test_da_g21_exit_scan.py:110`, `test_da_g30_*.py`, `test_da_g3_installed.py:20`, `test_da_refine_merge.py:205`) no change (default). `check_layer_a`:
`da_build_loop.py:1168` and the same tests, no change. `_layer_a`: `da_build_loop.py:855, :1382, :1409`, no change. Readers of the
warnings: `da_build_panel.py:313`, `da_build_loop.py:1826` (review and handoff), no change.

Tests: T7, T8, W3, a warning that stays when the last round rewrites another file, a second build after Refine ("before" is then the newest
known text of the file, `da_build_loop.py:436-442`), the round's result and the Generator's repair note do not change. G31-5, G31-6, G31-7.

## Known limits (for the PR body)
- A result passed on through a second local name, a helper or a class is not followed (spec, out of scope). A read written as
  `(state.get("step_results") or {}).get(...)` is not one of the shapes in L3, so it is not found.
- A result that is changed through a copy or a loop variable is not seen as a write.
- With the standard off there is one new line in the job panel, the reason that S3 asks for (choice 8).
- What "K not clear" counts (choice 3): a link without a clear field is in N and in K.
- A warning on this path makes the review label "Ready with warnings", like every other agent warning since G30
  (`da_build_loop.py:1825-1830`). It never makes a round fail.

## Results
- **Plan review round 1: CHANGES NEEDED, 5 Must fix, 3 Should fix, 5 FYI.** All taken: the full batches ran before any code change
  and run after every step (Z1, Z4); the missing callers of `build_pdf`, `build_report`, `map_shell` and `ImpactResult` are listed;
  step 3 has a table of what happens to the links file, a failed write included; the denylist check is in step 7; the
  circular import, the three answers of `show_map` and the notes for the PR body are written down.
- **Plan review round 2: APPROVED, 0 Must fix, 0 Should fix, 5 FYI.** Taken: `format_impact` (`da_enhance_agent.py:160, :187`) is one more
  reader of the impact rows, and it reads `rows` only (step 4, no change); a test that the legend entry also shows at the top level
  (step 5); the red test of step 1 goes into `tests/test_da_g11_hover_card.py`; two lines for the PR body: a result saved by G31
  cannot be read by code from before G31, and an index whose links file could not be written is saved without links (S3 before S2).
- **Step 1 red first** (`tests/test_da_g11_hover_card.py`, source of `main`): 4 failed, 3 passed. For a module
  `AssertionError: assert (7 == 2)`: the callback gave its 7 lines where Dash expects 2 values. For a capability `assert (4 == 2)`; the
  function and the unknown bubble failed at the same line. **Green after the fix:** 7 passed.
- **Step 1, how it was built where the plan left room.** `tests/da_g31_demo.py` came one step earlier than the touch list says, because
  the pins need the same made-up catalog. `tests/test_da_g31_pins.py` holds the numbers of today in `check_today`, so step 3 can check them again.
- **Step 1, full batches on e1f69ec (23 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed;
  `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 976 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6372 passed, 2 skipped, 2 xpassed, 0 failed (5 more than before, the new tests). Batch 4 is now split in two for the time
  limit. Smoke check passed. Builder's mistake: ruff found one line of 101 characters in the new pin file, and the commit went in with it.
  The next commit wraps that line.
- **Step 2 checks:** new `tests/test_da_g31_links.py` (T1, T2, L1 to L7), 58 tests. New behaviour, so there is no red-first run. All passed in the first
  run. Ruff clean.
- **Step 2, how it was built where the plan left room.** (1) The same field read twice in one file is one link, at its first line. (2) A held name
  that is only tested (`if found:`) still gives one "field not clear" link, at the line that sets it, because the agent is read there.
  (3) `.items()` and `.values()` on a result key count as one "not clear" read, because agents are read there without a name.
  (4) A step file that passes its inner dictionary to another function is "writes not clear": that function could change it.
- **Step 2, full batches on ec5b2d7 (23 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed;
  `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1034 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6430 passed, 2 skipped, 2 xpassed, 0 failed (58 more, the new tests). `tests/test_da_smoke_check.py`, which runs the smoke check, passed again
  on its own (16 passed).
- **Step 3 checks:** new `tests/test_da_g31_index.py` (T3, T4, T5, S1 to S6, every row of the table in step 3, going back to a build), 27 tests. New
  behaviour, so there is no red-first run. All passed in the first run. The older tests around the index build, the numbered builds and
  the job panel: 113 passed. Ruff clean.
- **Step 3, how it was built where the plan left room.** The links file is replaced right after the index files, by `save_links` in `build_index` and not inside `_save`:
  when saving the index fails, the old links stay next to the old index. The links are worked out before that, so the moment between the two is short.
- **Step 3, full batches on 6cc160c (23 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed;
  `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1061 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6457 passed, 2 skipped, 2 xpassed, 0 failed (27 more, the new tests). Ruff clean, smoke check passed.
- **Step 4 checks:** new `tests/test_da_g31_impact_card.py` (T6 for the card, V1, G31-3, G31-6, an old saved result), 13 tests. New behaviour, so there is no
  red-first run. The first run had 2 failures, both mistakes in the new tests: they expected the starter rulebook to have the
  standard off, and it is on. With the tests corrected: 13 passed. No source line changed for it.
- **Step 4, how it was built where the plan left room.** (1) "Switched off" stands behind the name of the agent that is off, reader or writer. (2) The
  S4 sentence shows on the card of every program after a change of the card, because the new card may make any program an agent file.
  (3) An active rulebook that cannot be read gives no agent part and never stops Discover.
- **Step 4, full batches on 096fd82 (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed;
  `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1074 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6470 passed, 2 skipped, 2 xpassed, 0 failed (13 more, the new tests). One browser test was flaky and passed on its retry:
  `test_da_g37_browser.py::test_t6_edit_on_a_tab_that_was_just_built[Edit]` (the Admin page, not touched here). Ruff clean, smoke check passed.
- **Step 5 checks:** new `tests/test_da_g31_map.py` (T6 for the map, V2 to V4, V6, S4, G31-4), 24 tests, and `tests/test_da_g31_map_browser.py` (T9,
  G31-1), 1 test at 1366 px with no console error. One test helper asked for tags without a graph and was corrected.
- **Step 5, a mistake the browser test found.** With the switch left on, the agent line went away when a program was opened from its capability:
  `TimeoutError: Page.wait_for_function: Timeout 20000ms exceeded` in `wait_agent_lines(page, 1)` (1 failed). Cause: the
  lines had the numbers a0, a1, and cytoscape cannot move the ends of a line whose id it already draws. An agent line now has an id made of its two
  ends. Green after that: 1 passed. The older code lines have the same kind of numbers (`e0`, `e1`), so they can go missing in
  the same way. That is older than G31 and is not changed here: it goes to the parked items in step 7.
- **Step 5, how it was built where the plan left room.** (1) `links_of` gives a workflow the reads of its whole agent, because the reads stand in its step
  files. So an opened workflow shows its lines and its hover card says what the agent reads. (2) A writer without one known file is shown at the
  workflow of its agent. (3) At level 3 the switch also shows the lines between the other bubbles in the picture. (4) At level 2 an outside
  module is shown as its capability, like the code links. (5) The switch box hides when there is no link at all, because the switch would then do
  nothing. (6) `test_da_g11_hover_card.py` replaces `agent_data`, so it never reads the index folder of this computer.
- **Step 5, full batches on 5c439a8 (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed;
  `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1099 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6495 passed, 2 skipped, 2 xpassed, 0 failed (25 more, the new tests). Ruff clean, smoke check passed.
- **Step 6 checks:** new `tests/test_da_g31_report.py` (T6 for the report and the PDF, V5, V6, S4, G31-6), 11 tests. New behaviour, so there is no
  red-first run. All passed in the first run, with the older report tests (46 passed together). Ruff clean.
- **Step 6, how it was built where the plan left room.** The column shows when the saved links hold agents, also when no agent reads another one
  (the number is then 0). `agent_note` is in `report.json` only when there is a sentence, so a report without agent data is the same as before G31.
- **Step 6, a hanging browser test found and corrected.** The second part of batch 4 passed the 30 minute limit and was stopped. It hung in
  `tests/test_da_g31_map_browser.py` (new in step 5), which also hung in two repeat runs. Cause, found by timing each part: the
  test sent its mouse events with `page.evaluate("() => node.emit(...)")`. That gives cytoscape itself back, and Playwright then copies that whole
  object: 21.6 and 24.9 seconds for the two calls, and sometimes it never ended. It is not the app: a frame with the dotted line takes 17 ms, the
  same as without it. The test now gives nothing back. Ten repeats: 10 passed in 67 seconds (one run took about 110 seconds before).
  The older map tests use the same call. They are not changed here: parked item G31-b.
- **Step 6, full batches (24 Dec), source of 06d9180:** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 817 passed;
  `g[!0-2]*` with `[h-q]*` 1109 passed, 1 skipped, run without `test_da_g31_map_browser.py`, and that file 1 passed on its own after the correction;
  `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6506 passed, 2 skipped, 2 xpassed, 0 failed (11 more, the new
  tests). Ruff clean, smoke check passed.
- **Step 7 checks:** new `tests/test_da_g31_gone_fields.py` (T7, T8, W1 to W5, choices 15 and 16, two whole builds, G31-5), 18 tests. New behaviour, so there
  is no red-first run. The first run had 1 failure, a mistake in the new test: the scripted build tests fake no model call, which G30 T2
  asks for when the plan holds a step file, so the build stopped at its tests. That check is off in this test now. 18 passed. Ruff clean.
- **Step 7, how it was built where the plan left room.** (1) `gone_field_warnings` gets plain values and not the `LayerAContext`, because
  `da_build_checks.py` imports it. (2) An agent that is not in the agent list of now, or a list that cannot be read, is taken from the saved links. So a
  renamed agent does not hide a reader. (3) The W3 line shows only when another agent reads the field, because it stands in the place of the "gone" line.
  (4) "Switched off" stands behind the name of a reader that is off (Q5). (5) A lost field counts by the agent name in the code, so a step
  file that no workflow imports any more still counts as a writer. (6) The warning stands at the first file that wrote the field before.
- **Step 7, full batches on 5a51bff (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1067 passed, 2 xpassed, 1 failed (see the next
  line); `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1128 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6523 passed, 1 failed, 2 skipped, 2 xpassed. Ruff clean, smoke check passed.
- **Step 7, the one failure:** `test_da_fake_onprem_server.py::test_wrong_key_gives_the_plain_401_message`. The client made one extra try
  (`assert [2] == []`). The pretend AI server on this computer sent 401 both times, so the first answer probably got lost on the way; that is not
  proven, because the client does not log the kind of error. This branch changes neither the client nor that server, and the test passed in every
  earlier run of this batch in this plan. The whole file run again: 23 passed. So it is a flaky test, seen before: parked item G36-b.
- **Step 7, screenshots** (made-up data, 1366 px wide): `docs/g31-impact-card-1366.png`, `docs/g31-map-agent-links-1366.png`,
  `docs/g31-map-hover-card-1366.png`. They were taken once by a file that is not in git, so a test run does not write over them. The PDF page with the new
  column was looked at too: all ten columns fit.
- **Code review round 1: FAIL, 1 Must fix, 1 Should fix, 4 FYI.** Z5 question: no working function broke, on the listed panels or outside them.
  - Must fix (`_other_write`): a local dictionary that is filled from a read of another agent's result made the whole file "writes not clear". Red first:
    7 failed, 82 passed, for example `test_a_local_dictionary_filled_from_a_read_is_no_write` with `At index 1 diff: False != True`, and in a build
    `'Could not check whether RATE_LOOKUP still writes rate.' != 'rate is gone from RATE_LOOKUP, but RATE_CHECK still reads it ...'`. Cause: every name and
    index inside the changed expression was searched for a result key. Now only the dictionary that is changed counts, followed through its own
    chain and local names (`_is_result`). This also finds a write through two local names, which was missed before.
  - Should fix: a reader whose workflow is not in the workspace was forgotten (one of the 7 red tests). Its agents now come from the saved links,
    but only agents whose workflow cannot be read here. So a step file that its workflow stopped using still gives no warning. Callers:
    `read_links` in `da_agent_links_store.py:60` needs no change (the new argument has a default), `da_agent_gone_fields.py` passes it.
  - FYI, taken: `load_links` also checks the agent and file entries; the lost space in `REQUEST_COLUMNS` is back; parked item G31-c went into G36-b.
  - FYI, noted: the agent list file itself is read without the exclusion check of choice 2. An Admin names that one file on the Agent standard
    card, so an exclusion pattern does not take it away.
  - Green after the fixes: 173 passed in the eight files around it. Ruff clean.
- **Code review round 2: FAIL, 1 Must fix, 1 Should fix, 3 FYI.** Z5 question: nothing broke. The round 1 findings are fixed, but both fixes were too narrow.
  Red first for both: 6 failed, 90 passed (`assert True is False` for five write shapes, and `assert [] == [(...)]` for the shared step file).
  - Must fix (`_is_result`): `out = state.get("step_results") or {}` followed by `out["RATE_LOOKUP"] = ...` counted as clear, so a build could say that a field
    is gone while the code still writes it. Now every value the changed dictionary can come from is followed: both sides of `or`, both answers of
    `a if b else c`, `:=`, and each value of a local name that is set more than once (this last shape was missed before round 1 too).
  - Should fix (`file_agents`): a step file shared by two agents forgot the agent whose workflow is not in the workspace. The saved agents whose
    workflow cannot be read here are now always added, not only when no agent was found.
  - FYI: a result changed through a copy or a loop variable is not followed (known limit). The batches on the last commit follow after round 3.
  - Green after the fixes: 174 passed in the seven G31 files without a browser. Ruff clean.
- **Code review round 3 (the last): FAIL, 1 Must fix that is missing evidence and not a code fault, 2 Should fix, 1 FYI.** Z5 question: nothing broke.
  - Must fix: the full batches had not run on the last code. They run on the commit with the two fixes below; the counts follow under this point. The reviewer
    wrote that this needs no new review round when they are green.
  - Should fix, both done after the last round, so no reviewer has read these lines. Red first: 3 failed, 75 passed. (1) `_is_result` walked a
    name again on every path, so the time doubled per line of a long chain (33.8 seconds at 16 names). One set for the whole search
    now follows each name once. (2) `out |= {...}` and `a, out = 1, state["step_results"]` now count as a write. Green: 129 passed. Ruff clean.
  - **Full batches on fca39a9, the last source change (24 Dec):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed;
    `g[0-2]*` 817 passed; `g[!0-2]*` with `[h-q]*` 1154 passed, 1 skipped; `[r-s]*` 1107 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
    Total: 6550 passed, 2 skipped, 2 xpassed, 0 failed. The 2 skipped are the denylist tests. Ruff clean, smoke check tests 16 passed.
  - FYI: a name that first held a result and later another dictionary counts as "not clear". That is the safe side.
- **Step 7, denylist:** `logs/arch_denylist.txt` is not on this machine, so those two tests skip. Instead the new files were searched for
  names in capitals: only the made-up Harbour agents and the names of our own constants are there.
