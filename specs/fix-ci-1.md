# Fix CI-1: the team reads its own CI failures, steadier browser tests, longer CI limit

Version 1.0, APPROVED by Gian 30 Nov 2026 10:54 SGT ("Yes queue it"). Queued after Upgrade H.
Branch `phase-fix-ci-1`. Size 8 (estimate). Test and CI changes only. No Developer Assistant code changes.

## Why

On 30 Nov, PR 126 (Upgrade H) stopped the team three times in one morning. Each time the chief opened a
needs-gian issue (#127) because no worker can read a GitHub CI log. None of the failures were in Upgrade H
code:

| Run | Failure | Real cause |
|---|---|---|
| 46321128410 | `test_h23_the_scan_never_writes_under_the_source_folder` PermissionError | Test made folders read-only. Linux blocks that, Windows does not |
| 46334511990 | `test_g11_17_...` TypeError `_cyreg` of null | Map wait ran before the map existed |
| 46340849763 | `test_g11_17_...` and `test_click_on_empty_space_clears_the_focus`, "Target crashed" | Chromium tab crash on the GitHub runner (same as G9-c) |

The pattern started earlier: G9-c, G10-b and G10-c are all parked flaky browser tests. The full CI run takes
15 to 16 min against a 20 min limit.

## What to build

| # | Part | Who | What |
|---|---|---|---|
| C1 | Failure lines GitHub can show without a login | Builder | In `.github/workflows/ci.yml`, run pytest with `--junitxml=ci-junit.xml`. Add a step with `if: failure()` that runs `python .github/scripts/ci_annotate.py ci-junit.xml`. It is standard library only, and prints one `::error title=<test id>::<first 3 lines of the failure message>` per failed or errored test (10 at most, plus one line "N more failed"). Also print the pytest summary line ("1 failed, 4886 passed ..."). The annotations then appear on the public check-run annotations API, which needs no login |
| C2 | Chief reads failures itself | Project chat (ops files are blocked for workers) | New `ops/ci_failures.py <branch>`. Standard library `urllib` calls the public API: latest runs for the branch, jobs, then check-run annotations. It prints each failed test and its message lines, or "no failure lines found". New chief rule in `.claude/agents/chief.md`: when CI fails, run it and launch the builder with the lines. Open a needs-gian issue only when (a) no failure lines are found, or (b) the same test still fails after 2 builder fix attempts. Applied on disk by the chat when this item starts, and committed by the chief as "Phase A fix 10" (same way as Phase A fix 9) |
| C3 | One safe map wait | Builder | `tests/da_browser.py`: one helper `wait_for_map_ready(page, min_nodes=1, timeout=20000)`. Its predicate is null-safe and never throws. Every capability-map browser test uses it instead of its own `wait_for_function` on `_cyreg`. Keep `wait_for_tap_hook` |
| C4 | Fewer browser crashes on Linux | Builder | `_chromium()` launches with `args=["--disable-dev-shm-usage"]` (also done as a quick fix inside PR 126; keep it). Map browser tests get a fresh page per screen size, and every test closes its page and context in a `finally` |
| C5 | Un-park when steady | Builder | Remove the xfail marks on G9-c, G10-b, G10-c and G11-b. Then run CI **3 times** on the branch (push plus 2 re-runs, or 3 empty commits). Any test that fails even once gets its xfail back, with the failure text in `specs/parked-items.md`. Report the 3 results in the plan |
| C6 | Time limit and slow tests | Builder | `timeout-minutes: 30`. Add `--durations=15` to the CI pytest call so the slowest tests show in the log. No test speed work in this fix |

## Acceptance criteria

- CI-1: Given a failing test on CI, then the check-run annotations API (no token) lists that test id and its first message lines.
- CI-2: Given `ops/ci_failures.py phase-fix-ci-1` run on the laptop after a red run, then it prints the failed test ids, and given a green run it prints "no failure lines found".
- CI-3: No capability-map browser test calls `getElementById('da-map-graph')._cyreg` outside `wait_for_map_ready` or after it.
- CI-4: 3 CI runs on the final commit: both runs (push and pull_request) are green each time, or the tests that failed are parked with their text.
- CI-5: CI job limit is 30 min, and the log shows the 15 slowest tests.
- Full pytest on the laptop, ruff and the smoke check pass, as usual.

## Not in this fix

- Speeding up the test suite (decide later from the `--durations` list).
- Retrying failed tests automatically. It hides real bugs.
- Any change to Developer Assistant screens or agents.

## Note for the chief

This item changes the CI workflow. The PR checks for its own PR run on the new workflow, so check that the
annotations step appears in the job before merging.
