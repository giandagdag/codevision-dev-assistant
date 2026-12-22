# Fix G22: two folder buttons, not three

Version 1.0 APPROVED, 15 Dec 2026 14:35 SGT (Gian: "Add the fix for this as well"). Tiny fix, queued after G21.

Branch `phase-g-fix-22`, cut from the newest `origin/auto/phases-7-10`. Builder: commit this spec
as `specs/fix-g-22.md` first. Plan with `## Steps`, plan review, build with tests, code review,
full pytest, ruff, smoke check. Commit subjects "G22 step N". PR into `auto/phases-7-10`; the chief
merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files by name, never `git add -A`.
No existing working function may break (G12 regression safety net must stay green).

## Why

Work test, same request, after Refine "Change how it's built" then Accept approach and Accept test
plan: at READY TO BUILD the bar under the chat shows **three** folder buttons: "Use /imagebuild"
(G17), "Choose workspace folder" and "Change folder". The last two both open the folder picker, so
the developer cannot tell which is right. ("Change folder" at start exists only for P26: link a
different folder that has the same name, on purpose.)

## What we build

| # | Piece |
|---|---|
| C1 | **When a folder was linked before** (the step went back to start, e.g. after a refine): show exactly two buttons: **Use /<folder>** (filled, first) and **Pick a different folder** (light). "Pick a different folder" opens the picker and allows a same-named different folder (keeps P26 working) |
| C2 | **When no folder was ever linked:** one button, **Choose workspace folder**, as today |
| C3 | At `ws_ready` (folder linked and checked) the light button reads **Pick a different folder** too (today "Change folder"), so one name is used everywhere; update `WORKSPACE_NOTES` / the "use Change folder" sentence to match |
| C4 | Labels come from `da_workspace_flow.py` constants only; the layout code (`_workspace_buttons`) reads them. Old "Change folder" key may stay as the internal key; only the label and the start-step list change |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G22-1 | Given a request whose folder was linked, when it goes back to the folder step after a refine, then the bar shows exactly "Use /<folder>" and "Pick a different folder", in that order |
| G22-2 | Given a request with no folder linked yet, the bar shows only "Choose workspace folder" |
| G22-3 | "Pick a different folder" can link a different folder with the same name (the existing P26 test still passes) |
| G22-4 | No screen, note or chat line says "Change folder" any more (search test over the label constants and notes) |

## Work-test line for Gian (after merge)

Refine a request that already has a folder: the folder step shows only "Use /<folder>" and "Pick a different folder".
