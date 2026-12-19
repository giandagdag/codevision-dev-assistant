# Fix G21: code that exits Python is named and fixed, and load-only browser test flakes stop pausing the team

Version 1.0 APPROVED, 15 Dec 2026 11:59 SGT (Gian: "Yes go ahead", after the 15 Dec work test). Queued after G20.

Branch `phase-g-fix-21`, cut from the newest `origin/auto/phases-7-10`. Builder: commit this spec
as `specs/fix-g-21.md` first. Plan with `## Steps`, plan review, build with tests, code review,
full pytest, ruff, smoke check. Commit subjects "G21 step N". PR into `auto/phases-7-10`; the chief
merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files by name, never `git add -A`.
No existing working function may break (G12 regression safety net must stay green).

## Why (work test, 15 Dec 2026, request CVDA-2026-0023)

Request "Add username length and format validation module", on-prem model `reasoning-vlm`.
Build & Test: **0 of 7 passed**. All 7 tests show the same evidence:
"Test stopped before it could record evidence: SystemExit raised in username_validator.py line 43".
The 3 fix rounds (11:33 to 11:34) each said "7 of 7 tests failed. Fixing only username_validator.py"
and changed nothing that mattered. The report shows "Error: SystemExit".

Reading: the generated module stops Python (a `sys.exit()` or argparse `parse_args()` reached when
the tests import or call it). No test ever ran, so "0 of 7 passed" really means "could not test".
The criteria all say "expect the system **prints** ...", which pushes the model toward a
command-line script. Not an AI-server problem: the server answered every round within the minute.

Separately, the same G12 browser test
(`tests/test_da_g12_w41_orders_browser.py::test_f2_slow_server_fast_clicks_home_admin_home_start`)
failed only on the push CI run of PR 156 (#157) and PR 158 (#159), green on the pull_request run
and on re-run, and the capability map pictures test did the same (#155, #122). Each one stopped the
team until Gian re-ran CI by hand.

## Part A: code that exits Python

| # | Piece |
|---|---|
| A1 | **Plain-words reason in the report.** When a test outcome's exception is `SystemExit` (also `KeyboardInterrupt`), the Tests tab, the PDF report and the chat say: "Code stopped the program (sys.exit or command-line parsing) at <file> line N, so this test could not run." The Result column says **Could not test**, not "Error". Reuse `da_error_text.py` (`what_happened`, `evidence_sentence`); one new branch, not a second wording path |
| A2 | **Fix rounds get the cause, not just the name.** The fix prompt for an outcome with `SystemExit` states: "Your code exits Python when it is imported or called (line N). Move the check into a function that returns its result. Keep any command-line code inside `if __name__ == "__main__":`. Do not call sys.exit or parse command-line arguments elsewhere." Include the offending source line |
| A3 | **Same failure, same fix = stop early.** If round 2 shows the same `SystemExit` at the same place as round 1, stop the loop with A1's wording instead of spending round 3 (saves an on-prem call) |
| A4 | **Build rule for the generator.** The generation prompt for any module states: no `sys.exit`, `exit`, `quit`, `input()` or argparse parsing outside `if __name__ == "__main__":`; "prints" in a criterion means the function returns (or prints) the text, not that the module is a script. Wording comes from one constant, used by both the generator and A2 |
| A5 | **Pre-test check (cheap, no AI).** Before running tests, a static scan of each generated file (Python `ast`) flags a module-level or function-level `sys.exit`/`exit`/`quit`/`parse_args` call that is not under `if __name__ == "__main__":`. If found, the round is spent on fixing that (A2 prompt) without running the 7 tests first |

### Acceptance (Part A)

| ID | Given / When / Then |
|---|---|
| G21-1 | Given generated code that calls `sys.exit(1)` at import, when tests run, then every result reads **Could not test** with the A1 sentence and file/line, in the Tests tab, the PDF and the chat |
| G21-2 | Given that code, when a fix round runs, then the fix prompt holds the A2 text and the offending line (unit test on the built prompt) |
| G21-3 | Given the same SystemExit at the same place in rounds 1 and 2, then round 3 does not run and the chat says why |
| G21-4 | The generator prompt holds the A4 rule (from the shared constant); a criterion with "prints" still produces a callable function in the fake-provider end to end test |
| G21-5 | A5 flags `sys.exit` / `parse_args` outside the main guard, and does NOT flag them inside `if __name__ == "__main__":` (both cases tested) |
| G21-6 | Other exceptions (ValueError etc.) keep today's G15 wording unchanged (existing tests stay green) |

## Part B: browser tests that fail only under load

| # | Piece |
|---|---|
| B1 | **One shared, longer wait** for the Dash browser tests: a single helper (or fixture) that waits for "page ready" (no "Still opening", target clickable) with a CI-friendly timeout, used by the two tests named above first, then by any browser test that uses its own short wait |
| B2 | **One automatic retry, browser tests only, clearly reported.** A failed browser test is re-run once in the same job; if the retry passes, the run is green but CI prints a "FLAKY (passed on retry): <test>" line, and `ops/ci_failures.py` counts it. A second failure stays red. Non-browser tests never retry. If a retry plugin is needed it must already be installed in CI; otherwise write the retry in the test helper. The plan says which and why |
| B3 | **Merge gate unchanged.** A red check still blocks the merge and still needs Gian. Only B1/B2 make red rarer |

### Acceptance (Part B)

| ID | Given / When / Then |
|---|---|
| G21-7 | The two named tests use the B1 helper; the plan lists every other browser test moved to it |
| G21-8 | A test that fails once then passes shows green plus a FLAKY line; one that fails twice stays red (both proven with a small self-test) |
| G21-9 | Full pytest and the G12 regression gate are green on the PR; no merge rule is loosened |

## Out of scope

Changing the AI server, the 120 s on-prem timeout, or the Understand flow wording of "prints".

## Work-test lines for Gian (after merge)

1. Re-run a request whose criteria say "prints ..." on `reasoning-vlm`: tests should run and the code should be a callable function.
2. If the model still writes `sys.exit`, the Tests tab says **Could not test** with the plain sentence, and the build stops after 2 rounds, not 3.
