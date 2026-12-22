# Fix G30 plan: agent standard checks (agent shape, state writes, YAML entry, agent tests)

Spec: `specs/fix-g-30.md` (v1.1, approved). Branch `phase-g-fix-30`, cut from `origin/auto/phases-7-10`
(G29 is in the base: `current_user` exists). PR into `auto/phases-7-10`. Commit subjects "G30 step N".
Pushes go to `origin phase-g-fix-30` by name (the local branch tracks `auto/phases-7-10`, so a bare
`git push` would hit the wrong branch). G13 Part 0 (Z1 to Z5) applies: no working function may break.
No step touches `ops/` or `.claude/`.

## Findings from reading the code (before any change)

- **Panel check (spec "Builder, plan step 1").** Admin Build and test (`layouts/da_admin_build_tab.py`):
  Limits, Model per role, Escalation triggers (with the lock-chat switch), Flag-for-review zones,
  Protected files, Tests, "Can a request be handed off?" all exist: stays. The Tests card holds
  five facts (`TEST_FACTS`), the spec says four: a wording slip, the card stays as it is. Approach
  panel (`layouts/da_approach_panel.py`): file plan, reuse table, "Where this goes" column and line
  (`where_line`, `WHERE_HEAD`) exist: stays. Build and Tests tabs show Layer A problems and
  warnings from `LayerAResult`. **Nothing listed is missing: no stop.**
- **PyYAML is not installed in the home `.venv`** (`import yaml` fails) and is not in
  `requirements.txt`. The spec forbids a new library. So all YAML structure code (Y2 load, Y3, Y4, Y7,
  Y8, Y9) reads the file only through one function, `load_yaml_text(text)` in the new
  `agents/da_agent_yaml.py`, which imports `yaml` inside the function. Home tests replace that one
  function (monkeypatch) with a small stand-in that returns Python dicts, and one test proves the
  "PyYAML missing" warning (G30-8) with the real, absent module. **Risk: the real `yaml.safe_load`
  on the real Harbour-style file is first exercised at work.** Written in the PR body as a known gap.
- `check_layer_a` (`da_build_checks.py:489`) returns `LayerAResult(problems, rulebook_checks_applied)`
  and no warnings; `da_build_loop.py:1171-1175` builds the final result with the architecture
  warnings. Agent warnings (S7, S8, W5, Y2 note, Y8, W1 "not found") will ride in
  `LayerAResult.warnings` from `check_layer_a`, and the loop concatenates them with the
  architecture warnings, so they show on the Build tab and in the PR summary with Upgrade I's.
  Callers: `da_build_loop.py:1166` (changes: merge warnings), `tests/test_da_build_checks.py:58,274`,
  `tests/test_da_g3_installed.py:33,48,55`, `tests/test_da_refine_merge.py:219` (read `.problems`
  only, no change needed).
- Two rulebook seeds: `data/da_rulebook_seed.json` (home) and `data/da_rulebook_seed_work.json`
  (work). Home seed gets `agent_standard_on: true` and the Harbour values. The work seed and any
  old version read the Pydantic default: `agent_standard_on = False`. The text defaults in the model
  are the made-up Harbour values (spec Part 4), never real ones.
- Interpretation, flagged: G30-1 says "standard off = today's results", yet G30-6 says a `.yaml`
  file must no longer fail with A1. Y1 sends `.yaml` and `.yml` to the YAML check **whatever the
  switch says** (an A1 on a YAML file is today's bug, and Y1 does not mention the switch). Y3 and
  later, S and W checks run only when the standard is on. The characterisation tests cover `.py`
  kinds; the YAML change is a named test.

## Design choices

- **D1.** One new check file per concern, all plain `ast` and text, no new library:
  `agents/da_agent_yaml.py` (load seam, plain-text checks, entry checks Y3 to Y9),
  `agents/da_agent_shape.py` (S1 to S8), `agents/da_agent_state.py` (W1 to W5). `da_build_checks.py`
  only calls them from `_check_one_file` and `check_layer_a` (small change, existing code paths
  untouched when the standard is off).
- **D2.** `LayerAContext` gets one new field with a default, `agent_files: dict[str, str]`: the
  current text of the agent list file and of every workflow and step file that is in the
  workspace copy but not in this round (the loop reads them from `self.reference`, the same
  folder it already scans for modules). Default empty: every existing caller (list above) builds
  the context unchanged. `start_texts` (exists) gives the text of the agent list at the start of
  the run for Y9.
- **D3.** Agent name (W1): `agent_for_module(dotted, entries)` finds the list entry whose Module
  field equals the dotted path. A step file's agent: the agents of the workflow files (round or
  `agent_files`) that import it; exactly one agent, else the W1 warning and no A12. The Approach
  line "Agent: NAME (from the agent list)" comes from the same function.
