# Fix G12: never stuck on "Opening...", old saved data still reads, regression net, version summary PDF, whole-version undo only

Version 1.0 APPROVED, 4 Dec 2026 13:15 SGT. Gian: "1. Yes OK. 2. Yes OK." (G12 as written; whole-version
undo on the newest version only). Every choice below is decided; no D-x is open. Written from Gian's
work test of 4 Dec (photo of the terminal, folder `devassist_p7-10_v9` = `auto/phases-7-10` at 16116ee;
the line numbers in the photo match that commit exactly).

Branch `phase-g-fix-12`, cut from the newest `origin/auto/phases-7-10`. Normal build: plan
`specs/fix-g-12-plan.md`, plan review, small steps with tests, code review (max 3 rounds), full pytest,
ruff, smoke check. Commit subjects "G12 step N". PR into `auto/phases-7-10`; the chief merges. This
spec is already on `auto/phases-7-10`, so nothing to copy. **Part R (regression net) is built first**,
so Parts P, V and U are checked by it.

## 0. What Gian saw (4 Dec)

| ID | What | Severity |
|---|---|---|
| W4-1 | Start a change request: nothing happens, F5 needed (W26-7 again, after G9 S5) | High |
| W4-2 | **No existing request opens**; every one stays on "Opening...". Terminal: `ValidationError: 1 validation error for SearchHit snippet: String should have at most 500 characters` in `db_tbl_da_discovery._to_result` line 202 | Critical |
| W4-3 | Version details dumps every change on one screen; wants a short summary and a PDF | Medium |
| W4-4 | Remove the per-change Undo buttons (Upgrade H U1/U2). Admin undoes a whole version or nothing | Medium |

## 1. Root causes (checked in code and in a real browser at home, 4 Dec)

**W4-2, confirmed.** The Fix G8 spec section 5 told Gian to change `SNIPPET_LIMIT` from 500 to 2000 at
work until G8 arrived. Discovery rounds saved in that period hold hits with snippets up to 2,000
characters. G8 arrived, the edit was undone (correctly), and now the reader refuses those saved rows:
`SearchHit.model_validate` fails, `_draw_page` only catches `UnderstandError` and `DatabaseBusyError`,
so the page callback crashes with a 500. The G8 spec never asked "what happens to rows saved during
the workaround". Our miss, not Gian's.

**Why it looks like a hang.** G5 N6 shows "Opening..." in the browser the moment the address
changes, and only the server's page draw replaces it. When the draw crashes, nothing replaces it,
forever, with no message. Reproduced at home: a draw error on `?request=` leaves "Opening..." on screen.

**W4-1, not reproduced at home.** The G9 tests pass (9 of 9, re-run 4 Dec), and 13 more click orders
tried on 4 Dec also pass: Home → Start; Start → Home → Start; Home → Admin → (Coding standards, Project
charter, Overview, Build and test) → Developer Assistant → Start; request → Admin → Coding standards →
Developer Assistant → Start; after a crashed request page → Home → Start; a slow server (0.5 s and 2 s
per draw) with fast clicks. The likely amplifier is the same as W4-2: any server error or anything that
lands on an old request shows "Opening..." forever. P3 makes the next occurrence visible (message plus
a log line), so the exact cause can be found from one photo.

**Test gap behind both.** Every test runs on an empty or made-up database in today's data shapes.
No test opens records saved by an older version of the app, which is exactly what the work laptop has.

## Part R. Regression safety net (built first)

