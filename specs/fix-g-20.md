# Fix G20: keep CLAUDE.md under its size budget for good (Current phase holds only the last few)

Version 1.0 APPROVED, 14 Dec 2026 20:52 SGT (Gian: "Ok go ahead"). Tiny fix, queued after G19.

Branch `phase-g-fix-20`, cut from the newest `origin/auto/phases-7-10`. Builder: commit this spec
as `specs/fix-g-20.md` first. Plan with `## Steps`, plan review, build with tests, code review,
full pytest, ruff, smoke check. Commit subjects "G20 step N". PR into `auto/phases-7-10`; the chief
merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files by name, never `git add -A`.

## Why

`CLAUDE.md` has a 6,000-byte budget (Phase A, A3 "lean context pack": every worker reads it on
every run, and re-reading context is about 79% of the team's token cost). The "Current phase"
section grows by one line of merged PR history with every fix, so the size test
(`test` that checks CLAUDE.md is at most 6000 bytes) goes red every few fixes. It did on PR 153
(6,076 bytes, issue #154), which stopped the team.

## What we build

| # | Piece |
|---|---|
| P1 | **Rule in CLAUDE.md "How we work"** (one line): "Current phase holds the fix in progress and at most the 2 most recently merged fixes, one short line each. Older history lives in STATUS.md, the specs and the PRs; delete it from here." |
| P2 | **Apply it now:** rewrite "Current phase" to the fix in progress (G20) plus the last 2 merged (G19 and G18, with PR numbers), and the existing lines about Phases 0 to 9, the redesign and "Review my code". Correct G17's status (merged, PR #149) if it is still listed. No other part of CLAUDE.md changes |
| P3 | **A second test next to the size test:** "Current phase" names at most 3 fixes (count the lines/entries in that section; the plan picks a simple, robust way and says it). The size test itself is unchanged (still 6000) |
| P4 | **Builder note:** `.claude/agents/builder.md` is an ops file the builder may not edit (safety hook). So the builder writes the one line it would add ("when you update Current phase, follow the CLAUDE.md rule and keep at most 3 fixes") into the PR body under "For the chat to add to builder.md"; the Claude chat adds it on disk afterwards |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G20-1 | CLAUDE.md is at most 6000 bytes and well under it after P2 (say so in the plan, with the number) |
| G20-2 | "Current phase" holds at most 3 fixes; the new test passes, and fails on a copy with 4 |
| G20-3 | Every other section of CLAUDE.md is byte-for-byte unchanged except the P1 line (diff in the PR) |
| G20-4 | Full pytest, ruff and the smoke check are green |

## Out of scope

Raising the 6000 budget; any other content of CLAUDE.md; STATUS.md.
