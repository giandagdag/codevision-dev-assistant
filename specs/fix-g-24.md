# Fix G24: the revision checkpoint after "My edit is right"

Updated 16 Dec 2026: brought up to the fix spec rules 1 to 6 (`claude/spec-rules.md`): impact
lists, builder check line after each list, protected-folders line. No piece, step, test or
acceptance line changed.

Version 1.0 APPROVED, 15 Dec 2026 15:23 SGT (Gian: "Ok go ahead ... Queue all the fixes properly
please."). Queued after G23. Source: `claude/work-test-2026-12-15-findings.md` (W15-10 to W15-15).
Kept apart from G23 so each change stays small (G13/G14 pattern).

Branch `phase-g-fix-24`, cut from the newest `origin/auto/phases-7-10` after G23 is merged.
Builder: commit this spec as `specs/fix-g-24.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G24 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net
must stay green). Builds on G23 Part 2 (R1 to R4): do not undo them.

## Screens and flows this touches

**Build & Test, panel after the developer's own edits failed (G17 C-S1b)**

| Item | Mark |
|---|---|
| Re-scan | stays |
| Fix my edit | stays |
| My edit is right, the requirement was wrong | changes: the After comes from the test's Actual value (V1) |
| Restore an earlier version | stays |
| Get help | stays |
| The one line under the buttons | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Revision proposal (chat and Summary tab at the checkpoint)**

| Item | Mark |
|---|---|
| Before/after block per broken criterion (G23 R1) | changes: After value from the test (V1) |
| Chat line explaining the change | changes: fixed text, no AI reason, no rule ID (V1) |
| Draft v(N+1) list with New, Changed, Removed tags | stays |
| Confirm v2 button | changes: greyed while the check runs or a blocking question is open; a second confirm of the same version is ignored (V5) |
| Line "Answer the questions above first." | new (V5) |
| Typed correction box (G23 R2 to R4) | stays |
| Try again | stays (G23 R4 rule) |
| Red line asking to reload the page | goes (V4) |
| Line "The screen was out of date. Here is the latest." | new (V4) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Question card for revision conflicts and gaps**

| Item | Mark |
|---|---|
| Question N of M, Recommended first, own answer last | changes: now used for revision questions on every path, also after F5 (V6) |
| Numbered button rows ("Change it myself 1" ... "Not needed 5") | goes (V6) |
| One-paragraph list of conflicts and gaps | goes (V6) |
| Gap questions about unchanged criteria | goes (V3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Summary tab**

| Item | Mark |
|---|---|
| Rule notes | changes: Should fix and FYI conflicts from Confirm v2 are listed here (V2) |
| Status badge "NO CODE IS WRITTEN YET" | stays (owned by G23 S1) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Saved values**

| Item | Mark |
|---|---|
| Revision record version number (used by the stale-save guard) | stays |
| Criteria text saved in v2 | changes: After value from the test (V1) |
| Open conflicts saved in the old button form | stays (read into the question card) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Protected folders:** no step changes `ops/` or `.claude/`.

## Saved data from older versions: what still reads it

- A revision saved before G24 with open conflicts in the old button form opens and shows them in
  the question card (same rule as G12 Q12).
- Old-data pack (G12 R1) gains that row.

## What Gian saw (CVDA-2026-0024, 15:16 to 15:20)

1. Cancel, then My edit is right for T-11. The proposal's **After** kept the old message
   ("then The module prints 'Invalid input: age is required.'"), only reworded. His edit prints
   `INVALID INPUT`. At 14:55 the same button gave the right After. The chat also said AC-11 "conflicts
   with the rulebook's constraint for plain error messages", which is not why he pressed the button.
2. Confirm v2: a red line said the change conflicts with CV-PY-001. That rule is FYI.
3. Confirm v2 again: a red line asked him to reload the page.
4. After F5: one long paragraph with 2 rule conflicts and 3 gaps, and **16 numbered buttons**
   (Use the suggested wording 1, Change it myself 1, Ask for an exception 1, ... Not needed 5),
   plus Confirm v2 still enabled. Gap 3 asks whether 18.5 is rejected, which AC-9 already answers.
   The badge still says "NO CODE IS WRITTEN YET" (G23 S1).

## What we build

| # | Piece |
|---|---|
| V1 | **The After comes from the test result, by plain code (W15-10).** For each broken criterion, My edit is right builds After = the criterion with its expected value replaced by the **Actual** value from the failed test (here `'INVALID INPUT'`). No AI call writes the After. The chat line is fixed text: "Your edit changes what AC-11 expects: before '<old>', after '<actual>'." The AI may not add a reason |
| V2 | **Severity decides blocking here too (W15-11).** The rule check that runs on Confirm v2 uses G13 L5: only **Must fix** rules block. Should fix and FYI conflicts go to "Rule notes" on the Summary tab, are never a question and never red. CHARTER, LIB, ZONE, CONSISTENCY and LOGIC keep blocking |
| V3 | **A revision only checks what changed (W15-14).** On Confirm v2 the rule and gap checks run on the changed criteria and on any criterion or summary line they contradict (G23 U1, U2). Gap questions about unchanged parts are not asked; a gap already answered by an existing criterion is dropped (G12 Q3 compare, using G13 L1 numbers). Requests past Understand are still not re-checked in full (G9 U9) |
| V4 | **Never ask the developer to reload (W15-12).** First, find the cause and write it in the plan before changing code (likely: the first Confirm v2 saved the conflicts and moved the record's version, the screen did not redraw, and the second click sent the old version, so the stale-save guard refused it). Then: when the server's copy is newer than the screen, the screen redraws itself from the server and the chat says "The screen was out of date. Here is the latest." No red reload line anywhere (search test over the words) |
| V5 | **No double submit (W15-12, W15-15).** Confirm v2 is greyed while the check runs and while any blocking question is open, with the line "Answer the questions above first." The server also refuses a second confirm for the same version (no change, no error shown) |
| V6 | **The question card everywhere, also after a reload (W15-13).** Conflicts and gaps from a revision use the G12/G16 question card: one question at a time, Recommended first, own answer last. The old numbered button rows and the one-paragraph list are not drawn on any path, including a session restored by F5. Actions stay buttons (H13-1 rule) |

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G24-1 | Given T-11 failed with Actual 'INVALID INPUT' after his edit, when he presses My edit is right, the After for AC-11 says 'INVALID INPUT' and the fake AI is not called for it |
| G24-2 | Given the chat line for V1, it matches the fixed text and holds no rule ID |
| G24-3 | Given an FYI rule conflict on Confirm v2, it shows under Rule notes, not as a question, not in red, and v2 confirms |
| G24-4 | Given a Must fix rule conflict on Confirm v2, it is a question and Confirm v2 is greyed until answered |
| G24-5 | Given a revision that changes only AC-11, the fake gap check's gaps about other parts are not asked; a gap about 18.5 is dropped because AC-9 covers it |
| G24-6 | The plan states the V4 cause before any V4 code change |
| G24-7 | Given the screen holds an older version than the server, pressing Confirm v2 redraws the latest state with the V4 line; no screen text asks to reload |
| G24-8 | Two quick Confirm v2 clicks give one confirm and no error (Playwright; skipped with no browser) |
| G24-9 | Given a revision with 2 conflicts and 3 gaps, after a page reload the question card shows question 1 of N; no numbered button like "Change it myself 2" exists in the page (Playwright) |
| G24-10 | Old-data pack row passes; full pytest green; G12 safety net green |

## Work-test lines for Gian (after merge)

1. Edit the code so T-11 fails, press My edit is right: After shows your value, no rule talk.
2. Confirm v2 with only FYI conflicts: it confirms, notes appear on the Summary tab.
3. Press F5 during a revision with questions: you see the question card, not a wall of buttons.