| # | Piece |
|---|---|
| R1 | **Old-data pack.** A test fixture builds a temporary database (never committed: house rule, no `*.db` in git) from `tests/da_old_shapes.py`, made-up content only: at least one request at every status, saved in every older shape we know of: Discover hits with 501 and 2,000-character snippets (W4-2), Approach plans with plain string options (G7 L7), records before G9's exceptions, Admin rulebook versions before and after Upgrade H. Rows are written with plain SQL in the old shapes, not through today's models (so today's limits cannot clean them up). A comment per row names the shape and the fix it came from |
| R2 | **Every page opens.** One test opens every request in the pack (`?request=`), Home, Inbox, every Admin tab and the capability map, and asserts: no server error, no "Opening..." left after 5 s, the request ID shows |
| R3 | **Click paths.** Playwright tests on the pack: the W4-1 orders listed in section 1, plus Home → old request → Admin → Developer Assistant → Start, and Inbox → old request |
| R4 | **Gate.** R2 and R3 run in CI on every PR. The chief does not merge a PR with a failing regression test, and a regression test may not be marked xfail or parked without a needs-gian issue |
| R5 | **Spec rule from now on.** Every fix spec gets two lines: "Screens and flows this touches" and "Saved data from older versions: what still reads it". Any change to a data limit or shape adds a row to the old-data pack in the same PR. Any work-laptop workaround in a spec says how saved data is handled when it is undone. Add this rule to `.claude/agents/spec-writer.md` and to the chief's merge check |

## Part P. Pages never hang

| # | Piece |
|---|---|
| P1 | **Old rows read.** `_to_result` reads saved hits forgivingly: a snippet over 500 is cut at a word with "…" (reuse `_cut_for_hit`); every other shape problem in one hit drops that hit, logs the request ID and the field (never the text), and the Discovery tab shows one amber line "1 saved search result could not be read and was left out". Same forgiving read for findings. Nothing is rewritten in the database |
| P2 | **Any draw error shows a message.** `show_page` catches every exception: logs the full traceback with a short error code (for example `DA-E-7F3A`), and draws the message page: "This page could not be drawn (DA-E-7F3A). Your work is saved. Send this code and the terminal lines to the Developer Assistant team." with a Home button. Never a blank or "Opening..." page |
| P3 | **Watchdog.** If "Opening..." is still on screen after 15 s, the browser replaces it with "Still opening. The server has not answered. Press F5 to try again." and logs one console line. This turns W4-1 from silent into a message plus a log line |
| P4 | **W4-1 cause.** The builder tries the R3 click paths on the old-data pack; if one fails, fix it here. If none fails, P2 and P3 are the fix for now and W4-1 stays open until the next work photo |

## Part V. Version summary and PDF (W4-3)

| # | Piece |
|---|---|
| V1 | **Version details shows a summary, not the diff.** One line per area: "Coding standards: 2 rules added, 1 changed (CV-PY-014 line length)", "Brand: 1 colour changed", up to 8 lines, then "and N more". Plus who, when, the change note, requests pinned and the impact report button (as today) |
| V2 | **Download summary (PDF).** Built with the standard library like the test report and the impact report (reuse `da_rule_impact_pdf` page helpers). Page 1: the V1 summary, who, when, note, requests pinned. Page 2 onward: the full before/after detail per area (today's +/− lines). Downloads straight away, no new tab. File name `rulebook-v<N>-summary.pdf` |
| V3 | The full +/− list leaves the screen. It lives in the PDF only |

## Part U. Whole-version undo only (W4-4)

| # | Piece |
|---|---|
| U1 | Remove the "Undo a change" list, its confirm and the `HIST_UNDO`/`HIST_UNDO_OK` ids from the History tab. `da_rule_undo.undo_item` is no longer reachable from any screen; delete it and its tests |
| U2 | **Undo vN (latest version only).** On the active version: "Undo v<N> (go back to v<N-1>)". It is the same as Restore v<N-1>: saves a new version equal to v<N-1>, same confirm with open-request lines, same audit (`restore`, plus `undo_of: N`) |
| U3 | Older versions keep "Restore v<X>" as today. No undo of an older version while keeping later ones (that would mix versions) |
| U4 | Old audit rows from per-change undos still show in the timeline as "Undone item (older feature)" |

## 2. Edge rules

No new library, no new table. Never log snippet or AI reply text. Fake AI at home only. Never touch
`main`. Labels from constants; AF-2 label scan passes.

## 3. Acceptance (Given / When / Then)

| ID | Given / When / Then |
|---|---|
| G12-1 | Given the old-data pack, when every request page opens, then none errors and none shows "Opening..." after 5 s |
| G12-2 | Given a saved hit with a 2,000-character snippet, when its request opens, then the Discovery tab shows the hit cut at 500 with "…" |
| G12-3 | Given a hit with a missing `kind`, then the page opens, that hit is left out, and the amber line shows |
| G12-4 | Given `_draw_page` raises, then the message page shows an error code and the log holds the traceback with the same code |
| G12-5 | Given the server never answers, then after 15 s the "Still opening" line replaces "Opening..." |
| G12-6 | Given every R3 click path, then Start a change request shows the Understand page |
| G12-7 | Given version v7 changed 3 areas, then Version details shows 3 summary lines and no +/− lines |
| G12-8 | Given Download summary, then a PDF downloads with the summary on page 1 and the detail after |
| G12-9 | Given the History tab, then no per-change Undo button exists anywhere |
| G12-10 | Given v7 active, when Undo v7 is confirmed, then v8 is saved equal to v6 and the audit says `undo_of: 7` |

## 4. Work workaround until G12 arrives (test only, undo after)

`src\pydantic_classes\da_discovery_models.py` line 15: `SNIPPET_LIMIT = 500` to `SNIPPET_LIMIT = 2000`,
save, restart. Old requests open again. Side effect: new searches send up to 2,000 characters per hit
to the AI (slower answers). Undo when G12 is merged; G12's forgiving reader makes it unnecessary.
