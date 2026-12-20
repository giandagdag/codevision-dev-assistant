# Fix G28: Change the criterion goes back to Understand (before the first build)

Version 1.0 APPROVED, 18 Dec 2026 09:05 SGT. Source: Gian's decision on #173 (18 Dec 08:59: "go
ahead with your recommendations") and his answers to the assumptions below. Background: G23 U5
blocks Accept approach when a design decision clashes with an accepted criterion. "Change the
decision" works. "Change the criterion" was parked (G23 step 4, issue #173) because a confirmed
request cannot move from Approach back to Understand. Queued after G27.

Branch `phase-g-fix-28`, cut from the newest `origin/auto/phases-7-10` after G27 is merged.
Builder: commit this spec as `specs/fix-g-28.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G28 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net
must stay green). Builds on G23 U5 and the #175 answer (Option B): do not undo them.

## Assumptions for Gian

1. Changing the criterion makes a new agreement version (v2), and Understand's checks (G23 U1 and
   U2, the rule and gap checks) run again before he confirms it. **Yes.**
2. After he confirms v2: if v2 changes only criteria, the request skips Discover (the similar-code
   results are kept, because Discover searches with the title, objective, expected behaviour,
   references and targets, not the criteria) and goes straight to a new Approach. If v2 also
   changes the title, objective, expected behaviour, references or targets, Discover runs again
   first. **Yes.**
3. The new Approach starts with the old design decisions filled in, except the one that clashed.
   **Yes.**
4. The path only exists before the first build (Approach and Ready to build). After a build, the
   existing revision path stays the way to change a criterion. **Yes.**
5. The button shows only on the G23 clash card, not as a general "Back to Understand" button.
   **Yes.**

Confirmed by Gian, 18 Dec 2026.

**Chosen by Gian, 20 Dec 2026 (issue #192, Option A on all four):**
1. C6 needs a way back, so two reverse moves (CLARIFICATION_IN_PROGRESS to APPROACH_PROPOSED and to
   READY_TO_BUILD) are added in a separate table used only by Cancel the change, not in
   `ALLOWED_MOVES`.
2. The build gate accepts the kept Approach round when a `discover_skipped` audit links its version
   to the request version.
3. The clash card is new UI with both buttons; the Refine requirement box is the criteria editor
   under CLARIFICATION_IN_PROGRESS.
4. A clash with an Understand decision shows only Change the decision.

## Code facts (read 18 Dec on `phase-g-fix-23`)

- `src/pydantic_classes/da_models.py` `ALLOWED_MOVES`: APPROACH_PROPOSED goes only to
  READY_TO_BUILD or ESCALATION_REQUIRED; READY_TO_BUILD only to APPROACH_PROPOSED, BUILDING or
  ESCALATION_REQUIRED; CONFIRMED_FOR_DISCOVERY only to SEARCHING or ESCALATION_REQUIRED. Nothing
  goes back to CLARIFICATION_IN_PROGRESS.
- Discover's search words come from `da_discover_queries.build_queries` and
  `da_discover_agent._record_summary`: title, objective, expected behaviour, references, targets,
  functions in scope, and (summary only) decisions. Criteria are not used.
- G23 U5: `da_approach_checks.decision_conflicts(record, approach)` (line 420) and
  `da_approach_flow.accept_approach` (line 488).
- Approach rows: `da_approach_versions`, `da_test_plans`, `da_approach_state`
  (`db_tbl_da_approach.py`). Discover rows: `da_discovery_results`, `da_discovery_state`.
  Records: `da_request_records` (one row per version).

## What we build

| # | Piece |
|---|---|
| C1 | **Change the criterion button (the G23 step 4 half).** On the G23 clash card at Approach (APPROACH_PROPOSED or READY_TO_BUILD, before any build), a second button **Change the criterion** sits next to Change the decision. It opens a confirm: "This takes the request back to Understand so you can change AC-2. Your design answers are kept, except DD-2. The build plan will be made again." Buttons: **Go back to Understand** and **Cancel**. Shown only on the clash card (assumption 5) and only before the first build (assumption 4). A request with any build row never shows it |
| C2 | **New moves.** Add APPROACH_PROPOSED to CLARIFICATION_IN_PROGRESS and READY_TO_BUILD to CLARIFICATION_IN_PROGRESS (C1 only), and CONFIRMED_FOR_DISCOVERY to DISCOVERY_CONFIRMED (C4 only). Each move is used only by these pieces; the plan names the one function that makes each move. No other code path may use them (a test calls every other mover and checks it refuses) |
| C3 | **Back in Understand.** The request opens at Understand with the criteria editor on the clashing criterion (here AC-2), its text pre-filled, and the chat line "Back in Understand to change AC-2. Decision DD-2 says <decision text>." Editing and confirming make the agreement **v2** (a new `da_request_records` row, as a revision does). Understand's checks run on v2 before Confirm: G23 U1 and U2, the rule check and the gap check, with the G24 V3 rule (check what changed and what it contradicts). Audit `criterion_change_started` (request, criterion ID, decision ID, from status) |
| C4 | **Discover only when its search words changed.** On Confirm of v2, compare v1 and v2 on: title, objective, expected behaviour, references, targets, functions in scope. **None changed:** keep the existing Discover results, move CONFIRMED_FOR_DISCOVERY to DISCOVERY_CONFIRMED, chat line "Similar code is unchanged: only criteria changed, so I kept the earlier search results." Audit `discover_skipped` (request, v1, v2). **Any changed:** run Discover as today (SEARCHING), chat line "The summary changed, so I searched for similar code again." |
| C5 | **New Approach with old answers.** The new Approach is made from v2. Design decisions are pre-filled from the last Approach, except the decision named in the clash, which is asked again. The build plan and test plan are made again from v2 (they come from the criteria). The old Approach version and test plan stay saved as history and are no longer the current ones; nothing is deleted. The G23 U5 check runs on the new Approach as on any new one |
| C6 | **Undo before confirming.** While in Understand after C1, before Confirm of v2, a **Cancel the change** button returns the request to the Approach it came from, unchanged (v1, same Approach, same status), with the chat line "Change cancelled. Back to your approach." Audit `criterion_change_cancelled` |

## Screens and flows this touches

**Approach, G23 clash card**

| Item | Mark |
|---|---|
| Block sentence ("Decision DD-n says ..., but AC-n expects ...") | stays |
| Accept approach (blocked while the clash stands) | stays |
| Change the decision | stays |
| Change the criterion | new (C1; parked in G23) |
| Confirm "Go back to Understand" / Cancel | new (C1) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Understand, after Change the criterion**

| Item | Mark |
|---|---|
| Criteria editor | changes: opens on the clashing criterion with its text pre-filled (C3) |
| Chat line "Back in Understand to change AC-n ..." | new (C3) |
| Rule check, gap check, U1 and U2 conflicts and the question card | stays (run on v2 as on any edit, C3) |
| Confirm button | changes: confirms v2 and continues per C4 |
| Cancel the change | new (C6) |
| Version label (v1, v2) | changes (value only): shows v2 |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Discovery tab**

| Item | Mark |
|---|---|
| Similar-code results | stays when kept (C4); changes when Discover runs again |
| Chat line "Similar code is unchanged ..." or "The summary changed ..." | new (C4) |
| Search again (Fix G7 D1) | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Approach, the new one after v2**

| Item | Mark |
|---|---|
| Design questions and decisions | changes (value only): pre-filled from the last Approach, except the clashing one (C5) |
| Build plan and test plan | changes: made again from v2 (C5) |
| Accept approach, Change something, Get help | stays |
| Versions list (if shown) | changes (value only): the old Approach shows as an earlier version |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Saved values**

| Item | Mark |
|---|---|
| Request status | changes: three new moves, each used only by C1, C4 and C6 (C2) |
| `da_request_records` | changes: a v2 row is added on Confirm (C3) |
| `da_discovery_results`, `da_discovery_state` | stays when Discover is skipped; new rows when it runs again (C4) |
| `da_approach_versions`, `da_test_plans`, `da_approach_state` | changes: a new current Approach and test plan; the old ones stay as history (C5) |
| Audit `criterion_change_started`, `discover_skipped`, `criterion_change_cancelled` | new |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Protected folders:** no step changes `ops/` or `.claude/`.

## Saved data from older versions: what still reads it

- Requests at Approach before G23 skip the U5 check (#175, Option B), so they show no clash card
  and no Change the criterion button. Nothing changes for them.
- Requests at Approach after G23 and before G28 that have a clash get the button when opened.
- Approach versions and records saved before G28 read as today. A request whose only record is
  v1 works as today.
- Old-data pack (G12 R1) gains a row: a request at APPROACH_PROPOSED with a U5 clash, saved
  before G28.

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G28-1 | Given the Username check request at Approach with AC-2 'Username is too short.' and DD-2 "Print INVALID USERNAME for all failures", the clash card shows Change the decision and Change the criterion |
| G28-2 | Given G28-1, when Change the criterion then Go back to Understand, the request is at Understand with AC-2 pre-filled and the C3 chat line; audit `criterion_change_started` |
| G28-3 | Given G28-2, when AC-2 is changed to print 'INVALID USERNAME' and confirmed, record v2 exists, U1/U2 and the rule check ran on it, Discover did not run, the Discovery results are the v1 ones, and the C4 "unchanged" line shows; audit `discover_skipped` |
| G28-4 | Given G28-2, when the expected behaviour is also changed and v2 confirmed, Discover runs again and the C4 "changed" line shows |
| G28-5 | Given G28-3, the new Approach has the old decisions pre-filled except DD-2, a new test plan from v2, and the old Approach is kept as an earlier version |
| G28-6 | Given G28-2, when Cancel the change, the request is back at the same Approach, v1, same status; no v2 row; audit `criterion_change_cancelled` |
| G28-7 | Given a request with a build row, the clash card (if any) does not show Change the criterion |
| G28-8 | Given a request at Approach from before G23, no clash card and no button (with #175 B) |
| G28-9 | Every other function that changes a request's status refuses the three new moves |
| G28-10 | Old-data pack row passes; full pytest green; G12 safety net green; G23 tests green |

## Work-test lines for Gian (after merge)

1. New request with a criterion that clashes with a design decision: at Approach press Change the
   criterion, fix the criterion, confirm. The new Approach keeps your other answers.
2. Same, but press Cancel the change: you are back at the same Approach.
