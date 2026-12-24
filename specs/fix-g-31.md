# Fix G31: show which agents read each other's results

Version 1.0 APPROVED, 22 Dec 2026 SGT. Part A of the work split out of Fix G30 (its section 8). Part B
is Fix G38. All choices were settled with Gian in three question rounds; choices added by Claude chat
are marked **(chat)**.

**Lane: full.** **Queued after Fix G37.** Branch `phase-g-fix-31`, cut from the newest `origin/main`.
Builder: commit this spec as `specs/fix-g-31.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff,
smoke check, screenshots. Commit subjects "G31 step N". PR into `main`; the chief merges. **G13 Part 0
(Z1 to Z5) applies word for word**: no working function may break.

## Confirmed by Gian, 22 Dec 2026

| # | Decision |
|---|---|
| Q1 | A link names the **field** when the code names it clearly. Else the agent only, with "field not clear" |
| Q2 | Links show in the Enhance impact list, the capability map and the rule impact report. **Not** in Find related programs |
| Q3 | Code and agent list disagree: a warning for Admins, never a block |
| Q5 | Switched-off agents are included, with "Switched off" |
| Q7 | A change that removes a field another agent reads: a clear warning, never a block |
| Q8 | On the map: a dotted line in its own colour, with a "Show agent links" switch that starts off. Opening an agent's own module shows its links without the switch |
| Q10 | Agent standard card not filled in: everything as today |
| Q12 | A request keeps its pinned rulebook. The new build warning needs a pinned version with Agent standard on |
| Q13, Q14 | G31 = links, G38 = agents as one item. The map hover bug (G32-a item 1) is step 1 here |

## 0. The hard rule from G30 still applies

The repo is **public** and the bank's agent standard is Restricted. Only the made-up Harbour names
(`tests/fixtures/harbour_agents`) may appear in code, tests, screenshots, PR and issues. Real agent
names, fields and paths come from the Agent standard card and the index **at work only**. The denylist
check (`logs/arch_denylist.txt`) covers this branch.

## 1. Code facts (read 22 Dec at 69659d9)

- `da_code_graph.json` holds only imports, calls and class use. `da_code_impact_graph.impact_of` walks it
  2 levels. Find related, the clusters and the capability suggestions read the same file.
- `da_agent_state.py` already has `agent_entries`, `agent_for_module`, `agents_using_step` and
  `read_agent_files`. `da_agent_list._reads_of` finds **any** `x["NAME"]` or `.get("NAME")` whose text is
  an agent name, without checking that it comes from a result key. That is too loose for a link.
- Agent settings live in the rulebook policy (`agent_*` fields, `agent_standard_on`). The agent list needs
  PyYAML; without it `agent_entries` is empty.
- `build_index` (`da_build_code_index.py`) builds the code links in Full and Delta. Delta reuses saved
  data of unchanged files. It gets no policy today.
- `check_layer_a` in `da_build_checks.py` has `context.start_texts`, `context.agent_files` and the
  `agent_warnings` list, which already reaches the Build tab and the handoff summary.
- `da_rule_impact_risk.users_of` gives the user counts behind the risk.
- **The hover bug:** `da_capability_map_callbacks.py::show_hover` has two outputs, but its last line
  returns only the list of card lines. So Dash raises an error unless there are exactly two lines.

## 2. Pieces

### Part 1. The map hover bug

| # | Piece |
|---|---|
| H1 | `show_hover` returns the lines **and** `scope`. The test must fail before the fix and cover a module, a capability, a function and an unknown bubble |

### Part 2. Read the links (plain code, no AI)

| # | Piece |
|---|---|
| L1 | New module `src/agents/da_agent_links.py`. For every workflow and step file it lists the fields each agent **writes** and the fields it **reads** from another agent |
| L2 | **Writes:** `return {"<result key>": {"<AGENT>": {"<field>": ...}}}`, also when the inner dict is one local name set once in the same function. Any other shape: "writes not clear" for that file |
| L3 | **Reads:** start from a Per-agent result key, then the agent, then the field, with `[...]` or `.get(...)` in any mix, also through one local name set once in the same function. Agent clear but field not: "field not clear" |
| L4 | **Never guess.** A read through a variable agent name, or a text that equals an agent name but does not come from a result key, is not a link. Per file, count the first kind as "not clear" |
| L5 | A link has: reading agent, reading file and line, writing agent, field (or not clear), and the writing file when exactly one is known. A file used by two agents counts for both |
| L6 | An agent reading its **own** results is not a link. Reserved state keys are not links |
| L7 | **Disagreements with the agent list:** (a) reads an agent that its entry does not list; (b) **(chat)** lists an agent, but no read was found. (b) is a note, not a warning, because the list may only set the running order. Saved here, shown by G38 |

### Part 3. Save them with the index

| # | Piece |
|---|---|
| S1 | A **separate** file `da_agent_links.json` beside the other index files. Never add these links to `da_code_graph.json`: Find related, the clusters and the capability suggestions must not change (Q2) |
| S2 | Worked out again at every Full **and** Delta rebuild, for all agent files. Uses the **active** rulebook's Agent standard card. Saved together with the index or not at all |
| S3 | A problem here never fails the rebuild. The job panel shows one line: "Agent links: N links between M agents, K not clear", or the reason there are none (standard off, list not found, PyYAML not installed) |
| S4 | The file keeps a fingerprint of the agent settings. When the card changed after the last rebuild, the places in Part 4 say "The Agent standard card changed. Rebuild the index to refresh agent links." |
| S5 | No file, or an older index: every screen works as today |
| S6 | The setting patterns start with `src/`, and index paths may not. The plan says how the two are matched, with a test |

### Part 4. Show them

| # | Piece |
|---|---|
| V1 | **Enhance, impact card:** a new part "Agents that read this program's results". One line per link: "<AGENT> reads `<field>` from <AGENT> (<file>, line N)", with "Switched off" when it is. Not clear: "<AGENT> reads <AGENT>, field not clear" |
| V2 | **Capability map:** a switch "Show agent links", off at the start. On: dotted lines in one new colour from `da_styles`, with a legend entry. Hover on a module adds "Agent: <NAME>", "Read by: ..." and "Reads: ..." |
| V3 | A module that belongs to an agent shows its agent links at level 3 without the switch |
| V4 | Agent lines do not change bubble size, role colour, "Used by" numbers, "Top 3 links" or the call slider |
| V5 | **Rule impact report and PDF:** a new column "Agent readers". **(chat)** Direct agent readers count as users for the risk, and the reason says so: "Logic change, used by 2 modules and 3 agents". Hours do not change |
| V6 | No agent data: none of these parts, columns or switches is shown |

### Part 5. Warn when a field another agent reads goes away

| # | Piece |
|---|---|
| W1 | In a build round, for each changed agent file: fields written at the start of the run, minus fields the same agent writes after this round (all its step files together) |
| W2 | A lost field that another agent still reads gives a warning: "`<field>` is gone from <AGENT>, but <AGENT 2> still reads it (<file>, line N)." Readers come from `da_agent_links.json`, with files of this round and the workspace copy read fresh, so a reader fixed in the same request gives no warning |
| W3 | If the new code writes in a way that is not clear, no "gone" warning. Instead one line: "Could not check whether <AGENT> still writes `<field>`." |
| W4 | It uses the existing `agent_warnings` path: Build tab and handoff summary. It never fails a round and is never sent to the Generator as something to fix |
| W5 | Runs only when the request's pinned rulebook has Agent standard on (Q12) |

## 3. Steps (suggested)

1. Part 1. 2. Part 2 on the demo agents. 3. Part 3. 4. V1. 5. V2 to V4. 6. V5. 7. Part 5, screenshots,
full checks, code review, PR.

## 4. Tests

| # | Test |
|---|---|
| T1 | Every read and write shape in L2 and L3, each with one unclear example. No link from a plain text that equals an agent name |
| T2 | Two agents in one folder, and one step file used by two agents |
| T3 | Full and Delta give the same links. Delta after only the card changed gives the new links |
| T4 | Standard off, no list file, no PyYAML, broken YAML, broken Python file: the rebuild passes, with the right line |
| T5 | Find related, clusters, suggestions and map numbers are the same with and without agent links (characterisation tests first) |
| T6 | Impact card, map (switch off, on, level 3), report and PDF, each with links, without links, and with a switched-off agent |
| T7 | Field removed, renamed, moved to another step file of the same agent, and reader fixed in the same round: a warning only for the first two |
| T8 | A request pinned to a version with the standard off gets no new warning |
| T9 | Browser test at 1366 px: hover gives no error, the switch works, nothing overlaps |

## Screens and flows this touches

**Enhance, impact card**

| Item | Mark |
|---|---|
| Callers list, 2-level users, "could not be checked" text | stays |
| "Agents that read this program's results" | new (V1) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Capability map**

| Item | Mark |
|---|---|
| Back, Top, breadcrumb, search, Jump, filter, Map / Links view, sort, chips, panel, details | stays |
| Show unassigned, Top 3 links, two steps, calls slider, Open, Clear focus | stays |
| Hover card | changes: works again (H1); agent lines for agent modules (V2) |
| Legend | changes: agent link entry while such lines show (V2) |
| "Show agent links" switch | new (V2) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Rule impact report and PDF**

| Item | Mark |
|---|---|
| Every page, column and button | stays |
| Risk and its reason | changes (value only): agent readers count (V5) |
| "Agent readers" column | new (V5) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Build tab, handoff summary and index job panel**

| Item | Mark |
|---|---|
| Warnings list | changes (value only): the Part 5 lines |
| Index job panel | changes (value only): the S3 line |
| Everything else | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

- An index from before G31 has no `da_agent_links.json`: all screens work as today until the next rebuild.
- Saved impact results and rule impact reports have no agent part. New fields have empty defaults, and old
  reports and PDFs open as they were.
- No database table changes.

## Protected folders

No step changes `ops/` or `.claude/`. If the plan finds one needed, stop: Gian or Claude chat makes that
change.

## Out of scope

- The Agents list and the agent card in Enhance (Fix G38). Find related programs.
- Following a result through more than one local name, a helper function or a class.
- The other G32-a items.

## Acceptance criteria (Given / When / Then)

- G31-1 Given the capability map, when the mouse moves over any bubble, then the card shows and there is no
  server error.
- G31-2 Given an agent that reads a named field of another agent, when the index is rebuilt, then the link
  is saved with both agents, the field, the file and the line.
- G31-3 Given a developer enhances a program whose results another agent reads, then the impact card names
  that agent and the field.
- G31-4 Given the map, when "Show agent links" is off, then it looks as before; when on, dotted agent lines
  show.
- G31-5 Given a round that removes a field another agent reads, then a warning names both agents and the
  field, and the round's result does not change.
- G31-6 Given Agent standard off, then every screen and result is the same as before G31.
- G31-7 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Admin, Build and test: the Agent standard card is filled in and on.
2. Admin, Repository and index: Delta rebuild. Read the "Agent links" line.
3. Open the capability map, turn on "Show agent links", and compare two links you know with the code.
4. Move the mouse over a few bubbles: the card shows each time.