- **D4.** Admin card: `adm-field` text boxes for single values, one text area per list (one item per
  line, read by the existing `_clean_list`), one `adm-switch` for on/off. No new table, so
  `TABLES` in `da_admin_page_callbacks.py:362` is unchanged. Saving goes through the existing
  build-tab save (`_policy_from_build_form`), so G30-11 holds by the same code that makes one
  version per save today.
- **D5.** T2 needs the agent request to be known inside `find_test_file_problems`. New optional
  keyword `agent_llm_call: str = ""` (empty = no check, today's behaviour). The caller
  `write_tests` (`da_build_agent.py:531`) passes it when the standard is on and the file plan has a
  workflow or step file.

- **D6 (plan review fix).** `_check_one_file` keeps its signature and keeps returning
  `list[LayerAProblem]` (`tests/test_da_g21_exit_scan.py:110-116` call it directly and rebuild the
  context with `LayerAContext(**{**context.__dict__, ...})`: the new field has a default, so both
  still work). Warnings come from a separate function `agent_warnings(files, context)` that
  `check_layer_a` calls once after the problems loop and puts in `LayerAResult.warnings`; the
  loop at `da_build_loop.py:1171` then adds the architecture warnings to those instead of
  replacing them.
- **D7 (plan review fix).** `agent_files` is filled from `self.inp.code` (files written in earlier
  rounds) first, then from `self.reference` (workspace copy), so a workflow written in round 1 is
  seen by the step file check in round 2.
- **D8 (plan review fix).** The Admin switch "Agent standard on" is an `adm-switch`, and
  `form_from_cells` (`da_admin_page_callbacks.py:471-472`) puts every switch in `form["triggers"]`.
  `_policy_from_build_form` takes it out of the triggers exactly as it does `LOCK_CHAT_SWITCH`
  (`da_admin_forms.py:324-326`) so it never becomes a fake escalation trigger. A test saves the
  card and asserts the five escalation triggers are unchanged.

## Steps

Each step: tests first for the new behaviour, run only the touched test files, ruff, commit by
file name, push to `phase-g-fix-30`. At most 3 steps per run (SO: next text via `chief_tick next`).

0. **Current phase.** Edit CLAUDE.md "Current phase": G30 in progress (spec, plan, branch, PR into
   `auto/phases-7-10`), G29 merged (PR #202), G28 merged; at most 3 lines. Keep the file under
   6,000 bytes (a test checks it).

1. **Characterisation tests first (Z).** New `tests/test_da_g30_characterisation.py` on the
   unchanged code: Layer A A1 to A10 on today's file kinds (syntax error, bad path, test folder,
   not in plan, protected, import not installed, risky call, contract mismatch, exit call, a clean
   file), the Approach folder and new-file-name checks (`_file_problems`: not allowed folder,
   `.yaml` create refused by the name pattern, protected), the Tester test-plan prompt text
   (`build_plan_prompt` equals a stored expected text made from a fixed record), and the Build and
   test tab save (`_policy_from_build_form` on a form with a zone gives the same Policy; one save
   gives one new version, using the existing admin-forms fixtures). Z1 baseline: the five full test
   batches, counts written below. Pass: all new tests green on the untouched code.
   Callers of nothing: tests only.
2. **Policy fields, seeds, Admin card (Part 4).** `Policy` gets the 17 `agent_*` fields with the
   Harbour defaults and `agent_standard_on=False`; `find_rulebook_problems` gets
   `_agent_standard_problems` (patterns valid, no duplicates in lists, state class a plain name,
   "on" needs Workflow files and Step files). Home seed sets on; work seed unchanged. Card
   "Agent standard" below Flag-for-review zones in `build_view`, with the reminder line,
   plain labels in `da_admin_labels` style; `_policy_from_build_form` reads the new form names.
   Split in two commits inside the step if large: (2a) model, validation, seeds; (2b) card, form.
   Callers: `_policy_from_build_form` is called from `rulebook_from_form` (`da_admin_forms.py:145`)
   and gets its form from `form_from_cells` (`da_admin_page_callbacks.py:471-472`): the switch
   handling is D8. `Policy(...)` and `model_dump` users: seeds, `test_da_rulebook_models.py:482`
   (field list: update), `build_view` (page, no change).
   Tests: old version loads with defaults and standard off (G30 "saved data"), validation messages,
   save makes exactly one version with the note (G30-11), escalation triggers unchanged after the
   save (D8), card shows read and edit views.
3. **YAML in a build (Y1, Y2, A13 plain checks).** `agents/da_agent_yaml.py`: `load_yaml_text`
   seam, `yaml_file_problems(text)` (tab with line number, empty file, load error with line,
   the "PyYAML is not installed" note as a warning). `check_layer_a` returns warnings (D6);
   `_check_one_file` routes `.yaml`/`.yml`; loop merges warnings (`da_build_loop.py:1171`).
   Callers: `_check_one_file`: `check_layer_a` and `test_da_g21_exit_scan.py:110-116` (no change,
   signature kept). `check_layer_a`: `da_build_loop.py:1157,1166` (changes: keep its warnings),
   `test_da_build_checks.py:49,58,272,274`, `test_da_g3_installed.py:20,33,48,55`,
   `test_da_refine_merge.py:205,219` (read `.problems` only, no change), and the monkeypatch of the
   checks in `test_da_load_errors.py:186` (checked: unaffected by an added call).
   **Red first:** G30-6 (a valid `.yaml` gives no A1) is written and run on the unchanged code first;
   the failing result (A1 syntax error) is pasted below, then the fix, then the pass. Tests G30-6,
   G30-7, G30-8 (real absent module), `.py` unchanged.
   **Callers of `LayerAContext(` (all steps that touch it, 4 to 6):** `da_build_loop.py:1157`
   (changes, fills `agent_files`), `test_da_build_checks.py:49` (keywords) and `:272` (by position:
   `[path], policy, contract, {"agents"}`), `test_da_g3_installed.py:20` (positions then keywords),
   `test_da_refine_merge.py:205`, `test_da_g21_exit_scan.py:110` and `:115`
   (`LayerAContext(**{**context.__dict__, ...})`). The new field `agent_files` goes **last** with a
   default (`field(default_factory=dict)`), so every positional builder still works; no caller changes.
4. **Agent shape (Part 1, A11, S7, S8).** Callers of `_check_one_file`: as step 3 (signature kept). `da_agent_shape.py`; hooked in `_check_one_file` when
   `agent_standard_on` and the path matches Workflow files (`matches_any`). Tests G30-2, G30-3, one
   test per piece S1 to S5 (one problem per missing piece, S6), S7, S8, standard off = nothing.
5. **Agent name and state writes (Part 2, A12).** `da_agent_state.py` plus the W1 resolver.
   A12 runs in `check_layer_a` over **all files of the round plus `agent_files`** (not in
   `_check_one_file`, which sees one file), so a step file finds the workflow that imports it.
   Callers: `check_layer_a` and `LayerAContext` as in step 3 and the list above; no new caller.
   Tests G30-4, G30-4b (two agents, one folder), G30-5, W3 non-literal key unchecked (W4), W5
   warning, "not found" warning with no A12.
6. **Agent list entries (Y3, Y4, Y7, Y8, Y9).** Callers: `_layer_a` (`da_build_loop.py:1150-1175`,
   the only code that fills `agent_files`, see D7), `check_layer_a` as in step 3. In `da_agent_yaml.py`, run when the list file is in
   the round and a workflow file is in the round or `agent_files`; compare entries with
   `start_texts[list]`. Loop fills `agent_files`. Tests G30-4c, G30-9, Y8 both sides, Y9 old faulty
   entry untouched, entry missing a required field.
7. **Approach (Y5, Y6, W1 line).** `compute_warnings` adds the "Changes the shared agent list. A
   senior reviews it." line when the plan changes the Agent list file and a zone covers it;
   Approach flow passes agent names for the "Agent: NAME" lines. Callers:
   `da_approach_flow.py:1445`, tests in `test_da_approach_checks.py`, `test_da_enhance_discover.py`
   (new parameters are optional). Y6 needs only the policy and the file plan, so it lives in
   `compute_warnings`. The "Agent: NAME" lines need the agent list text, which at Approach time
   comes from the workspace copy: `da_approach_flow.py` reads `policy.agent_list_file` under the
   same reference folder the Approach already reads for Discover, calls `agent_for_module` (D3),
   and stores the lines on the plan view. The panel function `da_approach_panel.py::_files_table`
   (the one that draws `where_line`, around line 142) shows them under the file table; its callers
   are in the same file and in `test_da_approach_panel*.py` (checked in the step; the new view
   field has a default so old callers stay). Test Y5: creating a new `.yaml` is still refused.
8. **Agent tests (Part 5).** `src/data/da_agent_test_guide.md` and `agent_test_guide(policy,
   planned_paths) -> str` (returns "" when off or no workflow/step file in the plan). The guide is
   passed in as a new optional keyword `agent_guide: str = ""` (default: prompt byte-identical, shown
   by the step 1 test) on `build_plan_prompt`, `build_case_prompt`, `write_test_plan`, `draft_test_case`
   and `build_tests_prompt`. Callers: `write_test_plan` (`da_tester_agent.py:170`) and the Approach
   flow `da_approach_flow.py:1155` (pass the guide), `draft_test_case` caller in the same flow;
   tests `test_da_tester_agent.py:28,54,64,74,81`, `test_da_understand_gaps.py:181`,
   `test_da_enhance_agent.py:193` (no change, keyword optional). `build_tests_prompt`:
   `da_build_agent.py:521` (`write_tests`, passes the guide from `context.policy` and the plan),
   `test_da_build_agent.py:67,79,111`, `test_da_golden_example.py:81`,
   `test_da_tester_review_agent.py:263` (no change). T2: `find_test_file_problems` gets
   `agent_llm_call: str = ""` (D5); callers `da_build_agent.py:531` (passes it) and
   `test_da_build_checks.py:145-238`, `test_da_build_agent.py:174` (no change). Tests G30-10,
   prompts unchanged when off.
9. **Demo data and wrap-up.** Harbour demo agents (section 7: three agents, flows, steps,
   `harbour_agents.yaml`, `harbour_graph_stub.py`, one broken workflow, one old faulty entry) go in
   a **test-only fixture folder** `tests/fixtures/harbour_agents/`, not in `data/da_fake_codevision`
   (plan review: that folder feeds Discover, the module list and the smoke check; adding files
   there could change old results). The spec says "in the demo CodeVision folder"; the fixture
   folder is the safer reading and is named in the PR body. Earlier steps use small inline texts.
   G30-12
   denylist test (skips when `logs/arch_denylist.txt` is absent). Full five batches, ruff, smoke
   check, screenshots of the Admin card, PR body with the known gaps, `chief_tick pr`.
10. **Code review** (max 3 rounds, results below), then the PR.

## Status

- **Gian approved the plan on #203 (Option A), 21 Dec.** Decisions: (a) demo agents go in
  `tests/fixtures/harbour_agents/`; (b) **Y1 follows the Agent standard switch**. This overrides the
  "Interpretation, flagged" paragraph above: with the standard off, `.yaml`/`.yml` files go through
  `ast.parse` exactly as today (A1 stays), so G30-1 holds for every file kind. With it on, they go
  to the YAML check. Step 3 and its tests (G30-6 red-first uses the standard on) follow this.
  The step 1 characterisation test records today's A1 on a `.yaml` file with the standard off.

- Plan review round 1: 3 Must fix (no Current phase step; missing Callers lines for steps 3 to 6;
  Tester prompt arguments and callers), 4 Should fix. All fixed above (step 0, D6 to D8, callers in
  steps 2, 3, 7, 8, demo data in a fixture folder, red-first in step 3). Round 2 below.
- Z1 baseline (5 batches, 21 Dec, after step 1; 0 failed anywhere): (1) `tests/ops` 727 passed;
  (2) `test_da_a*` 928 passed, 1 skipped; (3) `test_da_[b-f]*` 1036 passed, 2 xpassed;
  (4) `test_da_[g-q]*` 1410 passed (includes the 16 new G30 tests); (5) `test_da_[r-z]*` 1703 passed,
  plus `tests/test_db_tbl_da_*.py` 55 + 65 passed (the glob `tests/test_[!d]*.py` matches no file, and
  `test_d[!a]*` matches only the `test_db_tbl_*` files, so batch 5 was run as these three commands).
- Step 2 done (2a `0128574`, 2b `070dcf6`): Policy fields, checks, home seed on, Admin card. The two
  switch-count tests (`test_da_admin_page.py`, `test_da_phase_10_admin.py`) now expect 7 (the new
  "Agent standard on" switch). Read view shows values in outline chips (the label scan skips them).
  **Step 3 note:** the home seed is now ON, so the step 1 `.yaml` A1 test must set
  `agent_standard_on=False` on its policy copy when Y1 lands (Y1 follows the switch).
- Step 3 done: `agents/da_agent_yaml.py`, `agent_warnings` in `check_layer_a`, `_check_one_file` routes
  `.yaml`/`.yml` when the standard is on (Y1 follows the switch), loop keeps `found.warnings`. Red first:
  `tests/test_da_g30_yaml.py` failed at collection (`cannot import name 'da_agent_yaml'`); the A1 on
  a YAML file is recorded by the step 1 test (standard off). After: 23 pass (yaml + characterisation),
  plus build_checks, g3_installed, refine_merge, g21_exit_scan, build_loop, load_errors green; ruff clean.
  Known: the real `yaml.safe_load` path is untested at home (PyYAML absent); a stand-in covers the load error.
- Step 4 done: `agents/da_agent_shape.py` (S1 to S5 as A11 problems, S7 and S8 as warnings via
  `agent_warnings`), hooked in `_check_one_file` and `agent_warnings`. 12 tests in
  `tests/test_da_g30_shape.py` (G30-2, G30-3, S1 to S8, standard off, other file untouched) plus the
  build_checks, g3, g21 and G30 files: 134 pass; ruff clean.
- Step 5 done: `agents/da_agent_state.py` (W1 `agent_for_module`, `agents_using_step`, A12 W2/W3,
  W5 warning, "not found" warning), `LayerAContext.agent_files` (last, default empty), A12 runs in
  `check_layer_a` over the round plus `agent_files`. The loop's `_agent_files()` already fills it
  (D7, done here because A12 needs it; step 6 only adds Y3 to Y9). 10 tests in
  `tests/test_da_g30_state.py` (G30-4, 4b, 5, W4, W5, not found, two agents, off); 179 pass across
  the G30, build_loop, build_checks, g3, g21, refine_merge files; ruff clean. No loop-level test of
  `_agent_files` yet (step 6 adds one with the Harbour fixtures).
- Step 6 done: new `agents/da_agent_list.py` (not inside `da_agent_yaml.py`: it needs `da_agent_state`,
  which imports that file, so it would be a circular import). Y3, Y4, Y7, Y8, Y9 as A13, run from
  `check_layer_a` when the list file is in the round. Y4 and Y7 check changed entries only (Y9). 13 tests
  in `tests/test_da_g30_list.py`; 162 pass with the G30, build_checks, g3, g21, refine_merge files;
  ruff clean. `_agent_files()` in the loop was done in step 5 (no loop-level test yet).
- Step 7 done: Y6 warning in `compute_warnings` (standard on, plan modifies the list file, a zone
  covers it). W1 lines: `agent_lines` and `read_agent_files` in `da_agent_state.py` (the loop's
  `_agent_files` now uses `read_agent_files`), `ApproachView.agent_lines` (default empty), drawn under the
  file table in `da_approach_panel.py`, filled by `_agent_lines` in `da_approach_flow.py`. Y5 is the step 1
  characterisation test (`.yaml` create refused). 6 tests in `tests/test_da_g30_approach.py`; 174 pass
  with approach, build_loop and card tests; ruff clean. No flow-level test of `_agent_lines` (reference
  folder wiring is covered by `read_agent_files` and `agent_lines` tests).
- Step 8 done: `agents/da_agent_tests.py` (`agent_test_guide`, `has_agent_file`, `fake_call_problems`),
  `data/da_agent_test_guide.md`. `agent_guide` keyword (default "") on `build_plan_prompt` and
  `write_test_plan`; `build_tests_prompt` adds the guide from `context.policy` and the plan;
  `find_test_file_problems(..., agent_llm_call="")` (T2), passed by `write_tests`. **Narrowed:** spec T1
  names only the test-plan and test-writing prompts, so `build_case_prompt` and `draft_test_case` get no
  guide (the plan above listed them: dropped). 8 tests in `tests/test_da_g30_tests.py`; 56 + 177 pass in the
  tester, build_agent, build_checks, golden, review and characterisation files; ruff clean.
- Step 9 done (21 Dec): `tests/fixtures/harbour_agents/` (3 workflows, 3 steps, stub, formats, agent list with an
  old faulty entry, one broken workflow) and `tests/test_da_g30_demo.py` (4 pass, G30-12 skips: no denylist here).
  Final batches: (1) ops 727 pass; (2) `test_da_a*` 928 pass, 1 skip (one fail fixed first: card count 7 to 8 in
  `test_da_admin_review1_layout.py`); (3) `[b-f]` 1036 pass, 2 xpass; (4) `[g-q]` 1487 pass, 1 skip;
  (5) `[r-z]` 1703 pass + `test_db_tbl_da_*` 120 pass. Ruff clean, smoke check passed.
- Gian confirmed the plan on #203 (Option A): (a) demo agents in `tests/fixtures/harbour_agents/`; (b) Y1 follows
  the Agent standard switch. The "builder stops and asks" lines at the end of this section are history.
- Code review round 1 (21 Dec): 1 Must fix (ruff E501 in `test_da_admin_review1_layout.py:28`, my edit; fixed, ruff
  re-run clean), Should fix: characterisation fixture now sets the standard off; demo A12 test now uses a PyYAML
  stand-in and asserts a real A12; path-pattern checks added (absolute, backslash, `..`; 3 new policy tests);
  `build_tests_prompt` wiring test; whitespace slips restored. Not done: Admin card screenshots (no browser in a
  headless run); FYIs 1 to 4 parked as G30-a in `specs/parked-items.md`.
- Batches after round 1 fixes (commit `ce84955`, 21 Dec): (1) `tests/ops` 727 pass; (2) `test_da_a*` 928 pass, 1 skip;
  (3) `[b-f]` 1036 pass, 2 xpass; (4) `[g-q]` 1491 pass, 1 skip; (5) `[r-z]` 1703 pass and `test_db_tbl_da_*` 120
  pass. 0 fail. Ruff clean.
- Step 1 done: `tests/test_da_g30_characterisation.py`, 16 tests green on the untouched code.
- Open question for Gian: none that blocks. Known, not asked: PyYAML absent at home (see Findings).
  PR body must say: Y1 runs whatever the switch says; demo data sits in a test fixture folder.
- Plan review round 2: 1 Must fix (Callers lines missing on steps 4 to 6) and 2 Should fix (where A12
  runs; ask Gian about the fixture folder). All three now fixed in the text above. **The cap is
  reached (1 fix round), so per CLAUDE.md the builder stops here and asks Gian to confirm the plan
  before any code is built.** Non-blocking questions for Gian: (a) demo agents in
  `tests/fixtures/harbour_agents/` instead of the demo CodeVision folder; (b) Y1 (YAML check) runs
  whatever the switch says.
