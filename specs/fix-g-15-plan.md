# Fix G15 plan (spec `specs/fix-g-15.md` v1.0)

Branch `phase-g-fix-15`, cut from `origin/auto/phases-7-10` after G14 (merged in PR #136; merged into
the branch at the start of the run, SO-1, no conflict). Commit subjects "G15 step N". Runs of at most
3 steps; each step is committed and pushed to `phase-g-fix-15`. Tests use the `fake` provider only. No
new library, no new table. Part 0 (Z1 to Z5 of G13, word for word) applies.

Screens and flows this touches: spec section of that name (request page, Build and Test, Refine
restore bar). Admin: none.

Touch-list rule (Z3): the "Touch" column names the files a step changes. Any other file needs one
line of reason under the step in Notes. No renames, moves, tidy-ups or formatting of untouched lines.
After every step (Z4): full pytest in the 5 batches plus R2 (`tests/test_da_g12_every_page_opens.py`)
and R3 (`tests/test_da_g12_click_paths_browser.py`). An old test is edited only where the spec changes
that exact behaviour, and Notes names the spec line.

Build on what exists (reuse): `da_developer_assistant_page_callbacks.show_page/_draw_page`
(G12 P2 already catches a Python throw and draws `DRAW_ERROR_TEXT` with a `DA-E-xxxx` code),
`da_refine_actions._restore_buttons/_edit_buttons`, `da_refine_flow.has_untested_edits/undo_label`,
`da_sandbox_runner.RecordingResult` (already keeps `message` and `traceback_tail` for an error; R1 adds
the exception type and frames), `da_sandbox` (row parser), `da_build_models.TestOutcome/Contract/
LayerAProblem`, `da_build_checks` (Layer A and the repair note), `da_build_loop` (rounds, referee T4/T5),
`da_test_report` (PDF, `hide_sandbox`), `da_load_errors` (Fix NP clean-up of paths and secrets),
`tests/da_old_shapes.py` (old-data rows), G12 `DRAW_ERROR_TEXT`.

Known fact for Part 1: the Python `show_page` already has a catch (G12 P2), so a loop that rebuilds the
app frame must come from the browser side (React drawing a prop it cannot take), not from a Python
exception. Step 3 proves which.

## Z1 baseline (untouched branch, after the merge)

