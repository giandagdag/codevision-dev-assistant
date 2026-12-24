# Fix G38: an agent as one item, in the catalog and in Enhance

Version 1.0 APPROVED, 22 Dec 2026 SGT. Part B of the work split out of Fix G30. Part A is Fix G31, and
this fix uses its data. All choices were settled with Gian in three question rounds; choices added by
Claude chat are marked **(chat)**.

**Lane: full.** **Queued after Fix G31.** Branch `phase-g-fix-38`, cut from the newest `origin/main`.
Builder: commit this spec as `specs/fix-g-38.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff,
smoke check, screenshots. Commit subjects "G38 step N". PR into `main`; the chief merges. **G13 Part 0
(Z1 to Z5) applies word for word**: no working function may break.

## Confirmed by Gian, 22 Dec 2026

| # | Decision |
|---|---|
| Q3 | Code and agent list disagree: shown to Admins as a warning, never a block |
| Q4 | An agent is a **group on top** of its files. Each file keeps its own capability and approval. A step file used by two agents shows under both |
| Q5 | Switched-off agents are included, with "Switched off" |
| Q6 | In Enhance the agent is one card with its files. The developer ticks what he will change. The other files are background for the AI |
| Q9 | A third button in the catalog, "Agents (N)", beside Capabilities and Review queue |
| Q10 | Agent standard card not filled in: one line that says what to do. No empty table, no error |
| Q11 | The Agents list is for Admins only |
| Q12 | A request keeps its pinned rulebook |

## 0. The hard rule from G30 still applies

The repo is **public** and the bank's agent standard is Restricted. Only the made-up Harbour names may
appear in code, tests, screenshots, PR and issues. The denylist check covers this branch.

## 1. Code facts (read 22 Dec at 69659d9, before G31 and G37)

- The catalog's two buttons come from `da_admin_catalog_tab.view_options` (a `SegmentedControl`). The
  address keeps the view.
- G37 changes the Admin page to build a tab when it opens. **This fix follows the pattern G37 leaves**; the
  plan reads it first.
- Enhance finds single files: `da_enhance_flow._search` returns `Candidate` rows, and the best match is
  ticked. `_chosen_candidates` refuses a path that no search showed. A file in no capability needs a pick.
- A plan holds 5 files by default (`max_files`, an Admin setting).
- The index holds Python files only, so the agent list file (YAML) is never a search result. Since G30 the
  AI may change that file in the file plan, and Approach then says a senior reviews it.

## 2. Pieces

### Part 1. Agents as items

| # | Piece |
|---|---|
| A1 | G31's `da_agent_links.json` also holds each agent: name, description from the list, on or off, workflow file, step files, listed prerequisites. If G31 already saves some of this, reuse it. Never keep it in a second file |
| A2 | A step file belongs to an agent when its workflow file imports it (`agents_using_step`, from G30) |
| A3 | An entry whose workflow file is not found still shows, with "Workflow file not found" |

### Part 2. Admin, Capability catalog: "Agents (N)"

| # | Piece |
|---|---|
| B1 | Third button "Agents (N)". N counts all agents, on and off |
| B2 | One row per agent: name, On or "Switched off", number of files, "Reads" (agents), "Read by" (agents), and a warning mark when code and list disagree. Sorted by name, with a search box |
| B3 | A click opens the row: description, workflow file, each step file with its own capability (or "Unassigned"), the fields it writes, and every link with field, file and line |
| B4 | Warnings, in plain words: "Reads <AGENT>, but the agent list does not name it." As a grey note: "The list names <AGENT>, but no read was found. It may only set the running order." |
| B5 | Read only. No Approve, Reject or Edit here. Capabilities are changed where they are today |
| B6 | Before it can work, one line and nothing else: standard off: "Fill in the Agent standard card, then rebuild the index."; card on but no data yet: "Rebuild the index to see your agents."; card changed: G31's rebuild line above the last known list; list not readable: the reason |
| B7 | The view has its own address, so F5 and a shared link open it |

### Part 3. Enhance: the agent card

| # | Piece |
|---|---|
| C1 | The card shows when the developer's text names an agent (capitals, spaces and underscores do not matter) or when a found file belongs to one. At most 2 agent cards, best match first **(chat)** |
| C2 | The card: agent name, On or "Switched off", description, its files with tick boxes. Files outside any agent stay in the list as today |
| C3 | Only the best match is ticked, as today. Nothing else is ticked for him. If only the agent's name matched, the workflow file is the best match **(chat)** |
| C4 | A file in two agents shows in both cards with one shared tick, and counts once |
| C5 | The card's files are saved as candidates of that search, with a new "how found" value "agent". So he can confirm them, and the refusal of unknown paths stays |
| C6 | The agent list file is not tickable. A line says: "The agent list can be changed later in the plan. A senior reviews it." |
| C7 | **Background for the AI:** for the files he did not tick, Understand and Approach get facts, not full code: file, functions, fields written and read **(chat)**, at most 20 files. It keeps the message to the AI small. The prompt says these files are not part of the change |
| C8 | More files ticked than the plan limit: today's behaviour, unchanged |
| C9 | The agent data comes from the index. The card shows only when the request's pinned rulebook has Agent standard on (Q12). No data: Enhance works as today |

## 3. Steps (suggested)

1. Part 1. 2. B1 to B3. 3. B4 to B7. 4. C1 to C6. 5. C7 to C9. 6. Screenshots with the demo agents, full
checks, code review, PR.

## 4. Tests

| # | Test |
|---|---|
| T1 | Two agents in one folder; one step file in two agents; an entry with no workflow file; an agent that is off |
| T2 | Agents view: each line of B6, the right count, search, an opened row, both kinds of disagreement |
| T3 | The other two catalog buttons, their counts and every action are the same as before (characterisation tests first) |
| T4 | A developer gets the refusal on the Agents view address and on its calls |
| T5 | Enhance: found by agent name (three spellings), by one of its files, by neither. The ticks are as in C3 |
| T6 | A shared file ticked in one card is ticked in the other and saved once |
| T7 | A path that no search or card showed is still refused |
| T8 | The unticked files reach the AI message as facts, never as full code, and never enter the targets |
| T9 | Standard off, or a pinned version with it off: Enhance is the same as before |
| T10 | Browser test at 1366 px: the view opens by click and by address after F5, and nothing overlaps |

## Screens and flows this touches

**Admin, Capability catalog**

| Item | Mark |
|---|---|
| Capabilities and Review queue buttons, their content, counts and actions | stays |
| Search box, New capability, Suggest, Find related, map link | stays |
| "Agents (N)" button and its view | new (Part 2) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Enhance, find the program**

| Item | Mark |
|---|---|
| Search text, Search again, candidate table, capability pick, "Yes, that's it", mark as fix | stays |
| Tick boxes | stays; a file inside an agent card is ticked there |
| Agent card and the agent list line | new (C2, C6) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Understand and Approach**

| Item | Mark |
|---|---|
| Every control and text | stays |
| What the AI receives | changes: background facts for an agent's other files (C7) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

- Enhance requests saved before G38 have no agent candidates and open as they are. The old "how found"
  values stay valid.
- An agent links file made by G31 without the agent items: B6 "Rebuild the index to see your agents."
- Capabilities, tags and approvals are only read.

## Protected folders

No step changes `ops/` or `.claude/`. If the plan finds one needed, stop: Gian or Claude chat makes that
change.

## Out of scope

- Editing the agent list or switching an agent on or off from Admin.
- Giving a whole agent one capability. Building a new agent (G30 covers its checks).
- Running a real agent.

## Acceptance criteria (Given / When / Then)

- G38-1 Given the card is filled in and the index is rebuilt, when an Admin opens "Agents (N)", then every
  agent in the list shows, on or off, with its files and links.
- G38-2 Given an agent whose code and list entry disagree, then its row shows a warning in plain words, and
  nothing is blocked.
- G38-3 Given Agent standard off, when "Agents" is opened, then one line says what to do.
- G38-4 Given a developer enters an agent's name in Enhance, then one card shows the agent and its files, and
  only the best match is ticked.
- G38-5 Given he ticks some files, then only those are targets, and the AI gets facts about the others.
- G38-6 Given any file's capability, then it is the same before and after G38.
- G38-7 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Admin, Repository and index: Delta rebuild.
2. Capability catalog, Agents: the number equals the entries in your agent list, and switched-off ones show.
3. Open one agent you know. Check its files and its "Read by" line.
4. As a developer: Enhance, type that agent's name, and check the card and the ticks.
