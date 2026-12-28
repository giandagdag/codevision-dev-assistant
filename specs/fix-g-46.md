# Fix G46: bigger logos in the header and on the sign-in pages (quick fix)

**Asked by Gian, 28 Dec 2026 SGT: "Please queue this as Fix G46. Quick fix lane."** He tried these sizes at work on
28 Dec and approved them. This is the order for the quick fix, not a spec: no plan, no plan review, one code review
round. His part about the browser tab icon is a separate fix, G47.

**Branch `phase-g-fix-46`, cut from the newest `origin/main`** (G45 is merged, 2db88d5). One commit, subject
"G46: bigger logos". This file does not need to go into `specs/`; if it is committed there as
`specs/fix-g-46.md`, that is fine and does not count as a changed file. PR into `main`; the chief merges.

**The 3-file limit:** 2 app files change, plus the 2 test files that hold the old numbers. Gian named these 4 files
himself, so the limit is not a reason to stop. A fifth file is: then stop and say why in the worker note.
Leave `APP_VERSION` and "Current phase" in `CLAUDE.md` as they are. G47 comes right after and updates both for the two
fixes.

## The change (height in px, own proportions)

| Where | From | To | File |
|---|---|---|---|
| Sign-in pages, CodeVision logo in the card | 40 | **140** | `src/web/da_sign_in_pages.py`, `.brand img` in `STYLE` |
| Sign-in pages, UOB logo in the top bar | 28 | **36** | same file, `.bar img` |
| Header, CodeVision logo | 32 | **48** | `src/web/da_home_web_server.py`, `_header` |
| Header, UOB logo | 28 | **36** | same function |

Tests: in `tests/test_da_g34_logos.py`, `{"height": 32}` becomes 48 and `{"height": 28}` becomes 36. In
`tests/test_da_g34_logos_browser.py`, 32 becomes 48, 28 becomes 36, and width 128 becomes **192** (the made-up logo is
160 x 40, so 192 at 48 px high; change the comment too).

**Stays:** header and top bar 60 px high; `max-width:100%` and `object-fit:contain` on the card logo, so it is never
wider than the card; texts, colours, order, divider, profile menu, the text "CODEVISION" without a file, every field
and button.

## Tried by Claude chat (28 Dec, cloud copy at 2db88d5)

Exactly this change is 4 files and 8 lines. All G34, G29, G32 and brand tests pass (208), the browser tests at 1366
and 1920 px included.

## Done when

- The G34, G29 and G32 tests pass, the full test run is green, ruff is clean and the smoke check passes.
- `git diff --stat origin/main` shows only the 4 files above (and `specs/fix-g-46.md`, if it was committed).
- One code review round has 0 Must fix. No real logo is in the PR or its pictures.

No saved data, `ops/` or `.claude/` file changes.