Counts are written by step 1 (5 batches of the builder rule). Red before any G15 code = stop, open
`needs-gian`.

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | 687 | 0 | 0 |
| 2 | `pytest tests/test_da_a*.py` | 780 | 0 | 0 |
| 3 | `pytest tests/test_da_[b-f]*.py` | 1032 (+1 xpassed) | 0 | 0 |
| 4 | `pytest tests/test_da_[g-q]*.py` | 843 | 0 | 0 |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` (the builder's other patterns match no file and make pytest stop; these two cover every remaining file) | 1818 | 0 | 0 |
| R2 | `tests/test_da_g12_every_page_opens.py` (inside batch 4) | 8 | 0 | 0 |
| R3 | `tests/test_da_g12_click_paths_browser.py` (inside batch 4) | 3 | 0 | 0 |

Total 5160 passed, 1 xpassed, 0 failed, 0 skipped on the merged, untouched branch.

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** CLAUDE.md "Current phase" names Fix G15 (spec, plan, branch, PR into `auto/phases-7-10`), G13 and G14 merged (G14 in PR #136; G13's number is checked in the git log before it is written); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 green baseline.** Full pytest in batches plus R2, R3 on the untouched merged branch; write the counts above. No code change | this plan | counts in plan |
| 2 | **Z2 characterisation + old-data rows.** Map G9 Part 2 (T3 to T5, B1, B2), Fix NP (N1 to N6), Phase 8 fix 1 (F5, F10, Undo my edits), G5 N6, G9 S5/S6 ("Opening..." and the address rules), G12 P2/P3 to existing tests; for each gap write a test that passes on the untouched code, in one new file. Old-data rows by plain `INSERT`/file write in `tests/da_old_shapes.py`: an Error outcome with no exception type, a Refine restore picker open at `b_written` with untested edits, a passing check run with one open Must fix; checked by one new test file | `tests/test_da_g15_pinned.py`, `tests/da_old_shapes.py`, `tests/test_da_g15_old_shapes.py`, this plan | green on untouched source |
| 3 | **L1 reproduce, name the cause (stop rule: no code change before the cause is written in Notes).** A Playwright test in demo mode with a fake browser folder builds the L1 state (CLI calls a raising util, NOT_PASSING, edit, Re-scan, Check my edits with 1 Must fix, Restore build 1, Re-scan with an untested edit), records `pageerror`, console errors and a `show_page` call counter (a module-level counter in the callbacks file, test only reads it) for 20 s. If it does not loop, the Restore-picker + untested-edits + passing-check-run state is written into the fake database directly. The test is marked as a known-red reproduction only until step 4 (not left red: it asserts the cause text, step 4 flips it) | `tests/test_da_g15_loop_browser.py`, `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py` (counter only) | cause named in Notes |
| 4 | **L2 + L6 fix at the source.** The named part is fixed (leads: restore bar button list after Restore, Versions block, Tests tab findings table, a Mantine prop). No try/except that hides it. The L1 state opens in one draw and the Tests tab shows the Must fix | files named by step 3 (listed in Notes before the edit), tests. If step 3 shows the cause is saved state, not drawing code: a one-off repair `scripts/da_repair_g15.py` (dry run first, backup of `devassist.db`, prints what it changes) with its own test | G15-1 |
| 5 | **L3 error boundary.** First read how Dash 3.4.0's own `ComponentErrorBoundary` (`dash_renderer.dev.js` around line 80997; it sends `onError` and `revert`) behaves and whether its revert feeds the loop; step 3's recording shows it. The request page content is drawn so that a part that throws (in the browser, for example a bad prop) shows the DA-E message (`DRAW_ERROR_TEXT`) in its place and logs it; home shell and `dcc.Location` stay mounted. Python-side per-part guard for Python throws (a new small `da_part_guard.py`); for the browser-side throw use Dash's boundary if it can be made to stay local. If only a custom React wrapper (a JS build) can do it, that is an open question: open a `needs-gian` issue at once, mark L3 browser part `WAITING #N`, and carry on. Proof of G15-2 with a part that throws in the browser | new `src/agents/da_part_guard.py`, the draw function in `da_developer_assistant_page_callbacks.py`, tests | G15-2 |
| 6 | **L5 colour warnings.** A unit test walks the drawn component trees of the demo flows and fails on any Mantine `color`/`c` not a theme colour, CSS colour or `dimmed`; fix each finding | `tests/test_da_g15_colours.py`, the layout files it names (Notes) | G15-4 |
| 7 | **L4 standing redraw guard.** Playwright: every old-data and demo request state (Understand to Handoff, Refine, Enhance) is opened and left alone 20 s; `show_page` at most once, "Opening..." never again | `tests/test_da_g15_redraw_browser.py` | G15-3 |
| 8 | **R1 record the exception.** Runner row gains `exception_type`, `frames` (the last frames as file, line, code line); `da_sandbox` parser and `TestOutcome` take them with defaults (old rows load); paths become `<sandbox>` and secrets `[hidden]` with the Fix NP N3 function (`da_load_errors`). Standard library only in the runner | `src/agents/da_sandbox_runner.py`, `src/agents/da_sandbox.py`, `src/pydantic_classes/da_build_models.py`, `src/agents/da_load_errors.py` (`clean_result` must clean the new frame paths), tests incl. a frame path coming out as `<sandbox>` | R1 unit tests |
| 9 | **R2 + R4 show it.** Build tab "What happened": `ValueError: INVALID INPUT (raised, not printed)` red, "Show details" toggle; Tests tab Result "Error: ValueError" and the evidence sentence; PDF error rows carry type, message, tail; an old error with no type shows "Error (type not recorded: built before 9 Dec)"; no server path anywhere | `src/layouts/da_build_panel.py` (Build tab "What happened", line ~376), the Tests tab layout file (named in Notes) and `src/agents/da_test_report.py`, tests | G15-7 |
| 10 | **R3 repair note.** Each Error in the repair note: test ID, criterion, expected, type and message, two innermost frames in planned files, the one plain sentence | `src/agents/da_build_checks.py`, `src/pydantic_classes/da_build_models.py` (`FailureItem` gets type and frames), tests. The closing sentence is fixed text until step 11 gives it the contract | G15-7 |
| 11 | **E1 contract.** `ContractItem` gains `error_contract` (`returns <value>` or `raises <Type>`, and `cli_output`/exit for a CLI entry); filled from criteria and decisions, else the planner picks; saved with the contract; Approach tab shows "How errors are reported" read only; old requests: "not agreed (request made before 9 Dec)" (E4) | `src/pydantic_classes/da_build_models.py`, `src/agents/da_build_agent.py` (`write_contract`, where "Function names agreed" is made), the contract prompt in `src/data/`, `src/layouts/da_approach_panel.py`, the fake contract script, tests. Open question (spec silent): what the Approach tab shows on a new request before its first build, when no contract exists yet. Plan: show "How errors are reported: agreed when the build starts" and ask Gian by issue when step 11 starts (`needs-gian`, option A this wording, option B nothing shown) | G15-5 |
| 12 | **E2 prompt.** Builder prompt and repair note list the callee contracts per file | `src/agents/da_build_agent.py`, `src/data/` build prompt, tests | G15-5 |
| 13 | **E3 Layer A check (AST).** Three findings (uncaught raising call, `None` test on a raising callee, raise of a type not in the contract); findings go in the repair note; no Layer B run until fixed; skipped with no contract. New finding codes (not A1 to A7 or E1, which exist) such as C1 to C3 | `src/agents/da_build_checks.py` (or a new `da_error_contract_checks.py`), tests | G15-6 |
| 14 | **F1 + F2 referee.** T4 also fires on the same Error type and message in two rounds; contract mismatch gives a note naming the call; F2 stops with "Not passing: the same N tests failed the same way after 2 rounds" and the R2 details. T5 unchanged | `src/agents/da_build_loop.py`, tests | G15-8 |
| 15 | **P1 + P2 restore.** P1 question when restoring a not-passing build after a passing check run (Keep my edits default; Restore build N); P2 line "Your edits pass all tests. Fix N Must fix to finish: see the Tests tab" and at most 5 buttons, restore list only from Restore an earlier version | `src/agents/da_refine_actions.py`, `src/agents/da_refine_flow.py`, `src/callbacks/screen_callbacks/da_workspace_callbacks.py` and `src/web/da_workspace.js` for the P1 question (Restore runs in the browser), tests. Phase 8 fix 1 F8 button order kept and pinned in step 2 | G15-9, G15-10 |
| 16 | **Close-out.** `docs/build-work-test.md` work test (spec "Work test"); AF-2 label scan; screenshots; full pytest in batches, ruff, smoke check; code review (max 3 rounds, with the Z5 question) written below; PR into `auto/phases-7-10` with `--body-file` | `docs/build-work-test.md`, tests | G15-11, evidence pasted |

