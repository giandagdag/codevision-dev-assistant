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

## Steps

Each step: tests first for the new behaviour, run only the touched test files, ruff, commit by
file name, push to `phase-g-fix-30`. At most 3 steps per run (SO: next text via `chief_tick next`).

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
   Callers: `Policy(...)` and `model_dump` users (`da_admin_forms.py:315,336`, seeds,
   `test_da_rulebook_models.py:482` field list: update that list), `build_view` (page, no change).
   Tests: old version loads with defaults and standard off (G30 "saved data"), validation messages,
   save makes exactly one version with the note (G30-11), card shows read and edit views.
3. **YAML in a build (Y1, Y2, A13 plain checks).** `agents/da_agent_yaml.py`: `load_yaml_text`
   seam, `yaml_file_problems(text)` (tab with line number, empty file, load error with line,
   the "PyYAML is not installed" note as a warning). `check_layer_a` returns warnings; `_check_one_file`
   routes `.yaml`/`.yml`; loop merges warnings (`da_build_loop.py:1171`). Tests G30-6 (no A1),
   G30-7, G30-8 (real absent module), `.py` unchanged.
4. **Agent shape (Part 1, A11, S7, S8).** `da_agent_shape.py`; hooked in `_check_one_file` when
   `agent_standard_on` and the path matches Workflow files (`matches_any`). Tests G30-2, G30-3, one
   test per piece S1 to S5 (one problem per missing piece, S6), S7, S8, standard off = nothing.
5. **Agent name and state writes (Part 2, A12).** `da_agent_state.py` plus the W1 resolver.
   Tests G30-4, G30-4b (two agents, one folder), G30-5, W3 non-literal key unchecked (W4), W5
   warning, "not found" warning with no A12.
6. **Agent list entries (Y3, Y4, Y7, Y8, Y9).** In `da_agent_yaml.py`, run when the list file is in
   the round and a workflow file is in the round or `agent_files`; compare entries with
   `start_texts[list]`. Loop fills `agent_files`. Tests G30-4c, G30-9, Y8 both sides, Y9 old faulty
   entry untouched, entry missing a required field.
7. **Approach (Y5, Y6, W1 line).** `compute_warnings` adds the "Changes the shared agent list. A
   senior reviews it." line when the plan changes the Agent list file and a zone covers it;
   Approach flow passes agent names for the "Agent: NAME" lines. Callers:
   `da_approach_flow.py:1445`, tests in `test_da_approach_checks.py`, `test_da_enhance_discover.py`
   (new parameters are optional). Test Y5: creating a new `.yaml` is still refused.
8. **Agent tests (Part 5).** `src/data/da_agent_test_guide.md`; guide appended in
   `build_plan_prompt` and `build_tests_prompt` only when the standard is on and the plan has a
   workflow or step file (otherwise the prompt text is byte-identical, shown by the step 1 test);
   T2 in `find_test_file_problems` with the new keyword (D5); T3 line in the guide. Tests G30-10,
   prompt unchanged when off.
9. **Demo data and wrap-up.** Harbour demo agents under `data/da_fake_codevision` (section 7: three
   agents, flows, steps, `harbour_agents.yaml`, `harbour_graph_stub.py`, one broken workflow, one
   old faulty entry), used by the tests above (earlier steps use small inline texts). G30-12
   denylist test (skips when `logs/arch_denylist.txt` is absent). Full five batches, ruff, smoke
   check, screenshots of the Admin card, PR body with the known gaps, `chief_tick pr`.
10. **Code review** (max 3 rounds, results below), then the PR.

## Status

- Plan review: pending.
- Z1 baseline (5 batches): pending.
- Open question for Gian: none that blocks. Known, not asked: PyYAML absent at home (see Findings).
