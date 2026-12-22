# Fix G30: agent standard checks (agent shape, state writes, YAML entry, agent tests)

Version 1.1 APPROVED, 18 Dec 2026 SGT (1.1: agent list layout from the real file, read at work by
Gian on 18 Dec; the agent name comes from the agent list, not the folder). From the project chat on 18 Dec: a senior's "Agent
Orchestration" document describes how CodeVision agents must be built (one workflow class per
agent on a LangGraph graph, a shared state, agents talking only through that state, every agent
listed in one YAML file). Today the Developer Assistant knows none of this, so an agent it builds
may not fit. Gian is adding four judgement rules, a golden example and a flag-for-review zone in
Admin at work. This fix adds the plain-code checks behind them.

**Queued after Fix G29 (interim login) is merged.** Branch `phase-g-fix-30`, cut from the newest
`origin/auto/phases-7-10` after G29. Builder: commit this spec as `specs/fix-g-30.md` first. Normal
build: plan with `## Steps`, plan review, small steps with tests, code review (max 3 rounds, results
in the plan), full pytest, ruff, smoke check, screenshots. Commit subjects "G30 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word**: no working
function may break. Add characterisation tests first for Layer A A1 to A10 on today's file kinds,
the Approach folder and file-name checks, the Tester test-plan prompt, and the Build and test tab
save (one new rulebook version per save).

## Assumptions for Gian

1. Split: G30 = agent shape check, YAML handling, agent test fakes. G31 = state links in the impact
   map and an "agent" unit in the Capability catalog. **Yes.**
2. A broken agent shape is a Must fix (a Layer A problem, so the round fails and is repaired).
   **Yes.**
3. Read the code with Python's built-in `ast` only. No langgraph and no new library at home.
   **Yes.**
4. Queue after G29. The agent folders and the YAML path are Admin settings, not hard-coded. **Yes.**

Confirmed by Gian, 18 Dec 2026.

## 0. The one hard rule: the bank's agent standard never enters this repo

The repo is **public**. The senior's document is marked Restricted.

- The real folder patterns, state class name, state key names, reserved keys, YAML file path, YAML
  field names and LLM-call function are entered **only at work**, in the new Admin card (Part 4),
  and stored in the rulebook in `devassist.db`.
- The repo holds only made-up **Harbour Loans** demo values (section 7). Library names that are
  public open source (`StateGraph`, `add_node`, `add_edge`, `START`, `compile`, `invoke`) may
  appear.
- No test, fixture, screenshot, log or spec may contain the real values. The Upgrade I denylist
  check (`logs/arch_denylist.txt`) covers this branch too.

## 1. Code facts (read 18 Dec at f1d50c5)

- `agents/da_build_checks.py::check_layer_a` runs `_check_one_file` on every file of a round:
  `_placement_problems` (A2, A3), then `ast.parse` (A1 syntax error), A4 imports, A5 risky calls,
  A6 contract, A10 exit calls. **Every file goes through `ast.parse`, so a `.yaml` file always fails
  with A1.** Any Layer A problem fails the round (`LayerAResult.problems`). Upgrade I B3
  architecture warnings sit beside it and never fail a round.
- `LayerAProblem(code, path, text)`; codes A1 to A10 and E1 are in use.
- Policy (`pydantic_classes/da_rulebook_models.py`): `allowed_folders` (seed has no agent-flow
  folder), `new_file_name_pattern` `^[a-z][a-z0-9_]*\.py$` (new files must be `.py`),
  `protected_files`, `flag_review_zones`, `approved_libraries`. Judgement rules are capped at
  `MAX_JUDGEMENT_RULES = 10` (seed has 5 judgement rules).
- Approach checks folders and new-file names in `agents/da_approach_checks.py` (lines 88 to 114).
- Test files are checked by `find_test_file_problems` in `da_build_checks.py`.
- The Tester writes the test plan and tests in `agents/da_tester_agent.py`.
- Nothing in the repo uses langgraph, `TypedDict` state or a YAML agent registry today.

## Part 1. Agent shape check (A11, Must fix)