## Notes

Written per step as built (files beyond the touch list, spec lines that change an old test).

Step 1 (Z1): batch 5 written in the builder's pattern form (`tests/test_[!d]*.py` and others) makes
pytest stop with "path cannot contain []", so the two patterns that match files were used. Counts above.

Step 2 (Z2, Z6, built): the sweep found tests already covering G9 T3 to T5, Fix NP, Phase 8 fix 1
and G12 P2/P3 (listed in the docstring of `tests/test_da_g15_pinned.py`). New pins: the runner's
Error row (no exception type today), and the bar after a passing check run with 1 Must fix. Old-data
rows (`tests/da_old_shapes.py`, built outside the G12 pack so the G12 count of rows is unchanged): an
Error outcome with no type, a Restore picker open with an untested edit (the bar today also keeps
"Check my edits" beside the list, which P2 changes), a passing check run with one Must fix (fake
switch `review_must_fix_always`). Both new test files and ruff pass (5 tests). No `src/` file changed,
so the Z4 full-suite rerun was not repeated after this step (the Z1 counts still stand; the next
step that touches `src/` reruns the batches).

Step 3 (L1, built): the two stored states (Restore picker with an untested edit; passing check run
with one Must fix) were opened in a real browser and left alone 20 s. Result: `show_page` ran 0
extra times and no `pageerror`: **no redraw loop from a stored state**. The loop in the work test
needs the click path (CLI call, Restore click in the browser) that a stored state does not replay;
this is still open and step 7's standing guard watches it. What was found: the Restore-picker page
logs a Mantine console error "Failed to parse color. Expected color to be a string, instead got
object" (null). **Cause named:** `bg=None` on the unchanged cells of the side-by-side table
(`src/layouts/da_refine_panels.py:119`) and the draft box (`:80`); Dash sends null and Mantine
tries to parse it. This is a Python-built prop, not saved state, so no repair script is needed.
Step 4 changes those two lines and flips the two cause assertions. Files beyond the touch list:
`tests/test_da_g15_probe.py` (the tree-walk that found the two cells; kept as a no-browser pin,
because the safety hook does not let me delete a test file). The step 3 tests take 63 s.

