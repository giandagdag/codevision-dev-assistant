# Fix G23: Understand catches contradicting criteria, one revision per edit

Version 1.0 APPROVED, 15 Dec 2026 15:23 SGT (Gian: "Ok go ahead ... Queue all the fixes properly
please."; written 15:16 from his "go ahead with the fix proposal", plus the Understand contradiction
from the "Dec 15 Status" chat). Queued after G22; G24 follows it. Source:
`claude/work-test-2026-12-15-findings.md` (W15-x).

Branch `phase-g-fix-23`, cut from the newest `origin/auto/phases-7-10` after G22 is merged.
Builder: commit this spec as `specs/fix-g-23.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G23 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net
must stay green). **Build order: Part 1, 2, 3, 4.**

## Screens and flows this touches (G12 R5 rule)

Understand (contradiction check, gap questions, question card), Approach (design decision check),
Build & Test (My edit is right, revision chat, status badge), escalation count.

## Saved data from older versions

- Requests already past Understand are not re-checked (G9 U9 unchanged). Part 1 applies to new
  requests and to any record re-opened by a revision (v2 and later).
- A revision saved before G23 with one criterion in its proposal still opens and confirms as today.
- Old-data pack (G12 R1) gains one row for each of the two lines above.

## Part 1. Understand catches contradicting criteria (W15-1, W15-6)

| # | Piece |
|---|---|
| U1 | **Results must come from the Output list (plain code).** When the Output field lists exact values in quotes (e.g. 'ELIGIBLE', 'NOT ELIGIBLE', 'INVALID INPUT'), every criterion whose Then prints or returns a quoted value must use one of them. Otherwise it is a `CONSISTENCY` conflict that blocks Confirm. Question card: "AC-11 expects 'Invalid input: age is required.', which is not one of the outputs in Inputs and outputs." Options: **Use 'INVALID INPUT'** (Recommended when the criterion is a negative scenario and that value is in the list), **Add it to the outputs**, My own answer. When the Output field has no quoted values, U1 does nothing |
| U2 | **Same kind of bad input, same result (AI, inside the G9 rule check).** The rule check prompt adds: "Group the negative criteria by kind of bad input: missing, empty or None; wrong type; decimal where a whole number is needed; below range; above range. Also read the summary, functional flow and design decisions. If two criteria in the same group expect different results, or a criterion disagrees with a statement that covers all of them (e.g. 'Print INVALID INPUT if input is invalid'), report it with `\"rule\": \"LOGIC\"`." Uses the G13 L3 LOGIC kind (blocks Confirm). One question names both criteria: "AC-10 (missing) and AC-11 (None) are the same kind of bad input but expect different results. Which is right?" Options: each result, My own answer |
| U3 | **Find out why the G12/G13 compare stayed quiet.** G13 L1 compares numbers as numbers (`10.0` = `10`), so AC-12 (18.0) and AC-1 (18) may read as the same Given with different results. It did not fire. Builder: find the cause and write it in the plan **before** changing code (likely the compare includes the When part, which is worded differently in AC-11/12). Fix only what is needed so U1 and U2 see AC-11/12; do not change L1's number rule |
| U4 | **A limit needs a number (gap question).** When the summary, inputs and outputs or a criterion mention a limit without a number ("too short", "too long", "minimum", "maximum", "at least", "at most", "limit", "range"), Understand asks one gap question: "What are the minimum and maximum lengths?" (wording follows the word found). Plain-code word list plus the AI gap check. A number anywhere in the same sentence satisfies it |
| U5 | **Approach decisions must agree with confirmed criteria.** When a design decision covers results ("for all failures", "always print") and an accepted criterion expects a different result, Approach shows a LOGIC conflict and **Accept approach is blocked**: "Decision DD-2 says every failure prints INVALID USERNAME, but AC-2 expects 'Username is too short.'" Options: **Change the criterion** (starts a revision, v2, with AC-2 pre-filled) or **Change the decision** |

