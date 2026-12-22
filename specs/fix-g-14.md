# Fix G14: Admin rule publishing choices, a real impact progress line, Find related always answers

Version 1.0 APPROVED, 7 Dec 2026 20:42 SGT (Gian: full authority; "Make sure no existing and
completely working functions are affected"). From `claude/work-test-2026-12-07-findings.md` W7-14,
W7-16, W7-17. **Queued after Fix G13 is merged.** Branch `phase-g-fix-14`, cut from the newest
`origin/auto/phases-7-10` after G13. Builder: commit this spec as `specs/fix-g-14.md` first. Normal
build: plan with `## Steps`, plan review, small steps with tests, code review (max 3 rounds, results in
the plan), full pytest, ruff, smoke check, screenshots. Commit subjects "G14 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies here word for word**, with the
characterisation tests covering Upgrade H (H-1 to H-23), G11 Find related (G11 Part 2 acceptance)
and G12 V/U (version summary PDF, whole-version undo).

## Screens and flows this touches

Admin: UI standards, Coding standards (incl. Design advice), the job panel, History, Capability catalog
(Find related). Developer screens: none.

## Saved data from older versions: what still reads it

Drafts and impact reports saved by Upgrade H (`da_rulebook_draft.json`, `da_rule_impact_job.json`,
`da_rule_impact_reports/`) read as today. A job status file stuck at "running" from before G14 is
shown as failed by I5. Old-data pack rows for both.

## Part 1. Check impact or Publish now (W7-16)

| # | Piece |
|---|---|
| I1 | On **UI standards** and **Coding standards** (rules, design advice, blocked imports), Save becomes two buttons: **Check impact** (today's Upgrade H flow, unchanged) and **Publish now** |
| I2 | **Publish now** runs the same checks as `save_from_form`, asks for a change note (required, 10+ characters) and saves a new version at once, no draft, no report. Confirm box: "Publish v<N+1> without an impact report? New requests use it from now; requests in progress keep their version." Audited `rule_published` with `report_id: none`. If a draft exists, Publish now is refused with "Discard or publish the draft first" |
| I3 | Other tabs (Build and test, models, escalation, charter, catalog) save as today: they cannot change how existing code is judged, so no impact report is offered. Brand colour and font constants are on UI standards and get both buttons |

## Part 2. The impact report shows it is alive (W7-17)

| # | Piece |
|---|---|
| I4 | The job panel line shows the stage and count: "Checking rule impact: exact scan, 120 of 480 modules", then "AI check, 3 of 25 modules (about 6 min left)". Time left from the average of the calls done so far. The status file is written after every module, not only at the end |
| I5 | **Stale-job check.** A job whose status file has not changed for 5 minutes (AI stage: 3 times the slowest call so far, at least 5 minutes) is shown as **Failed: no progress for N minutes**, with the last stage and count. Publish then asks "Publish without an impact report?" (Upgrade H D5). Audited `rule_impact_stalled` |
| I6 | The draft banner shows the same line as the job panel, so Admin sees progress on the tab itself |

## Part 3. Find related always answers (W7-14)

| # | Piece |
|---|---|
| I7 | After every click, one result line under the button: ran ("7 suggestions in the Review queue, 2 programs skipped" with an **Open the Review queue** link), no seeds (G11 F2 line), nothing found ("No unplaced programs are linked to <capability> within 3 steps"), or disabled ("Another catalog job is running: <job>"). Never silent |
| I8 | **Why 0 (Gian, 8 Dec work test).** At work the queue showed "Find related for Markdown: 0 suggestions." with "No Unassigned files are waiting". Cause (code, `da_find_related.find_related`): only programs not yet placed in any capability can be suggested, and a program placed elsewhere is a wall. With every program placed, 0 is the designed result, but the line does not say so. Fix: the nothing-found line names why, with counts: "Find related for Markdown: 0 suggestions. 12 programs are linked within 3 steps, but all are already in a capability (Ingestion 7, Shared foundation 5). Only unplaced programs can be suggested." |
| I9 | **Button on the right (Gian, 8 Dec).** The Find related programs button moves out from under the capability title to the right end of that capability's header row, next to its other actions. New label **Find unassigned related programs** (Gian, 8 Dec 11:50: "Find related programs" reads like it lists programs already in the capability). Same rules (disabled while a catalog job runs, with the reason as a hint). Update the G11 constant `FIND_BUTTON`, its tests and any hint or doc text that names the old label |
| I10 | **Go to the results.** When a run makes at least 1 card, the catalog switches to the **Review queue** view at once (same as clicking it, address `?tab=catalog&view=queue`, F5 keeps it), with the result line on top and the new cards shown first. With 0 cards it stays on Capabilities and shows the I8 line under the button |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G14-1 | Given a rule change on Coding standards, when Publish now is pressed with a note, then v<N+1> exists at once, no draft or report, audited with `report_id: none` |
| G14-2 | Given a draft exists, then Publish now is refused with the line |
| G14-3 | Given Build and test, then it saves as today with no impact buttons |
| G14-4 | Given a fake report job with 480 modules, then the panel line counts up during the exact scan and the AI stage shows time left |
| G14-5 | Given a status file unchanged for 5 minutes, then the job shows Failed with the last stage, and Publish asks to publish without a report |
| G14-6 | Given Find related with seeds and results, no seeds, no results, and a running job, then each shows its line; given linked programs that are all placed elsewhere, the line names the counts per capability |
| G14-6b | Given the catalog, then the button reads Find unassigned related programs and sits at the right end of each capability header row |
| G14-6c | Given a run that makes 3 cards, then the Review queue view opens with the 3 cards first; given 0 cards, the view stays on Capabilities with the I8 line |
| G14-7 | Upgrade H H-1 to H-23, G11 Find related tests and G12 V/U tests still pass; AF-2 label scan passes |

## Work test

Change one rule's text only and press Publish now. Change a brand colour and press Check impact: watch
the counter move. Press Find related on a capability with 1 or 2 programs and read the line.
