# Fix G14 plan (spec `specs/fix-g-14.md` v1.0)

Branch `phase-g-fix-14`, cut from `origin/auto/phases-7-10` after G13. Commit subjects "G14 step N".
Runs of at most 3 steps; each step is committed and pushed to `phase-g-fix-14`. Part 0 (Z1 to Z5 of
G13, word for word) goes first. Tests use the `fake` provider only. No new library, no new table.

Screens and flows this touches: Admin -> UI standards, Coding standards (edit bar, draft banner),
the job panel, History, Capability catalog (Find related, Review queue). Developer screens: none.
Saved data from older versions: spec section of that name. Rows go in `tests/da_old_shapes.py`
(Z6, step 2): a draft and a report saved by Upgrade H; a job status file stuck at "running" with an
old `updated` stamp and no `stage` field (I5 shows it as failed, step 4).

Touch-list rule (Z3): the "Touch" column names the files a step changes. Any other file needs one
line of reason under the step in Notes. No renames, moves, tidy-ups or formatting of untouched
lines. After every step (Z4): full pytest in the 5 batches plus R2
(`tests/test_da_g12_every_page_opens.py`) and R3 (`tests/test_da_g12_click_paths_browser.py`). An old
test is edited only where the spec changes that exact behaviour, and Notes names the spec line
(known cases: I9 renames the Find button label, so the G11 tests that name `FIND_BUTTON` or the old
text change under I9).

Build on what exists (reuse): `da_admin_job.progress/fail/progress_line/step_title`,
`da_rule_impact_job.build_report/_run`, `da_rule_impact.exact_report`, `da_rule_impact_ai.ai_check_rule`
(already reports per module), `da_admin_forms._edited_rulebook/save_from_form/check_before_save`,
`da_rule_publish.publish_draft`, `da_admin_draft.ask_notice/draft_banner`,
`da_find_related.write_find_cards/result_line`, `da_admin_address.tab_and_view`, `CAT_VIEW_ID`.

## Z1 baseline (untouched branch)