Decisions (Gian, 18 Dec):
- **Approved by Gian on #175 (Option B), U5 and old data:** the U5 check (`decision_conflicts` at Accept approach, and the sentence in the proposal text) is skipped for requests that reached Approach before G23 merged. The marker is the saved date of the approach version (`created_at`); a version saved before 19 Dec 2026 (`G23_LIVE_FROM` in `da_approach_checks.py`) or with no date is not checked. New requests are checked as before.
- **Chosen by Gian 18 Dec (#164, Option B), U5:** "Change the criterion" goes back to Understand with AC-2 shown for editing. Accept approach stays blocked until the decision and the criterion match. No v2 number is made (this replaces "starts a revision, v2" in U5 and G23-6).
- **Chosen by Gian 18 Dec (#165, Option A), E1:** a build whose tests were all "Could not test" OR whose test file failed to load (any error type) does not count toward escalation. Sandbox errors stay counted (parked G23-a).

## Part 2. One revision per edit (W15-2, W15-3, W15-4)

| # | Piece |
|---|---|
| R1 | **"My edit is right" covers every test the edit broke.** The proposal lists one before/after block per broken criterion (here AC-11 and AC-12) in one v2, with one Confirm v2 |
| R2 | **A typed correction may change any criterion.** Inside a revision, a correction can edit criteria in the proposal, edit other existing criteria, or add new ones. All of them show in the same v2 before/after list (G8 FX-5/FX-6 display) |
| R3 | **The correction reader only writes allowed fields:** criteria, summary, inputs and outputs, scope, functional flow. It never writes `rule_notes` or any internal field. Text that starts "Change AC-n to:" is always read as a criterion edit by plain code, before any AI call |
| R4 | **No dead end, no field names.** When a correction cannot be understood, the chat says: "I could not tell what to change. You can change criteria, the summary, or inputs and outputs here. Example: Change AC-12 to: Given input is 18.0, ... then print 'INVALID INPUT'." Text input **stays open**. Try again shows only when the last attempt failed for a technical reason (AI timeout or error). No internal field name is ever shown on screen (search test over chat messages) |

## Part 3. Status badge (W15-5)

| # | Piece |
|---|---|
| S1 | "NO CODE IS WRITTEN YET" shows only until the first build writes files. After that it is hidden. Text comes from one constant |

## Part 4. Escalation counts only builds that ran tests (W15-7)

| # | Piece |
|---|---|
| E1 | A build that ends before any test ran (our crash, SystemExit, import error in a test file, sandbox error) does **not** count toward escalation. Reuse G21's **Could not test** result (G21 A1): a build whose results are all Could not test is this case; do not add a second way to detect it. The chat says: "This build stopped before the tests ran, so it does not count toward escalation." |
| E2 | Builds where tests ran and failed count as today. The escalation threshold is unchanged |

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G23-1 | Given Output 'ELIGIBLE', 'NOT ELIGIBLE' or 'INVALID INPUT' and AC-11 expecting 'Invalid input: age is required.', when the rule check runs, then a CONSISTENCY conflict names AC-11 and Confirm is blocked |
| G23-2 | Given the same record with Output written without quotes, U1 adds no conflict |
| G23-3 | Given AC-10 (missing -> INVALID INPUT) and AC-11 (None -> a different message), when the fake rule check returns LOGIC, then one question names both criteria and Confirm is blocked until answered |
| G23-4 | Given the plan, it states the cause found for U3 before any code change for U3 |
| G23-5 | Given a summary "reject usernames that are too short" with no number, Understand asks for the minimum and maximum; given "at least 7 characters", it does not |
| G23-6 | Given accepted AC-2 'Username is too short.' and decision "Print INVALID USERNAME for all failures", Accept approach is blocked; "Change the criterion" opens a v2 revision with AC-2 |
| G23-7 | Given a developer edit that breaks T-11 and T-12, "My edit is right" proposes one v2 with AC-11 and AC-12 |
| G23-8 | Given a revision proposing AC-11, when he types "Change AC-11 to: ... Change AC-12 to: ...", the v2 list shows both changes and nothing mentions `rule_notes` |
| G23-9 | Given a correction the reader cannot understand, the chat shows the R4 words, the text box is enabled and Try again is not shown |
| G23-10 | Given a request whose first build wrote files, the "NO CODE IS WRITTEN YET" badge is not drawn |
| G23-11 | Given a build that raised SystemExit before tests ran, then a build with real test failures, the request is **not** escalated; a third real failure follows today's rule |
| G23-12 | Old-data pack rows pass; full pytest green; G12 safety net green |

## Builder: check and report only (no change in G23)

- W15-9: both CVDA-2026-0024 reports show "Against the code" 0/0/0 and an empty Tester's checks
  table. Say whether that is expected for this request.

## Parked

- Stop repair rounds early when the failing criterion is flagged by U1/U2 (W15-8). Part 1 should make
  this rare.

## Work-test lines for Gian (after merge)

1. New request with Output 'ELIGIBLE', 'NOT ELIGIBLE' or 'INVALID INPUT' and one criterion expecting a
   long error message: Understand stops and asks before Confirm.
2. Missing vs None with different results: one question names both.
3. Edit the code so two tests break, press My edit is right: one v2 lists both criteria.
4. Type "Change AC-12 to: ..." inside a revision: it is accepted, no field names on screen.
