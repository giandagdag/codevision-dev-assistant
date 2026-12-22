# Phase A fix 15: the team opens its own PRs (`chief_tick.py pr`) and closes answered questions

Version 1.0 APPROVED, 19 Dec 2026 11:29 SGT (Gian: "Ok go."). Written in the project chat after
issue #183. Queued right after Fix G26, before G27. Small fix.
Updated 19 Dec 12:25 SGT (Gian: "Yes"): P6 added, after the chief acted on #183 but left it open
with Next still waiting on it.

Branch `phase-a-fix-15`, cut from the newest `origin/auto/phases-7-10`. Builder: commit this spec
as `specs/phase-a-fix-15.md` first (already there if the branch is cut after 19 Dec 11:40). Plan with
`## Steps`, plan review, build with tests, code review, full pytest, ruff, smoke check. Commit
subjects "A15 step N". Stage files by name, never `git add -A`.
**This fix changes the team's machinery, so Gian merges it, not the chief.** The chief opens a
`needs-gian` issue "A15 ready: please merge PR #N" once CI is green. Until A15 is merged, the PR for
A15 itself is opened the old way (Claude chat or Gian).

## 1. Why

| When | What happened | Root cause |
|---|---|---|
| 18 Dec 23:47 (#178) | G24 built and pushed, no PR. Claude chat opened #179 | Builder's `gh pr create` denied |
| 19 Dec 04:18 | Builder opened #181 itself | Worked once, with the #178 note |
| 19 Dec 11:51 (#183) | Chief launched the builder on the answer but left #183 open and Next on "wait for Gian on #183". When the builder finished, the tick would have returned `waiting` and parked G26. Claude chat closed #183 at 12:25 | Closing the issue depends on the chief remembering |
| 19 Dec 11:00 to 11:21 (#183) | G26 built and pushed, team stopped (WAITING FOR YOU). Claude chat opened #184 | `gh` is denied in dont-ask mode; `chief_tick.py` has no PR command |

The safety hook already allows `gh pr create`, but the permission mode refuses `gh` before the hook
runs. `.venv/Scripts/python ops/chief_tick.py ...` is allowed, and `chief_tick.py` already runs `gh`
inside Python for `merge` and `issue`. So the fix is one more command there, not a looser permission.

AS400 comparison: today the job can submit its result to the reply queue but has no command to file
it for review. A15 adds that one command, with the same checks the merge command already has.

## 2. What we build

| # | Piece |
|---|---|
| P1 | **`chief_tick.py pr --head <branch> --title "<title>" --body-file <path>`**. Function `open_pr(head, title, body_file, gh=run_gh)` next to `merge_pr`. Base is always `MERGE_BASE` (`auto/phases-7-10`), never an argument. Runs `gh pr create --base auto/phases-7-10 --head <branch> --title <title> --body-file <path>` through `run_gh`, and prints the PR address |
| P2 | **Checks before opening** (refused with `Refused: <reason>`, exit 1, same as `merge`): the head starts with `phase-`, `auto/phase-` or `upgrade-` and is not `main` or `auto/phases-7-10`; the body file exists, is inside the repo's `logs/` folder, and is not empty; the head branch exists on `origin` (`gh api repos/{owner}/{repo}/branches/<head>`) |
| P3 | **No duplicates.** If an open PR already has that head (`gh pr list --head <branch> --state open --json number,url`), print `already open: <url>` and exit 0. Re-running is safe |
| P4 | **Builder and chief instructions.** `builder.md`: at the end, write the PR body to `logs/pr-body-<branch>.md` and open the PR with `.venv/Scripts/python ops/chief_tick.py pr ...`, never `gh pr create`. `chief.md`: if a branch is built and pushed with code review passed but has no PR, open it with the same command before thinking about `needs-gian`. A refused `pr` command goes to `needs-gian` with the refusal text |
| P5 | **CLAUDE.md is not changed** (size budget). The command is listed in `chief.md` next to `merge` |
| P6 | **The tick closes an answered question once the chief acted on it.** In `_wake_for_answer`, after the chief run returns `ran`: if the chief launched a worker (`running.json` exists) or the `Next:` line no longer mentions `#N`, and issue #N is still open, the tick comments "Closed by the tick: the chief acted on this answer (A15)." and closes #N. If a worker was launched and `Next:` still says to wait for Gian on #N, the tick also sets `Next:` to `check the <agent> result (answer to #N acted on)`. If no worker was launched and `Next:` still waits on #N, #N stays open (the chief needs more from Gian). A `gh` failure here is logged once and never stops the tick |

**Protected folders:** this fix changes `ops/chief_tick.py` (and its tests for P6), `.claude/agents/builder.md` and
`.claude/agents/chief.md` only, plus tests. It does not change `ops/safety_hook.py`,
`.claude/settings*.json`, the usage guard or the merge rules.

## 3. Saved data from older versions

None. No database or state file changes.

## 4. Acceptance (fake `gh`, no network)

| ID | Given / When / Then |
|---|---|
| A15-1 | Given head `phase-g-fix-27` on origin, a body file in `logs/` and no open PR, when `pr` runs, then fake gh gets `pr create --base auto/phases-7-10 --head phase-g-fix-27 --title ... --body-file ...` and the address is printed |
| A15-2 | Given an open PR for that head, then no `pr create` call is made and `already open: <url>` is printed, exit 0 |
| A15-3 | Given head `main`, `auto/phases-7-10` or `feature-x`, then `Refused:` and exit 1, no gh call that writes |
| A15-4 | Given a body file outside `logs/`, missing, or empty, then `Refused:` and exit 1 |
| A15-5 | Given the head branch is not on origin, then `Refused: branch <head> is not pushed` and exit 1 |
| A15-6 | Given a gh failure on `pr create`, then `Refused: gh pr failed: ...` and exit 1 (no crash) |
| A15-6b | Given an owner answer on #183, a chief run that launches the builder and leaves `Next: wait for Gian on #183`, then #183 gets the close comment and is closed, and `Next:` reads `check the builder result (answer to #183 acted on)`. Given a chief run that launches nothing and leaves `Next:` waiting on #183, then #183 stays open. Given a gh failure on close, one log line and the tick still returns |
| A15-7 | `builder.md` and `chief.md` name `chief_tick.py pr` and no longer tell anyone to run `gh pr create` (a text test) |
| A15-8 | Full pytest green, every existing ops and safety-hook test still green, ruff and smoke check pass |

## 5. Out of scope

- Letting workers run `gh` directly, or changing the permission mode.
- The chief merging A15 itself.
- Draft PRs, reviewers, labels on PRs.

## Work-test line for Gian (after merge)

The next fix after A15 (G27) ends with a PR the builder opened itself, and the board never shows
WAITING FOR YOU just to open a PR.