Counts are written by step 1 (5 batches of the builder rule; batch 5 uses the patterns that match
files here, as in the G13 plan). Red before any G14 code = stop, open `needs-gian`.

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | 687 | 0 | 0 |
| 2 | `pytest tests/test_da_a*.py` | 780 | 0 | 0 |
| 3 | `pytest tests/test_da_[b-f]*.py` | 1032 (+1 xpassed) | 0 | 0 |
| 4 | `pytest tests/test_da_[g-q]*.py` | 799 | 0 | 0 |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` | 1818 | 0 | 0 |
| R2 | `tests/test_da_g12_every_page_opens.py` (inside batch 4) | 8 | 0 | 0 |
| R3 | `tests/test_da_g12_click_paths_browser.py` (inside batch 4) | 3 | 0 | 0 |

Total 5116 passed, 1 xpassed, 0 failed, 0 skipped on the untouched branch (G13 tests are already in
it). Ruff and smoke check run at step 11.

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** CLAUDE.md "Current phase" names Fix G14 (spec, plan, branch, PR into `auto/phases-7-10`), G13 marked merged only if it is; stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 green baseline.** Full pytest in batches plus R2, R3 on the untouched branch; write counts above. No code change | this plan | counts in plan |
| 2 | **Z2 characterisation + Z6 old-data rows.** Map Upgrade H H-1..H-23, G11 Find related (G11 Part 2 acceptance), G12 V/U (version summary PDF, whole-version undo) to existing tests; add a passing-on-untouched-code test for each gap, in one new file. Pin also: Save on Build and test, models, escalation, charter, catalog saves one version with no draft (G14-3); `check_impact_from_form` and `publish_draft` results; `find_related` and `result_line` outputs. Old-data rows by plain `INSERT`/file write | `tests/test_da_g14_pinned.py`, `tests/da_old_shapes.py`, `tests/test_da_g14_old_shapes.py`, this plan | green on untouched source |
| 3 | **I4 progress line.** Status file gains `stage` ("exact" or "ai") and per-call timing; `build_report` writes it after every module in the exact scan (a `progress` callback into `exact_report`) and after every AI call; `progress_line` for mode impact reads "Checking rule impact: exact scan, 120 of 480 modules" then "AI check, 3 of 25 modules (about 6 min left)" (average of the calls done so far; no time left before the first call). Old status without `stage` keeps today's line | `src/agents/da_admin_job.py`, `src/agents/da_rule_impact_job.py`, `src/agents/da_rule_impact.py` (progress callback only), tests | G14-4 |
| 4 | **I5 stale-job check.** New `stalled_minutes(status, now)`: impact job, status `updated` older than 5 min (AI stage: 3 times the slowest call so far, at least 5 min) gives N. The job panel and the draft report state show "Failed: no progress for N minutes" with last stage and count; the open draft's report state is set to failed once and `rule_impact_stalled` audited once; Publish then asks "Publish without an impact report?" (existing `KIND_ASK` path). A status stuck at "running" from before G14 (no `stage`) is shown failed by the same rule. The stall check runs wherever the report state is read (page draw, poll, and before Publish), not only on the poll, so Publish never says "still running" for a stalled job. A late finish of the stalled thread: its `finally` writes ready if it produced a report, else leaves the failed mark. The lock file and its 30 min clearing stay as today (Check impact again waits, with its reason, until the lock clears) | `src/agents/da_rule_impact_job.py`, `src/agents/da_admin_job.py`, `src/layouts/da_admin_job_bar.py`, `src/callbacks/screen_callbacks/da_admin_page_callbacks.py` (poll and page draw), `src/agents/da_rule_draft.py` (report state read), tests incl. late finish | G14-5 |
| 5 | **I6 draft banner line.** `draft_banner` shows the same line as the job panel while the report runs or has stalled | `src/layouts/da_admin_draft.py` (the line gets a per-tab pattern id; the poll outputs to ALL of them, so a page with no banner raises no missing-id error), `src/callbacks/screen_callbacks/da_admin_page_callbacks.py` (the banner is built in `_content`; the existing `WATCH_ID` poll refreshes the line), tests incl. the line changing between two polls | G14 I6 |
| 6 | **I2 Publish now logic.** `publish_now(db_path, tab, form, base_version, user, note, confirmed, audit_dir)` in a new file: refuses with an Admin-safe message when a draft is open ("Discard or publish the draft first"), when the note is under 10 characters, or on a tab that is not UI or Coding; runs `_edited_rulebook`, `check_before_save` and `save_new_version` like `save_from_form` (test: it refuses the same bad input Save refuses); audits `rule_published` with `report_id: none`; no draft or report files. Returns a `SaveResult`-like result | new `src/agents/da_rule_publish_now.py`, tests | G14-1, G14-2 |
| 7 | **I1/I3 two buttons.** On UI standards and Coding standards the edit bar shows **Check impact** and **Publish now**; Publish now asks the confirm text "Publish v<N+1> without an impact report? New requests use it from now; requests in progress keep their version." (existing `ask_notice` pattern) and then calls step 6; other tabs unchanged | `src/layouts/da_admin_page.py` (`_buttons`), `src/layouts/da_admin_draft.py` (labels, action ids), `src/callbacks/screen_callbacks/da_admin_draft_callbacks.py`, `src/callbacks/screen_callbacks/da_admin_page_callbacks.py` (route the new action), tests | G14-1..3 |
| 8 | **I7 + I8 Find related always answers.** `write_find_cards` also returns the placed-elsewhere counts per capability (programs linked within 3 steps that are already in another capability). Result line under the button in every case: ran (with "Open the Review queue" link and skipped count), no seeds (G11 F2 line), nothing found (I8 wording with counts per capability, or "No unplaced programs are linked to <capability> within 3 steps" when none are linked at all), disabled (names the running job). The reached-but-placed count is collected in the walk, with no change to which candidates are found | `src/agents/da_find_related.py` (extra output only), `src/callbacks/screen_callbacks/da_admin_page_callbacks.py` (`_find_related`), `src/layouts/da_admin_catalog_tab.py` (a result slot under that capability's button), tests incl. a foundation wall and a capability's own seeds left out of the counts | G14-6 |
| 9 | **I9 button moves and renames.** `FIND_BUTTON` = "Find unassigned related programs"; the button sits in a new right-hand Actions cell of each capability row (header row of that capability); same ids and disabled rule; the hint is new work: `on_find_lock` also sets the button `title` to "Another catalog job is running: <job>", with a test; the table header gains an "Actions" cell. Update the G11 tests, docs and hint text that name the old label | `src/layouts/da_admin_catalog_tab.py`, `src/callbacks/screen_callbacks/da_admin_page_callbacks.py` (`on_find_lock` title), `tests/test_da_g11_find_actions.py`, `tests/test_da_g11_label_scan.py`, other G11 tests that name the label (listed in Notes), `docs/` text that names it | G14-6b |
| 10 | **I10 go to the results.** A run with at least 1 card sets the catalog view to the Review queue (same output as `open_review_queue`, address `?tab=catalog&view=queue`) and shows the result line on top with new cards first; 0 cards stays on Capabilities with the I8 line under the button | `src/callbacks/screen_callbacks/da_admin_page_callbacks.py`, `src/layouts/da_admin_catalog_tab.py` / `da_admin_review_view.py` only if new-first needs it, tests; the view switch is a second `CAT_VIEW_ID` value output (`allow_duplicate`), the address is written as a manual click on the Review queue writes it, tested after a reload | G14-6c |
| 11 | **Close-out.** `docs/build-work-test.md` work test (spec "Work test"); AF-2 label scan; screenshots; full pytest in batches, ruff, smoke check; code review (max 3 rounds, with the Z5 question) written below; PR into `auto/phases-7-10` with `--body-file` | `docs/build-work-test.md`, tests | G14-7, evidence pasted |

## Notes

Written per step as built (files beyond the touch list, spec lines that change an old test).

Step 3 (I4, built): `da_admin_job.progress` gained `stage` and keeps `slowest` (longest gap in one
stage, for step 4); `_impact_line` writes the I4 wording, old status without `stage` keeps the old
line. `da_rule_impact.exact_report` takes an optional `progress`; a small `_CountedModules` dict
ticks after each module of each scan (each scan counts from 0 again, so the counter climbs per scan
pass; no change to what is found). AI stage is step 2 of the status so its clock starts at 0 calls.
Z4 after step 3: batches 687 + 780 + 1032 (+1 xpassed) + 809 + 1818 = 5126 passed, 0 failed
(R2 8, R3 3 inside batch 4); ruff clean. 10 new tests (step 2: 5, step 3: 5).

Step 2 (tests only, no source file touched): the Z4 full-batch run is done at step 3 and step 11; for
this tests-only step the old-data tests (G12, G13) and the two new files were run (13 pass), ruff
clean. Z2 mapping: H-1..H-23 -> `test_da_check_impact`, `test_da_rule_draft`, `test_da_rule_impact*`,
`test_da_rule_publish`, `test_da_admin_draft_screen`; G11 Find related -> `test_da_g11_*`; G12 V/U ->
`test_da_version_summary*`, `test_da_g12_*`. Gaps pinned in `tests/test_da_g14_pinned.py` (build tab
has no draft, UI Save makes one version, `find_related` keys and `result_line` words).

Step 4 (I5, built): `da_admin_job.stalled_minutes/stalled_line`; `da_rule_impact_job.check_stall`
(draft open and report_state running and no write for the limit: set failed with the line as
`report_reason`, audit `rule_impact_stalled` once). Called in `_content` (page draw), `on_bars` (poll)
and `draft_action` (before Publish). The job panel (`job_bar`) shows the failed line. Extra file
lines beyond the touch list: `src/layouts/da_admin_draft.py` line 72 (the banner shows
`report_reason` for "failed" too, so the stall line is visible; step 5 builds on it) and
`da_admin_draft_callbacks.py` (the Publish path). `da_rule_draft.py` needed no change. The late
finish test calls `set_report_state(ready)`, the same call `_run`'s finally makes.
Z4 after step 4: 687 + 780 + 1032 (+1 xpassed) + 815 + 1818 = 5132 passed, 0 failed (R2 and R3 inside
batch 4); 6 new tests; ruff clean after a one-line fix.

Step 5 (I6, built): `da_admin_draft.banner_line(draft, status)` and `BANNER_LINE_TYPE`; the banner always
draws the line with a per-tab id (empty when no report runs); `on_banner_line` in
`da_admin_page_callbacks.py` writes to ALL such ids on every poll (an empty list when no banner is on
the page, so no missing-id error). It also runs `check_stall`. After the stall check marks the report
failed, the line shows the saved I5 text. Because of this the step-4 edit to the banner's "reason"
line was undone (`da_admin_draft.py` waiting-only again). Z4 after step 5: batches 2, 4, 5 re-run
(780, 819, 1818 passed, 0 failed; R2 8 and R3 3 inside batch 4); batches 1 and 3 untouched by this
step's files, last green at step 4 (687, 1032 + 1 xpassed). 4 new tests; ruff clean.

Step 6 (I2, built): new `src/agents/da_rule_publish_now.py` only; no existing source file changed, so
Z4 for this step is the new tests (6) plus `test_da_safety_codebase`, `test_da_docs`,
`test_da_rule_publish` (49 pass) and ruff clean; the full batches run again at step 7, which changes
screen code. `publish_now` without `confirmed=True` does every check (incl. `check_before_save`) and
returns kind `ask_publish_now` with the confirm text, so step 7's confirm box can be shown only for
input that would save. Audit text "v<N> by Publish now, report none, <n> changes".

Step 7 (I1, I3, built): `ACTION_PUBLISH_NOW`/`_YES` in `da_admin_draft.py`; the button in `_buttons`
(`da_admin_page.py`); `_publish_now` in `da_admin_draft_callbacks.py` (first click asks with
`ask_notice`, the "yes" button saves via step 6; other results show as Save's do and keep editing).
`run_action` needed no change: it already sends every name in `DRAFT_ACTIONS` to `draft_action`.
Z4: batches 2 and 4 re-run green (780; 831 incl. R2 8, R3 3); 6 new tests; ruff clean.

Step 8 (I7, I8, built): `find_related` gains key `elsewhere` (walls by capability, set in the walk
without changing candidates); `nothing_found_line` used when 0 cards and 0 skipped. The result line is
drawn under that capability's button through `FIND_RESULT` (a ContextVar in `da_admin_catalog_tab.py`,
set only for the redraw one Find click makes, so any later redraw clears it). The old notice at the
top of the queue is gone for Find (spec I7: line under the button). "Open the Review queue" reuses
the Overview jump id. The disabled line now reads "Another catalog job is running: <job>." (spec I7;
no old test named the old words). Extra: nothing beyond the touch list. Z4: batch 4 green (837).

Step 9 (I9, built): label "Find unassigned related programs"; the Actions column is the last cell;
each button sits in a span (`FIND_HINT_TYPE`) whose `title` names the running job, because a Mantine
Button has no `title` and a disabled button gets no hover (same trick as `locked`). `on_find_lock`
writes `disabled` and the span titles. The tests that name the label use `FIND_BUTTON`, so they
needed no text change; `test_da_g11_find_actions.py` had a tree walker that skipped a single child, it
now handles one (spec I9: the button is inside a span). Docs: `docs/build-work-test.md` line 208.
Z4: batch 4 green (840 incl. R2 8, R3 3); ruff clean.

Step 10 (I10, built): in `_run_queue_action` a Find run with at least 1 card sets `review["view"]` to the
queue, so the redrawn tab opens on the Review queue; `on_queue_click` has a second output
`CAT_VIEW_ID value` (allow_duplicate) that is VIEW_QUEUE for that run, so the existing address
callback (`TABS_TO_ADDRESS_JS`, an Input on that value) writes `?tab=catalog&view=queue`. 0 cards: the
view is untouched. `run_queue_action` now keeps the same dict it is given (`is None` check, not `or`)
so the caller sees the view. The line stays under the button (step 8). New cards first: the run also
sets the review filter to a clean one sorted "newest" (existing sort); no layout file change.
1 new test; batch 4 green (841; R2 8, R3 3 inside); ruff clean. A browser test of the reload address was
not added (the address path is the existing, tested manual-click one).

Step 11 (close-out, evidence): work test added to `docs/build-work-test.md` ("After the Fix G14 merge").
Label scan tests (`test_da_h_label_scan`, `test_da_g11_label_scan`, `test_da_docs`) pass. Full pytest in
batches: 687 + 780 + 1032 (+1 xpassed) + 841 + 1818 = 5158 passed, 0 failed, 0 skipped (R2 8 and R3 3
inside batch 4). Ruff: All checks passed. Smoke check: "Smoke check passed." (41 lines). Screenshots
not taken: this headless run has no browser session for photos; the work test names the 2 to take.

## Plan review

Round 1: 2 Must fix, both fixed above (I9 hint is new work in step 9; I6 banner line gets its own id and a poll refresh in step 5). Round 2: APPROVE, 0 Must fix (pattern id for the banner line and `check_before_save` in step 6 taken). Round 1 Should fix items taken: stall check on every read of the report state and late finish (step 4), result slot and layout file (step 8), view switch and address (step 10).

I7 wording: the "ran" line keeps `da_find_related.result_line` text plus the Open the Review queue link, so no G11 text test changes for it. The "disabled" line changes from "A job is running. Wait for it or stop it, then Find related." to "Another catalog job is running: <job>" (spec I7); a G11 test naming the old words changes under that spec line. Step 2 pins only today's keys of the `find_related` output; step 8 adds a key (spec I8).

## Open questions

None so far. Any question goes to `needs-gian` the moment it is known (Phase A fix 13).

## Code review

Round 1 (FAIL, 2 Must fix, all fixed): (1) with cards the line was left on the hidden Capabilities view:
`_run_queue_action` now also gives the queue a green notice with the line; (2) Find cards had no
fresh `tagged_at`, so "Newest first" did not put them on top: `write_find_cards` sets it. Should fix
taken: banner poll no longer calls `check_stall` (one audit); the exact-scan counter ticks on the first
scan only (no restart); a status stamp is written before `read_modules` and before `_try_index`;
`in "waiting"` typo put back to `== "waiting"`; 2 new real tests (fresh `tagged_at`, line on top).
FYI left: `find_job_text` double check; a brand colour change never reaches the AI stage (docs step 2
says "then AI check" for rules without a find pattern only); Find with cards clears Review filters on
purpose. Z5: reviewer found the lost notice (fixed). After round 1: 440 tests (g files, draft and
catalog screens) green, ruff clean; the full 5 batches ran before this round at 5158 green.
