# Upgrade I: architecture map in the Project charter, layer rules, a conformance report, layer flags in builds

Version 1.0 APPROVED, 8 Dec 2026 21:04 SGT (Gian: "Yes all approved."). From the project chat on 8 Dec: the director wants the CodeVision
layered architecture (an interactive SVG with moving flow dots and click-for-definition cards) in the
Project charter, and used as a foundation for how the Developer Assistant builds and tests code. Gian
confirmed with the director that the diagram is the **current** design, and approved the recommended
order: embed, rules, report-only scan, then flag (never block) new builds.

**Queued after Fix G15 is merged.** Branch `upgrade-i`, cut from the newest `origin/auto/phases-7-10`
after G15. Builder: commit this spec as `specs/upgrade-i.md` first. Normal build: plan with
`## Steps`, plan review, small steps with tests, code review (max 3 rounds, results in the plan), full
pytest, ruff, smoke check, screenshots. Commit subjects "I step N". PR into `auto/phases-7-10`; the
chief merges. **G13 Part 0 (Z1 to Z5) applies word for word**: no working function may break; add
characterisation tests for the Project charter (G4 A7 layout, edit mode, one version per save),
Upgrade H (impact report, Publish, rule undo), G12 whole-version undo, and Layer A findings.

## 0. The one hard rule: the real architecture never enters this repo

The repo is **public**. The real diagram is a bank document (it carries a date watermark).

- The real SVG, real layer names, real component names and real rules are entered **only at work**,
  through the Admin console, and stored in `devassist.db` (or a folder outside the code, like
  `DA_CODE_INDEX_DIR`).
- The repo holds only the made-up **Harbour Loans** demo architecture (section 6) and a small made-up
  demo SVG drawn by the builder (no bank names, no copied shapes).
- No test, fixture, screenshot, log or spec may contain the real names. The AF-2 label scan gets a new
  check: a short denylist in a git-ignored file (`logs/arch_denylist.txt`, filled by Gian at home if
  he wants it) is searched for in every tracked file; empty or missing file = check skipped.

## Screens and flows this touches

Admin: Project charter (new Architecture map and Architecture rules sections), a new Architecture
report. Developer Assistant: Approach tab (new "Where this goes" line), Build and Test Layer A
(new warning kind), Independent Tester report, Handoff PR summary. Nothing else.

## Saved data from older versions: what still reads it

Charter versions saved before Upgrade I open as today, with the two new sections showing "Not set".
Requests made before Upgrade I show "Where this goes: not agreed (request made before Upgrade I)"
and get no layer findings. No data change is needed.

## Part 1. Architecture map in the charter (the whole SVG, as is)

| # | Piece |
|---|---|
| M1 | **Upload.** Charter edit mode gets "Architecture map": Upload SVG, Replace, Remove. Checks before saving: file ends `.svg`, at most 5 MB, parses as XML with the standard library, root element is `svg`, **no `<!DOCTYPE`** (refused, plain message). Stored with the charter version (one charter save = one version, as today). The file is kept byte for byte: no resizing, no rewriting, no stripping |
| M2 | **Show it.** Charter view shows the map full width, below Purpose, in an `html.Iframe` whose `src` is a server route (for example `/da/charter/map/<version>.svg`). The route sends `Content-Type: image/svg+xml`, `Cache-Control: no-store`, and a `Content-Security-Policy` that blocks all network calls (`default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:`). The iframe has `sandbox="allow-scripts"` and **no** `allow-same-origin`, so the SVG's own script runs (moving dots, click cards) but cannot reach the app, its cookies or its pages. Height 80vh at 1366 and 1920, its own scroll if taller |
| M3 | **Open full screen** link under the map opens the same route in a new tab. Last updated date and the Admin who uploaded it shown under the map |
| M4 | **Versions.** Charter version history lists "Architecture map replaced" in the change summary; restoring a charter version restores its map (G12 whole-version rule) |
| M5 | No map uploaded: the section shows "No architecture map yet. Admin can upload one in edit mode." Developers see the map read only |

## Part 2. Architecture rules (what the AI and the checks actually read)

The picture is for people. The rules are a small table the code can read.

| # | Piece |
|---|---|
| R1 | **Layers.** Charter gets "Architecture rules", edited by Admin, saved with the charter version: a Layers table (ID like L0, name, "What it owns" one line) and a Components table (name, layer, one-line role, path patterns and/or catalog capabilities that belong to it). A component may list more than one capability (same as G6 modules in more than one capability) |
| R2 | **Allowed calls.** A table of from-layer to to-layer that are allowed. Anything not listed is not allowed. Plus **gateway rules**: "calls to <external system> only through <component>" (external system = an import name or URL prefix pattern, for example `requests`) |
| R3 | **Map and rules check (no AI).** On save, the DA reads every `<text>` label in the uploaded SVG and compares with the component names. It shows "In the map but not in the rules: ..." and "In the rules but not in the map: ...". A warning only; saving is allowed |
| R4 | **Short text for the AI.** A plain function builds a compact text of the rules (layer names, owns lines, allowed calls, gateway rules), under 600 tokens; only this goes to the AI, never the SVG |
| R5 | Rule changes go through Upgrade H: adding, changing or deleting a layer, component, allowed call or gateway rule produces the impact report before Publish |

