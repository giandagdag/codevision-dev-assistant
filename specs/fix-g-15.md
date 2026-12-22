# Fix G15: a request page that never stops redrawing, the error contract between files, real errors in fix rounds, the referee on Errors

Version 1.0 APPROVED, 8 Dec 2026 16:37 SGT (Gian: "Yes ok", plus "the error rule, real error in fix
rounds and referee"). From `claude/work-test-2026-12-08-findings.md` W8-1 to W8-6. **Queued after Fix
G14 is merged** (G13 is building now, G14 is queued behind it). Branch `phase-g-fix-15`, cut from the
newest `origin/auto/phases-7-10` after G14. Builder: commit this spec as `specs/fix-g-15.md` first.
Normal build: plan with `## Steps`, plan review, small steps with tests, code review (max 3 rounds,
results in the plan), full pytest, ruff, smoke check, screenshots. Commit subjects "G15 step N". PR
into `auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies here word for word**, with
characterisation tests for G9 Part 2 (T3 to T5, B1 and B2), Fix NP (N1 to N6), Phase 8 fix 1 (F5,
F10, Undo my edits), G5 N6 and G9 S5/S6 ("Opening..." and the address rules), and G12 P2/P3.

## Screens and flows this touches

Developer Assistant request page (every step, because of Part 1), Build and Test (Layer A, Layer B,
repair rounds, Build tab, Tests tab), Refine restore bar at NOT_PASSING. Admin: none.

## Saved data from older versions: what still reads it

Builds, outcomes and Refine state saved before G15 read as today. An old `error` outcome with no
exception type shows "Error (type not recorded: built before 9 Dec)". **CVDA-2026-0019 at work must
open normally after the merge with no data change** if the Part 1 cause is in drawing code; if the
cause is saved state, a one-off repair in `scripts/` (dry run first, backup of `devassist.db`,
prints what it changes). Old-data pack rows for: an Error outcome without type, a Refine restore
picker open at `b_written` with untested edits, a passing check run with one open Must fix.

## Part 1. The page that redraws every 2 seconds (W8-4)

Facts from the work test (findings W8-4 evidence): no browser reload; every ~2 s `show_page` is
triggered by `url.pathname` and `url.search` together with the same address and refresh counter 0;
`poll_build` fires once per cycle with `n_intervals=None` (a new Interval) and never asks for a
redraw. In dcc.Location 3.4.0 both props are sent together only on **mount**, so the home shell's
`dcc.Location(id="url")` is re-mounted every cycle: something on this page's draw throws, the app frame
above the Location is rebuilt, the new Location announces the address, `show_page` draws the same page,
it throws again. Only CVDA-0019 in this state: `b_written`, NOT_PASSING, after Check my edits passed 8
of 8 with 1 Must fix, then Restore build 1, then Re-scan with an untested edit in
`word_count_cli.py`; the restore picker shows "Pick the build to go back to." with Undo my edits
(back to build 1), Restore build 2, Cancel, Get help. Dev panel also showed many `[@mantine/core]
Failed to parse color` per draw. (`Cannot set properties of undefined (setting 'order')` is the
dev panel's own dagre graph, not the app.)

| # | Piece |
|---|---|
| L1 | **Reproduce first (stop rule: say which cause before changing code).** Demo mode, fake browser folder, Playwright: a request whose CLI calls a util that raises (W8-1 shape) builds NOT_PASSING; edit the CLI; Re-scan; Check my edits (fake: tests pass, 1 Must fix); Restore build 1; Re-scan. Record `page.on("pageerror")`, console errors and the number of `show_page` calls (a test hook counter) for 20 s. Expected today: a loop. If it does not loop, add the Restore-picker-open + untested-edits + passing-check-run combination to the fake state directly and say what was needed |
| L2 | **Name and fix the throwing part.** The recorded error names the component. Leads, in order: the Refine restore bar (a button list whose labels or indexes come from builds that no longer line up after Restore: "Restore build 2" while last tested is build 1), the Versions block, the Tests tab findings table with the new Must fix, a Mantine prop with a value it cannot take (link to L5). Fix at the source; no try/except that hides it |
| L3 | **No part of the request page can take the app frame down.** The request page content is drawn inside one error boundary of our own (a small wrapper component or Dash's per-component boundary, whichever Dash 3.4 supports cleanly). A part that throws shows the DA-E code message (G12 P2 text) in its place and logs the error; the rest of the page and the home shell stay. Prove it with a fake part that throws |
| L4 | **Redraw guard test.** Playwright: every request page state in the old-data pack and the demo flows (Understand to Handoff, Refine, Enhance) is opened and left alone for 20 s; `show_page` runs at most once and "Opening..." never shows again after the first draw. This becomes a standing test |
| L5 | **Colour warnings (W8-6).** Find every Mantine `color`/`c` value that is not a theme colour, CSS colour or `dimmed` (a missing dict key, None, a custom word). Fix each; a unit test walks the drawn component trees of the demo flows and fails on an unparseable colour |
| L6 | **0019 opens.** After the fix, the L1 state opens in one draw and shows the Must fix on the Tests tab. The work test confirms CVDA-2026-0019 itself |

## Part 2. The error rule between files (W8-1)

At work the AI wrote `word_count_util.validate_and_count_words`, which **raises**
`ValueError("INVALID INPUT")`, and `word_count_cli.main()`, which calls it with no `try` and checks
`if word_count is None: print("INVALID INPUT")` (dead code). The frozen tests run the CLI `main()`, so
the error escaped. Each file made sense alone; they disagreed with each other.

| # | Piece |
|---|---|
| E1 | **The agreement names how each function reports bad input.** The step that shows "Function names agreed" also fixes, per planned function, one error contract: `returns <value>` (for example `returns None`, `returns 'INVALID INPUT'`) or `raises <ExceptionType>`, plus for a CLI entry point what it prints and its exit behaviour. Taken from the criteria and decisions where they say it; otherwise the planner picks one and it is shown on the Approach tab as "How errors are reported" (read only, plain words). Saved with the contract |
| E2 | **Both files are built to it.** The Builder prompt lists the contracts of the functions each file calls: "`validate_and_count_words` raises ValueError on bad input. Every caller must catch it." The repair note repeats it |
| E3 | **Plain-code check in Layer A (AST, no AI).** For each call from one planned file to another: the callee's contract is `raises X` and the call is not inside a `try` that catches X (or a parent class) → Layer A finding "word_count_cli.py line 14 calls validate_and_count_words, which raises ValueError, without catching it". The callee's contract is `raises` but the caller tests the result for `None` → finding "line 16 checks for None, but validate_and_count_words never returns None". A callee whose code raises an exception type not in its contract → finding. Findings go into the repair note; no Layer B run until they are fixed (uses a round as Layer A does today) |
| E4 | Old requests with no error contract: E3 is skipped, Approach shows "How errors are reported: not agreed (request made before 9 Dec)" |

## Part 3. The real error reaches the screen and the fix rounds (W8-2)

At work T-6 to T-8 showed **Error** with "What happened: INVALID INPUT", the same as expected, so the
rows looked like passes and the 3 repair rounds were told nothing useful (30 s, both files rewritten
each time).

| # | Piece |
|---|---|
| R1 | **Record the exception.** The sandbox runner stores, for an `error` outcome: exception type, message, and the last 20 traceback lines (server paths and the temp folder as `<sandbox>`, secrets `[hidden]`, same rules as Fix NP N3). Standard library only |
| R2 | **Show it.** Build tab "What happened" for an Error: `ValueError: INVALID INPUT (raised, not printed)` in red, with a "Show details" toggle for the traceback tail. Tests tab Result column: "Error: ValueError" and Evidence "Test stopped before it could record evidence: ValueError raised in word_count_util.py line 15, called from word_count_cli.py line 14". Never just the message |
| R3 | **The repair note carries it.** Each Error in the repair note: test ID, criterion, expected, exception type and message, the two innermost frames inside planned files (file, line, code line), and one plain sentence: "The test expected printed output but the code raised ValueError. Catch it where the output is printed, or change the callee to return a value, as the error contract (E1) says" |
| R4 | **Test report (D1).** Error rows in the PDF show the type, message and traceback tail |

## Part 4. The referee also handles Errors (W8-3)

G9 T4 did not fire across 3 identical rounds: it is keyed on a Fail with the same actual value, and
Errors have no evidence line.

| # | Piece |
|---|---|
| F1 | T4 also fires when the same frozen test ends in **Error with the same exception type and message** in two rounds. The referee then checks the error contract (E1) and the two frames (R3): a contract mismatch between planned files → the next round's note names the exact call and fix (no blind rewrite); a test that cannot be met by any code (for example it calls a function the contract does not have) → T4's existing rewrite path |
| F2 | **Same failure, no change, stop early.** If a round's code changes do not change any failing test's outcome (same type, message, frame), the build does not spend the next round the same way: the referee note is used, and if that round also changes nothing, the build stops with "Not passing: the same 3 tests failed the same way after 2 rounds" and the R2 details. T5 (a referee-only round is not counted) unchanged |

## Part 5. Restore after a passing check run (W8-5)

After his edit passed 8 of 8 (with 1 Must fix), Gian pressed Restore build 1, which put back the
failing build, and then could not find his way among 9 buttons.

| # | Piece |
|---|---|
| P1 | Restoring a build that did **not** pass when a later run of his edits **did** pass asks first: "Build 1 did not pass. Your edits passed all 8 tests and have 1 Must fix. Restore build 1 anyway?" with **Keep my edits** (default) and **Restore build 1** |
| P2 | At NOT_PASSING after a passing check run the bar leads with the Must fix: "Your edits pass all tests. Fix 1 Must fix to finish: see the Tests tab", and shows at most 5 buttons (Fix my edit, I'll fix it myself, Check my edits, Restore an earlier version, Get help); the restore list (Undo my edits, Restore build N, Cancel) opens only from Restore an earlier version. Phase 8 fix 1 F8 order kept for the 5 |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G15-1 | Given the L1 flow in demo mode, when the request page is left alone 20 s, then `show_page` ran once, no "Opening..." after the first draw, no page error (Playwright) |
| G15-2 | Given a fake page part that throws, then that part shows the DA-E message, the rest of the page and the menu work, and the address component is not re-mounted |
| G15-3 | Given every old-data and demo request state, then the L4 redraw guard passes |
| G15-4 | Given the demo flows, then no Mantine colour value fails to parse (L5 test) |
| G15-5 | Given criteria where the util raises and the CLI prints, then the Approach tab shows both error contracts and the Builder prompt names them |
| G15-6 | Given fake code where the CLI calls a raising util with no try, then Layer A reports the call line and Layer B does not run; given the CLI checks `is None` on a raising callee, then the second finding shows |
| G15-7 | Given a test ending in ValueError, then the Build tab shows "ValueError: INVALID INPUT (raised, not printed)", the Tests tab shows the R2 evidence line, the PDF shows type and traceback tail, and no server path appears |
| G15-8 | Given 2 rounds with the same Error, then the referee note names the call and the contract, and a third identical round stops the build with the F2 line |
| G15-9 | Given a passing check run with 1 Must fix and Restore build 1 pressed, then the P1 question shows and Keep my edits changes nothing |
| G15-10 | Given NOT_PASSING after a passing check run, then the bar shows the P2 line and at most 5 buttons |
| G15-11 | Z2 characterisation tests (G9 Part 2, Fix NP, Phase 8 fix 1, G5 N6, G9 S5/S6, G12 P2/P3) still pass; AF-2 label scan passes |

## Work test (for `docs/build-work-test.md`)

1. Open CVDA-2026-0019: it opens once and stays still. Read the Must fix on the Tests tab.
2. New request "Word count CLI" with the same criteria: check the Approach tab shows how errors are
   reported, and the build passes without a hand edit.
3. Take a passing build, break the CLI by removing the `try`, Check my edits: the Build tab names
   `ValueError`, and the fix round fixes the call, not both files.

## Out of scope

- Changing the number of repair rounds.
- Chrome DevTools at work (blocked by bank policy); diagnosis keeps using server logs and the Dash
  debug panel.
