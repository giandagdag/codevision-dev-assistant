# Fix G12 plan (spec `specs/fix-g-12.md` v1.1)

Branch `phase-g-fix-12`, cut from `origin/auto/phases-7-10` at 5d6d4fb. Commit subjects "G12 step N".
Part R (regression net) goes first, so P, V, U and Q are checked by it. Runs of at most 3 steps.
Tests never call a real AI; the `fake` provider only. No new library, no new table.

Screens and flows this touches: every request page (`?request=`), Home, Inbox, Admin tabs (History,
Version details), the capability map, Understand chat (Part Q), Build (Q11).
Saved data from older versions: what still reads it: see the old-data pack (R1) and P1.

## Steps

| # | Step | Proof |
|---|---|---|
| 0 | **Current phase.** Update "Current phase" in CLAUDE.md to Fix G12 (spec, plan, branch `phase-g-fix-12`, PR into `auto/phases-7-10`), CI-1 marked merged (PR #128); file stays under 6,000 bytes | size test passes |
| 1 | **R1 old-data pack, first shapes.** Every old-shape row goes in by plain `INSERT` with a comment naming the shape and the fix (only the base request uses today's API). Steps 1 and 2 are committed and pushed together, so CI never sees the deliberate red test. `tests/da_old_shapes.py` builds, with plain SQL, a request opened through the normal API (so the base rows are valid) plus extra saved Discover rounds written by `INSERT`: a hit with a 501-char snippet and one with a 2,000-char snippet (W4-2, G8 workaround), a hit with no `kind`, and a finding in an odd shape. Fixture `old_data_pack` in `tests/conftest.py`-style helper in the same module. First test shows today's code fails on the pack (documents W4-2) | pytest: new test fails first, then passes after step 2 |
| 2 | **P1 forgiving reader.** `db_tbl_da_discovery._to_result` cuts a snippet over 500 with `_cut_for_hit` (moved to a `src/pydantic_classes/da_discovery_models.py` next to `SNIPPET_LIMIT`, to avoid a layer crossing; `da_search_index` imports it from there), drops any hit or finding that still fails validation, logs request ID and field name (never text), and records the count of dropped items on the result (`left_out`). Discovery tab shows one amber line "1 saved search result could not be read and was left out". Nothing is written back | G12-2, G12-3 tests on the pack |
| 3 | **P2 error message page.** `show_page` catches every exception except `PreventUpdate`, logs the traceback with a short code `DA-E-xxxx` (4 hex), and draws the message page with the code, "Your work is saved...", and a Home button | G12-4 test: patched `_draw_page` raises; page text and log hold the same code |
| 4 | **P3 watchdog.** The "Opening..." client script starts a 15 s timer; if still showing, replaces it with "Still opening. The server has not answered. Press F5 to try again." and `console.warn`s once | G12-5 Playwright test with a slow route |
| 5 | **R1 rest + R2 every page opens.** Pack gains: requests at every status, plain-string Approach options (G7 L7), records before G9 exceptions, rulebook versions before and after Upgrade H, plus the Q12 rows once Q exists. R2 opens each request, Home, Inbox, every Admin tab, the map: no server error, no "Opening..." after 5 s, request ID shows | G12-1 |
| 6 | **R3 click paths** (Playwright, on the pack): the W4-1 orders in spec section 1, Home to old request to Admin to Developer Assistant to Start, Inbox to old request. P4: fix any that fail | G12-6 |
| 7 | **R4/R5 gate and spec rule.** Add the two-spec-lines rule to `.claude/agents/spec-writer.md`, and to `.claude/agents/chief.md` merge check both the R5 rule and R4 (no merge with a failing regression test; no xfail or parking without a needs-gian issue), naming the R2/R3 test files. Check the `.github` workflow runs them; note the PR body records "W4-1 stays open" if no click path failed (P4) | text checks |
| 8 | **V1 summary.** New `da_` module built on `da_admin_diff.diff_rulebooks` and `areas_touched`: one line per area, up to 8 then "and N more". New labels come from constants; label scan passes. Version details shows summary plus who, when, note, pinned requests, impact button; the +/- list leaves the screen (V3) | G12-7 |
| 9 | **V2 PDF.** Download summary built with `da_rule_impact_pdf` helpers; page 1 summary, then detail from `plain_diff_lines`. File `rulebook-v<N>-summary.pdf`; downloads straight away, no new tab | G12-8 |
| 10 | **U1 to U4 undo.** Remove "Undo a change" list, `HIST_UNDO`/`HIST_UNDO_OK`, `da_rule_undo.undo_item` and its tests; `KIND_UNDONE` (and `changed_items` if still used) stay, and the imports in `tests/test_da_h_label_scan.py` are adjusted. "Undo v<N>" on the active version = Restore v<N-1> with audit `undo_of: N`. Old audit rows show "Undone item (older feature)" | G12-9, G12-10 |
| 11 | **Q5 + Q6 + Q7 plain code**: duplicate criteria check; answered-gap memory by extending `keep_real_gaps` in `da_rule_conflicts.py` (not a second filter), kept on the session; contradiction and either/or conflicts (" or return " / " or raise " in code, no AI) | Q-3, Q-4 (plain-code part; session part in 14a), Q-5 |
| 12 | **Q8 + Q9 + Q10**: purpose question only for file/document outputs, carries its reason text, old answered requests keep their answer; conflict `evidence` field (default empty, so saved conflicts still read), kept only when quote is in the request and shares a key word, dropped count in the log, prompt sentence added; seed charter line and `docs/` work note. Test per item | Q-6, Q-7 |
| 13 | **Q11 test writing**: strip `src.` import prefix for tests and for Build's code files, exact import line per contract file in prompt and retry note, reason shown once, prompt line "one method per case even when two cases read the same", identical criteria still build. Test per item | Q-8 |
| 14a | **Q1/Q2 session and answers model**: open questions list, one answer per question, options per kind (recommended first, own answer last; senior exception and Not needed need a reason of 10+ characters; purpose recommends via `consumer_from_text`), answered gaps kept on the session. Q12 rows added to the pack (identical criteria, either/or, purpose answer, old button-style session) | unit tests |
| 14b | **Q1 popup layout**: `dmc.Modal`, "Question N of M", Next/Back, change before the end; labels from constants, label scan passes | render tests, Q-1 |
| 14c | **Q3/Q4 callbacks**: one "Your answers:" message, answers applied in one go, rule check once, Send disabled with hint, reopen button, Get help stays, numbered buttons removed | Q-1, Q-2 |
| 15 | Full pytest, ruff, smoke check; code review (max 3 rounds); PR into `auto/phases-7-10` | evidence pasted |

PARKED step 7: the safety hook refuses edits under `.claude/` (and `ops/`), so the builder cannot add the R5 rule to `.claude/agents/spec-writer.md` or the R4/R5 merge check to `.claude/agents/chief.md`. Tried: Edit on both files, both refused. The CI workflow already runs R2 and R3 (plain `pytest`). Text to add is in `ops/state/worker_note.md`. Severity Medium (process rule, not a bug). W4-1 stays open: no R3 click path failed (step 6).

Step 10 note: the safety hook refuses file deletes, so `src/agents/da_rule_undo.py` and `tests/test_da_rule_undo.py` are left in place. No screen or callback imports the module any more (dead code). Gian can delete both files by hand. Severity Low.

Step 14c note: the popup asks conflicts and gaps at the correction step. Open decisions (including the purpose question) keep their existing choice buttons at the decision step, because each decision needs its own AI call to update the Summary; Send is disabled only while popup questions are open. The old numbered handlers (`_rule_button`, `ask_for_exception`, `gap_not_needed`) stay in the engine for old windows and tests; their buttons are no longer drawn. Severity Medium (Q-1 names decisions in the popup).

Unclear points are asked, not assumed. If step 14 is too big it continues on the same branch (SO-3).