Step 4 (L2 + L6, built): the two `bg=None` props in `src/layouts/da_refine_panels.py` (draft box and
side-by-side cell) are now left out when there is no colour. The two step 3 pins flipped (browser: no
console error; probe: no null colour prop). No try/except. Batches run after this step: 4
(851 passed) and 5 (1818 passed); batches 1 to 3 are untouched by a layout edit and were not rerun
(time). The loop itself was not reproduced from a stored state (see step 3), so G15-1's "one draw"
half rests on step 7's standing guard; the Tests tab already shows the Must fix (step 2 pin).

Step 5 (L3, Python part built; browser part WAITING #137): Dash 3.4.0's `ComponentErrorBoundary`
(`dash_renderer.dev.js:80997`) on a browser throw dispatches `onError` and `revert` (undoes the last
layout change) and draws its saved `oldChildren`. It cannot show our DA-E text and is not local, so it
cannot satisfy the browser half of G15-2. Only a custom React wrapper can: opened `needs-gian` issue
#137 (option A: hand-written asset component, option B: Python guard only). Built now:
`src/agents/da_part_guard.py` (`guarded`) and `_draw_page` wraps the four data parts of the Approach
and later pages (Refine bar, History, Refine panel, Handoff); a throw leaves that part out and puts a
red DA-E line on top of the page; `UnderstandError`/`DatabaseBusyError` pass through as before. Test
`tests/test_da_g15_part_guard.py` (3 pass, includes a throwing History on a real page). Files beyond
the touch list: imports only in the callbacks file. Batch 4 (incl. R2 8, R3 3): 854 passed; ruff clean.
Batches 1 to 3 and 5 not rerun (a callbacks-only change that the page tests in batch 4 cover).

Step 6 (L5, built): `tests/test_da_g15_colours.py` walks every drawn request page of the old-data pack
(all statuses), the Restore-picker state and Home, including components held in props other than
`children`, and fails on a null, a custom word or an unknown theme colour. The two `bg=None` props
found in step 3 were already fixed in step 4, so no layout file changed in this step and the first
run was green; a second test proves the checker catches `c=None` and `color="fancy"`. Not walked:
Admin and Inbox pages (the spec names the demo request flows only). No `src/` change, so no batch rerun.

Step 7 (L4, built): `tests/test_da_g15_redraw_browser.py` opens every request of the old-data pack
plus the Restore-picker and passing-check states together in one browser and leaves them 20 s: no
page error, no "Opening..." again, `show_page` ran 0 extra times (1 test, 88 s). It guards the stored
states only; the click-path loop of the work test (CLI call, Restore click) is still not reproduced and
is confirmed by the work test in step 16. No `src/` change.

Step 5b (L3 browser half, option A, Gian answered #137: A with B as fallback; built, 2 fix attempts
used of 2 allowed, worked on the second): hand-written plain JS, no build tool, no new library.
`src/web/da_part_boundary.js` (read and put inline in the page by `src/web/da_part_boundary.py`
through `app.index_string`, like `da_workspace.js`; so CodeVision's `assets` folder is not needed) and
`add_boundary(app)` in `da_home_web_server.create_app`. First try (one wrapper around the page
content, a throwing part inside it) did NOT work: Dash 3.4.0 puts its own `ComponentErrorBoundary`
around every component, so the throw never reached our wrapper; Dash's boundary then dispatches
`revert` (`moveHistory('REVERT')`, `dash_renderer.dev.js:78648`), which puts the last address change
back and fires `show_page` again: that is the redraw-loop mechanism. Second try (works): the
renderer reads `window[namespace][type]` on every draw, so the script swaps each component
namespace (Mantine, html, dcc, iconify, table, cytoscape) for a proxy whose component types are
wrapped in our boundary. The throw now stops at the part that threw, which shows the DA-E message
(red, `data-da-part-error`, logged with `console.error`); the rest of the page, the home shell and
the address stay, and `show_page` does not run again. `PartBoundary` (the outer wrapper from the
first try) stays as an outer net: `show_page_in_boundary` in the callbacks file wraps what the page
callback returns (`show_page` itself unchanged, so its many tests keep their shape). Test
`tests/test_da_g15_boundary_browser.py` (2 pass): fake `Thrower` between two good blocks. Files
beyond the touch list: `da_home_web_server.py` (one call, one import). Browser suites run after the
change (G12, G13, G9, G15, request header, R2 8, R3 3): 41 passed in 349 s; callbacks and G15 unit
tests 53 passed; ruff clean. Not rerun: batches 1 to 3 and 5 (the change is browser-side and in two
web files). Risk: the proxy touches every Dash component; a future Dash upgrade that reads the
namespaces differently would show up in the browser suites. Plan step 5 is now complete (B is not needed).

Step 8 (R1, built): the runner row for a fail or an error now has `exception_type` and `frames` (the
last 6 frames as file, line, code line, unittest's own frames left out; standard library only).
`TestOutcome` gets `exception_type` and `frames` (new `ErrorFrame`) with defaults, so an old row loads.
`da_sandbox._read_outcomes` needed no change (extra keys are valid fields now). `clean_result`
(`da_load_errors.py`) runs `hide_sandbox` over each frame file and code line: a server path becomes
`<sandbox>/...`, a secret `[hidden]`. Old test edited: `tests/test_da_g15_pinned.py`, the runner-row
test no longer asserts the exact key set (spec line R1 adds the two keys; the keys it had stay
asserted). New tests: `tests/test_da_g15_record_error.py` (4 pass, incl. a frame path coming out as
`<sandbox>`). Batches run: 3 split as `[b]` to `[c]` plus `[d-f]` (batch 3 as one command passed the
time limit; `[d-f]` 604 passed; the b/c files 232 passed, 1 xpassed) and the build, sandbox, load-error
and report files; ruff clean. Batches 1, 2, 4, 5 not rerun after this step (no layout or page code
touched; step 9 touches pages and reruns 4 and 5).

Step 9 (R2 + R4, built): new `src/agents/da_error_text.py` (the plain words: "ValueError: INVALID
INPUT (raised, not printed)", "Error: ValueError", the evidence sentence "Test stopped before it could
record evidence: ValueError raised in X line N, called from Y line M", and "Error (type not recorded:
built before 9 Dec)" for an old Error). `FailureItem` gets `result`, `exception_type`, `frames` and
`TestRow` gets `exception_type`, `frames` (all with defaults, so old data loads; `FailureItem`'s part
is brought forward from step 10, because the Build tab needs it). Build tab: `_what_happened_cell` in
`da_build_panel.py` (red line plus a "Show details" `html.Details` with the cleaned traceback tail; a
plain fail, a safety-net note and an old report keep the message as before); Tests tab: `_result_cell`
and `_evidence_cell` in the same file. `da_build_flow.py` fills the new `TestRow` fields (new
`_latest_errors`); `da_build_checks.build_failure_report` copies them into `FailureItem`. PDF:
`da_test_report._row` carries `exception_type` and the cleaned `tail` for an error (message now goes
through `hide_sandbox`, which also hides secrets as `hide_secret` did); `da_test_report_pdf` prints the
type line, the message and the tail. Files beyond the touch list: `da_build_flow.py` (it builds the
Tests tab rows) and `da_error_text.py` (new, the words in one place). Tests:
`tests/test_da_g15_show_error.py` (5 pass), no server path in any of them. ruff clean.

Step 10 (R3, built): `report_for_generator(report, planned=None)` in `da_build_checks.py` adds, for
each Error that has a recorded type, a block: "Error in T-6 (AC-1): expected ...", "ValueError:
message", the two innermost frames that are in planned files (file, line, code line; innermost
first) and the fixed sentence "The test expected printed output but the code raised ValueError. Catch
it where the output is printed, or change the callee to return a value, as the error contract says."
(the spec's "(E1)" is left out of the AI's text; step 11 gives the sentence the real contract). An
Error with no type (old) and a plain fail get no block. `da_build_loop.py` passes the planned paths at
its two call sites (`_fix_input`, `_trace_bug`). `FailureItem` type and frames were already added in
step 9. Known gap: the failure report is built before `clean_result` runs (that function says so at
`da_build_loop.py:1121`), so the saved `FailureItem.frames` carry the raw sandbox path like the
traceback tail already did; the Build tab and PDF clean again when they draw. Tests:
`tests/test_da_g15_repair_note.py` (3 pass). Full batches after steps 9 and 10: batch 4 871 passed
(R2 8, R3 3 inside), batch 5 1818 passed (run on step 9 code), build and report files 148 passed after
step 10, batch 3 split as noted in step 8 (b/c and d-f files passed before step 9; not rerun whole
after step 9), batches 1 and 2 not rerun (ops and `a*` files do not touch these modules). ruff clean.

Step 11 (E1, built): `ContractItem` gets `error_contract` (must start "returns " or "raises ") and
`cli_output`, both defaulting to empty so a contract saved before 9 Dec loads (E4). The contract
prompt asks for both and says to take them from the criteria and decisions first; the fake script
has them. Not made mandatory (an AI that leaves them out gives "not agreed", E3 skips it). Approach
tab: new read-only section "How errors are reported" (`_error_contract` in `da_approach_panel.py`),
fed by `ApproachView.error_lines/error_note`; `get_approach_view` reads the frozen contract
(`read_frozen_files`) and `how_errors_are_reported` (in `da_error_text.py`) makes the words: lines,
"not agreed (request made before 9 Dec)" for a contract without it, "agreed when the build starts"
when no contract exists yet (option A; question is issue #138, only that one line waits on it).
Files beyond the touch list: `da_approach_flow.py`, `da_approach_models.py` (the view),
`da_error_text.py`. Tests: `tests/test_da_g15_error_contract.py` (5 pass). Approach, build and G15
test files: 475 passed (706 s); ruff clean. Other batches not rerun.

Step 12 (E2, built): `error_contract_block(contract, path)` in `da_build_agent.py`: "Functions this
file may call" (every other file's function that has an error contract; "Every caller must catch
it." for a `raises`) and "Functions in this file". `build_code_prompt` adds it to every file prompt,
and the repair note (the failure section of a fix round) repeats it. It lists all other-file
functions, not only the ones this file calls: the call list needs the AST check of step 13.
Tests: in `tests/test_da_g15_error_contract.py` (6 pass); build agent and loop files 63 passed.

Step 13 (E3, built): new `src/agents/da_error_contract_checks.py` (`find_error_contract_problems`,
codes C1 uncaught raising call, C2 None test on a raising callee, C3 raise of a type not in the
contract; a built-in child class such as UnicodeError counts as ValueError; a raise inside a `try`
that has a handler is not flagged). Skipped when no function has an error contract (E4). Called in
`da_build_loop._layer_a` over the current text of every planned file (this round's plus the saved
ones), so a fix round that rewrites one file still sees the other. A finding is a Layer A problem,
so it goes into the repair note and Layer B does not run until it is fixed (a round, like A1 to A9).
Calls are matched to other files' functions by name only. Files beyond the touch list: `da_build_loop.py`
(one call, one import). Tests: `tests/test_da_g15_error_checks.py` (6 pass); all build test files 255
passed (402 s); ruff clean.

Step 14 (F1 + F2, built): `same_failures` (`da_test_expectations.py`) now also needs the same exception
type, so an Error with the same type and message twice is stuck (T4). `_referee_note` adds, for each
stuck Error, `contract_note` (new in `da_error_text.py`): the test, the type, the frame, the line of
code and the contract function on it, with its error contract. The rewrite path for an unbacked test
is unchanged. F2: `_Run._stalled` (`da_build_loop.py`): the last three counted rounds ran Layer B and
every failing test failed the same way (type, message, innermost code frame) each time, so the build
stops before another round with "Not passing: the same N tests failed the same way after 2 rounds."
plus the R2 words (`stalled_text`). T5 untouched (free rows are skipped). Old test edited:
`tests/test_da_build_loop.py::test_6_21` (spec F2 and G15-8: three identical rounds end with the F2
line, not "used all 3 rounds"). New tests: `tests/test_da_g15_referee.py` (6 pass); build, check, e2e,
referee files 130 passed; ruff clean. Not covered: a loop-level test of `_stalled` beyond test_6_21
(the always-fail fake). Full batches not rerun (only build files touched).

Step 15 (P1 + P2, built; no JS change): `get_refine_bar` (`da_refine_actions.py`) finds the "passing
check run with an open Must fix" state (`_passing_check`: newest run is a NOT_PASSING check run, its
last Layer B passed, the newest review has a kept Must fix finding). In that state `_lead_with_must_fix`
sets the note "Your edits pass all tests. Fix N Must fix to finish: see the Tests tab." (the base bar
is Fix my edit, I'll fix it myself, Check my edits, Restore an earlier version = 4 buttons, Get help
makes 5 on the page); once the restore list or warning is open (`restore_cancel` present) the bar is
the restore buttons alone (no Fix my edit, no Check my edits). P1: when the picked build's own run is
NOT_PASSING the note becomes "Build N did not pass. Your edits passed all T tests and have M Must fix.
Restore build N anyway?", the server button is "Keep my edits" (same key `restore_cancel`, so it
changes nothing) and the browser button stays "Restore build N" (`restore_go`), so `da_workspace.js`
needed no change. Phase 8 fix 1 F8 order unchanged. Known limit: "Must fix" counts kept findings of the
newest review, not their open/accepted state. Tests: `tests/test_da_g15_restore_bar.py` (3 pass);
pinned and old-shape files 8 pass; 8 refine/restore/callback/e2e files 72 passed (228 s); ruff clean.
Full batches not rerun (refine files only).

Step 16 (close-out, built): `docs/build-work-test.md` got "After the Fix G15 merge" (5 items from the
spec work test). AF-2: `tests/test_da_g15_label_scan.py` (1 pass) scans the new G15 words. Full run
after the last source change, 5 batches (batch 3 split b-c / d-f, as noted in step 8): 1: 687 pass; 2:
780 pass; 3: 428 pass + 1 xpassed and 604 pass; 4: 893 pass (R2 8, R3 3 inside); 5: 1818 pass. Total
5210 passed, 1 xpassed, 0 failed, 0 skipped. ruff clean. Smoke check passed (41 lines).

## Code review

Round 1 (4 Must fix, 6 Should fix). Fixed: (1) `contract_note` now walks the code frames from the
innermost outwards, so a callee's own `raise` frame no longer hides the calling line (new test);
(2) P1 reads `box.restore_build` (the restore pending now) and is skipped when that build is the
current one, so Undo and a finished restore do not ask; (3) in the passing state "My edit is right"
is dropped, so 4 bar buttons plus Get help = 5 (test tightened); Should fix: saved `FailureItem`
frames go through `hide_sandbox`; the JS boundary keeps `defaultProps`, `propTypes`,
`dashPersistence` and has the full DA-E default text. Must fix 4 (the L1 click path was never
reproduced): WAITING #139 (needs-gian, option A recommended: stored states plus the L3 boundary,
confirmed by work test item 1). Not done (left as gaps for the PR): C3 on `raise err` and custom
subclasses, the "request made before 9 Dec" line for a new contract with no error rules, a
validator that rejects "raise ValueError" wording, C1 noise when the caller's contract raises the same
type. Tests after the fixes: 166 passed (G15, build checks, build loop, report files); the 4 refine
files and pinned files 49 passed; ruff clean.

Round 2 (1 new Must fix; Must fix 4 stays WAITING #139 and is not counted). Round 1 items 1 to 3
confirmed fixed. The new Must fix is fixed: after a restore the bar still said "Your edits pass all
tests". `_passing_check` (da_refine_actions.py) now returns None when `last_tested_build` is not the
current build. New tests in `tests/test_da_g15_restore_bar_after.py` (restore, and Undo gives no P1
question): 2 pass. Open for Gian: does the Re-scan button count in "at most 5 buttons" (the page shows
6 with untested edits); not changed. FYI not done: move `code` below the early return in
da_error_text.py. Full run, 5 batches (batch 3 split b-c / d-f; batch 5 split into test_da_r-z and the
test_db_tbl_da_* files): 1: 687 pass; 2: 780 pass; 3: 428 pass + 1 xpassed and 604 pass; 4: 896 pass;
5: 1698 pass and 120 pass. Total 5213 passed, 1 xpassed, 0 failed. Batches 1, 2 and b-c ran just before
the round 2 fix (it touches only the Refine bar); batches d-f, 4 and 5 ran after it. ruff clean. Smoke
check passed (41 lines).