## Part 3. Architecture report (report only, nothing blocks)

| # | Piece |
|---|---|
| A1 | Admin, new "Architecture report" button (charter page and Capability catalog). Uses the existing index and code links (G6 and G11) to place each indexed module on a component (path pattern first, then capability; "Not placed" if neither), then lists every import or call that breaks an allowed call or a gateway rule |
| A2 | Output: on screen a summary (modules placed, not placed, breaks per layer pair), and a PDF with the standard library PDF writer (same as D1 and Upgrade H): per break the file, line, from component, to component, rule broken |
| A3 | A run is saved with the rules version it used, so a later run can say "12 fewer breaks than last time" |
| A4 | No AI in A1 and A2. Runs as a background index job with the right-hand job panel (Phase 11 fix 3) |

## Part 4. Builds: where the code goes, and flags (never blocks)

| # | Piece |
|---|---|
| B1 | **Approach: "Where this goes".** For each planned file the planner picks a component from the rules (R4 text in its prompt) and says why in one line. Shown on the Approach tab; the developer can change it from a dropdown before approving. Enhance requests start with the component the existing module is placed on (A1) |
| B2 | **Builder prompt** carries only the chosen layer's "owns" line, its allowed calls and gateway rules |
| B3 | **Layer A plain-code check (AST, no AI).** For each planned file: an import of another CodeVision module whose component is in a layer this layer may not call, or an import matching a gateway rule's external system outside the gateway component, gives a **warning** finding: "partner_feed.py line 4 imports requests directly; calls to outside systems go through Partner link". Warnings do **not** use a repair round and do not stop Layer B |
| B4 | The Tester report lists architecture warnings under their own heading; a build with any becomes **Ready with warnings**, never Not passing. The Handoff PR summary lists them as accepted risks |
| B5 | No rules set: B1 to B4 are skipped and Approach shows "Where this goes: no architecture rules yet" |

## 5. Acceptance

| ID | Given / When / Then |
|---|---|
| UI-1 | Given the demo SVG uploaded, then the charter shows it in a sandboxed iframe, its script runs (the demo dot moves and a click shows the demo card, Playwright), and `document.cookie` read inside the SVG is empty |
| UI-2 | Given an SVG with `<!DOCTYPE`, a non-SVG file, or a 6 MB file, then upload is refused with a plain message and nothing is saved |
| UI-3 | Given a charter saved with a map, then one new version exists and restoring the previous version removes the map |
| UI-4 | Given the demo rules and an SVG with one extra label, then R3 lists it under "In the map but not in the rules" |
| UI-5 | Given the demo rules, then the R4 text is under 600 tokens (word count x 1.4) and contains every allowed call |
| UI-6 | Given demo modules where one Service imports `requests`, then the Architecture report lists it with file and line, and the PDF downloads |
| UI-7 | Given a request whose plan puts a file in Data access, then Approach shows "Where this goes", the developer can change it, and the choice is saved |
| UI-8 | Given generated code breaking a gateway rule, then Layer A shows a warning, no repair round is used, Layer B runs, and the label is Ready with warnings |
| UI-9 | Given no rules set, then builds behave exactly as before Upgrade I (characterisation tests) |
| UI-10 | Given the denylist file with one word placed in a tracked file, then the AF-2 check fails; given no denylist file, then it is skipped |
| UI-11 | Charter layout at 1366 and 1920 still meets G4-20 with the two new sections full width |
| UI-12 | Z2 characterisation tests and the AF-2 label scan pass |

## 6. Demo architecture (made up, the only one in the repo)

Harbour Loans demo app. Layers: L0 Screens (no business logic), L1 Services (business rules), L2 Data
access (the only layer that touches the database), L3 External links (the only component that calls
outside systems). Allowed calls: L0 to L1, L1 to L2, L1 to L3. Gateway rule: calls to `requests` only
through "Partner link". Demo SVG: 4 boxes, 3 arrows, one moving dot, one click card. Drawn by the
builder from these words only.

## 7. Work test (for `docs/build-work-test.md`)

1. Admin, Project charter, edit: upload the real architecture SVG. Check the dots move and a click
   opens the card. Press Open full screen.
2. Enter the real layers, components, allowed calls and gateway rules (from the diagram's "What each
   layer owns" and dependency notes). Read the map and rules check and fix any name that differs.
3. Run Architecture report. Read the breaks with the team before any build uses the rules: if most
   modules break a rule, the rules or the code need a talk first.
4. One new request: check "Where this goes" on Approach and any warning in the Tester report.

## 8. Out of scope (later phase, needs its own approval)

- Blocking builds on architecture breaks.
- Contract tests per component (for example a component's output checked against a shared JSON
  format, run-twice-does-nothing, resume after stop).
- Refactoring existing code to fix breaks found by the report.
- Drawing or editing the SVG inside the Developer Assistant.