Runs only when **Agent standard is on** (Part 4) and the file matches **Workflow files** (a path
pattern, like the flag-review zones). Plain code on the `ast` tree the round already has.

| # | Piece |
|---|---|
| S1 | The file defines at least one class. Else: "This is a workflow file, so it needs a workflow class." |
| S2 | In that class, `__init__` sets `self.graph = self.<build method>()`. Build method name is a setting, default `_build_graph` |
| S3 | The build method makes a `StateGraph(...)` whose argument ends in the **State class** setting (for example `formats.HarbourState`), calls `add_edge` with `START` as the first argument at least once, and returns the result of `.compile()` (directly or through one local name) |
| S4 | Every `add_node` first argument is a text literal, and no name is used twice in the file |
| S5 | The class has the **Run method** (setting, default `run`) taking `self` and one more argument, and its body returns `self.graph.invoke(<that argument>)` |
| S6 | Each message names the class and line and says what to add, in the same plain style as A6. One problem per missing piece, so the Generator sees the whole list at once |

Warnings (never fail a round, shown with Upgrade I warnings, listed in the PR summary):

| # | Piece |
|---|---|
| S7 | `add_node` points at a function defined in the same workflow file: "Step functions should live in their own module." |
| S8 | A `print(...)` call inside the build method: "Graph printing is for debugging. Remove it before handoff." |

## Part 2. State write check (A12, Must fix)

Runs when Agent standard is on and the file matches **Step files** (pattern setting).

| # | Piece |
|---|---|
| W1 | **Agent name** comes from the agent list, never from a folder (folders hold several agents). A workflow file's agent = the agent list entry whose **Module field** equals the file's dotted module path (path under `src/`, `/` turned into `.`, `.py` dropped). A step file's agent = the agent of the planned or existing workflow file that imports it. Shown on the Approach tab as "Agent: <NAME> (from the agent list)". No entry found, or a step file used by two agents: no A12 check for that file and the warning "Agent not found in the agent list, so state writes were not checked." |
| W2 | In every `return {...}` dict literal of a step file: a key listed in **Reserved state keys** is a problem ("Only <synthesizer name> may write <key>"), unless the agent name equals the **Synthesizer agent** setting |
| W3 | For each key listed in **Per-agent result keys**: when its value is a dict literal, every key inside must be the text literal of the file's agent name. Else: "Results go under your own agent name, <NAME>." |
| W4 | Values built in other ways (a variable, a function call) are not checked. No guessing |
| W5 | A read of another agent's results with a subscript (`x["OTHER"]`) on a Per-agent result key gives a warning: "Use .get(\"OTHER\", {}) so a missing agent does not crash this one." |

## Part 3. YAML files in a build (A13)

| # | Piece |
|---|---|
| Y1 | `_check_one_file` sends `.yaml` and `.yml` files to a new YAML check instead of `ast.parse`. Python files are checked exactly as today |
| Y2 | The YAML check always runs plain-text checks: no tab characters, and the file is not empty. Then, **if `yaml` (PyYAML) can be imported on the server**, it loads the file with `yaml.safe_load`; a load error is an A13 problem with the line number. If it can't be imported, the result carries the note "YAML structure not checked: PyYAML is not installed on the server" (a warning, never a fail). No new library is added |
| Y3 | **Layout of the agent list:** one top-level section (setting **Agents section**) whose keys are the agent names; each value is that agent's entry. When the file matches the **Agent list file** setting and the round has a workflow file: some entry's Module field must equal the workflow's dotted path, and that entry must have every field in **Required agent fields**. Missing entry or field: A13 problem naming it. Only with PyYAML; without it, Y2's note |
| Y4 | **Prerequisites check:** if a step file reads another agent's results (W5 pattern, or `.get("OTHER"`) and the entry's **Prerequisites field** does not list that agent: A13 problem "<NAME> reads <OTHER> results, so list <OTHER> under <field>." |
| Y7 | **Module and class match:** the entry's **Class field** must name a class defined in the workflow file its Module field points to (file in the round, or in the workspace copy). Else A13 "The agent list says class <X>, but <file> has no class <X>." |
| Y8 | **Prerequisites exist:** each name under Prerequisites must be an agent in the list (A13 if not). An **enabled** agent with a **disabled** prerequisite gives a warning: "<NAME> needs <OTHER>, which is switched off." (Enabled field setting) |
| Y9 | Only entries the round adds or changes are checked (compare with the file's text at the start of the run). Existing entries are never flagged, so a developer is not blocked by someone else's old entry |
| Y5 | New files must still match `new_file_name_pattern`, so the AI may **change** the agent list file but never create a new YAML file. No change to that pattern |
| Y6 | Approach: a plan that changes the Agent list file shows "Changes the shared agent list. A senior reviews it." when that path is in a flag-review zone (Gian adds the zone in Admin) |

## Part 4. Admin: Agent standard card

New card on **Build and test**, below Flag-for-review zones. Saving makes one new rulebook version
with a change note, like every Admin save. Plain labels only (no field names on screen).

| Field (label) | Policy field | Repo default (made up) |
|---|---|---|
| Agent standard on | `agent_standard_on` | off in old versions and in the work seed; on in the home demo seed |
| Workflow files | `agent_workflow_files` | `src/harbour_flows/*/flow_*.py` |
| Step files | `agent_step_files` | `src/harbour_steps/*/*.py` |
| Agents section | `agent_list_section` | `harbour_agents` |
| State class | `agent_state_class` | `HarbourState` |
| Build method / Run method | `agent_build_method`, `agent_run_method` | `_build_graph`, `run` |
| Per-agent result keys | `agent_result_keys` | `step_results`, `answer_parts` |
| Reserved state keys | `agent_reserved_keys` | `question`, `answer` |
| Synthesizer agent | `agent_synthesizer` | `ANSWER_WRITER` |
| Agent list file | `agent_list_file` | `src/configs/harbour_agents.yaml` |
| Module field / Class field | `agent_module_field`, `agent_class_field` | `module`, `class` |
| Prerequisites field / Enabled field | `agent_prereq_field`, `agent_enabled_field` | `needs`, `enabled` |
| Required agent fields | `agent_required_fields` | `enabled`, `description`, `module`, `class` |
| LLM call to fake in tests | `agent_llm_call` | `harbour_tools.ask_model` |

Checks on save: patterns are valid, lists have no duplicates, the state class is a plain name,
"on" needs Workflow files and Step files filled. A reminder line under the card: "Also add the
agent folders to Allowed folders." (no automatic change).

## Part 5. Tests for agent code

| # | Piece |
|---|---|
| T1 | When Agent standard is on and the file plan has a workflow or step file, the Tester's test-plan and test-writing prompts get an "Agent tests" section from a new data file `src/data/da_agent_test_guide.md`: build a fake state dict with every Per-agent result key and Reserved key, fake the LLM call named in the setting with `unittest.mock.patch`, call the step function or the workflow's run method, check results sit only under the agent's own name |
| T2 | `find_test_file_problems`: a test file for a request whose plan has a workflow or step file must contain a `patch` of the LLM call setting (text match on the target). Else: "Agent tests must fake <call>, so tests never reach the real model." (an A-level test-file problem, same as today's test-file problems) |
| T3 | Generated tests never import langgraph names to build graphs themselves; they test through the workflow's run method or step functions. At home the demo workflow uses a tiny made-up stand-in module (`harbour_graph_stub.py` in the demo folder) so no new library is needed; at work the real library is installed |

## Screens and flows this touches

**Admin, Build and test tab**

| Item | Mark |
|---|---|
| Limits card (fix rounds, test time limit, max files, decision limit) | stays |
| Model per role | stays |
| Escalation triggers and "Lock the developer's chat" | stays |
| Flag-for-review zones | stays |
| Protected files | stays |
| Tests (four fixed facts) | stays |
| Severity table "Can hand off?" | stays |
| Agent standard card (all fields in Part 4) | new |
| Save button and change note | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Developer Assistant, Approach tab**

| Item | Mark |
|---|---|
| File plan, reuse, design choices, test plan, Accept buttons | stays |
| "Where this goes" line (Upgrade I) | stays |
| "Agent: <NAME> (from the agent list)" line per workflow and step file | new (W1) |
| "Changes the shared agent list. A senior reviews it." | new (Y6) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Developer Assistant, Build tab and Tests tab**

| Item | Mark |
|---|---|
| Layer A problem list | changes (value only): new codes A11, A12, A13 |
| Warnings list (Upgrade I) | changes (value only): agent warnings S7, S8, W5 and the Y2 note |
| Test report PDF | changes (value only): new codes appear in findings |
| Everything else | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Handoff PR summary:** agent warnings listed with the Upgrade I warnings (changes, value only).

## Saved data from older versions: what still reads it

Rulebook versions saved before G30 have no `agent_*` fields: they read with the defaults and
`agent_standard_on` = off, so builds on those versions behave exactly as today. Requests in progress
keep their pinned version. Old Layer A results and PDFs show as today. No database change.

## Protected folders

No step changes `ops/` or `.claude/`. If the plan finds one needed, stop: Gian or Claude chat makes
that change.

## 6. Acceptance criteria (Given / When / Then)

- G30-1 Given Agent standard off, when any build runs, then Layer A results equal today's
  (characterisation tests unchanged).
- G30-2 Given a workflow file with no `run` method, when Layer A runs, then an A11 problem names the
  class and the round fails.
- G30-3 Given a correct demo workflow (S1 to S5 met), then no A11 problem.
- G30-4 Given a step file imported by the workflow whose agent list entry is `RATE_CHECK`, returning
  `{"step_results": {"rates": x}}`, then A12 "Results go under your own agent name, RATE_CHECK."
- G30-4b Given two agents whose workflows sit in the same folder, then each step file gets its own
  agent's name from the list, not the folder name.
- G30-4c Given an agent list entry with class `RateCheckFlow` and a workflow file without that
  class, then A13 (Y7). Given an existing untouched entry with the same fault, then nothing (Y9).
- G30-5 Given the same file returning `{"answer": "..."}` and agent not `ANSWER_WRITER`, then A12.
- G30-6 Given a round that changes `harbour_agents.yaml` with valid YAML, then no A1 problem
  (today's failure gone) and, with PyYAML, the entry checks run.
- G30-7 Given YAML with a tab character, then A13 with the line number.
- G30-8 Given PyYAML not importable, then a warning note and no fail.
- G30-9 Given a step file reading `.get("RATE_LOOKUP", {})` and an entry without RATE_LOOKUP in
  `needs`, then A13 names both.
- G30-10 Given an agent request, when tests are written without patching `harbour_tools.ask_model`,
  then a test-file problem.
- G30-11 Given an Admin save of the card, then exactly one new rulebook version with the note.
- G30-12 No tracked file contains any line of `logs/arch_denylist.txt` (when the file exists).

## 7. Demo data (home)

Made-up Harbour Loans agents in the demo CodeVision folder: `RATE_LOOKUP` (reads a rate table),
`RATE_CHECK` (needs RATE_LOOKUP), `ANSWER_WRITER` (synthesizer), their flow files, step files,
`harbour_agents.yaml` and `harbour_graph_stub.py`. RATE_LOOKUP and RATE_CHECK share one flow folder
(as real agents do). The agent list has one top section whose keys are agent names, folded
descriptions, comment lines and a list of keywords per entry. One deliberately broken workflow and
one old faulty entry (for Y9) for the tests.

## 8. Out of scope (G31 or later)

- State links (who reads which agent's results) in the impact map, Find related and the Upgrade H
  rule-impact report.
- An "agent" unit (YAML entry + workflow + steps) in the Capability catalog and Enhance.
- Running a real LangGraph graph in tests. Raising the 10-rule cap. Registering the Developer
  Assistant itself as a CodeVision agent.

## 9. Open items for Gian (ask the senior)

- O1: Answered 18 Dec from the real file: no, folders hold several agents, so W1 now reads the
  agent list.
- O2: Answered 18 Dec: Gian has the real field names (entered in Admin at work only).
- O3: Does the Developer Assistant itself need an entry in the agent list file? (still open)
