# Fix G27: Tester findings follow the rule's severity, and a worse last round is not the one kept

Updated 16 Dec 2026: brought up to the fix spec rules 1 to 6 (`claude/spec-rules.md`): impact
lists, builder check line after each list, old-data section (both sections were already required
by G12 R5 and were missing), protected-folders line. No piece, step, test or acceptance line
changed.

Version 1.0 APPROVED, 15 Dec 2026 18:20 SGT (Gian's standing order 15:23: "Queue all the fixes
properly"; finding sent 18:16). Queued after G26. Source: `claude/work-test-2026-12-15-findings.md`
(W15-19, W15-20).

Branch `phase-g-fix-27`, cut from the newest `origin/auto/phases-7-10` after G26 is merged.
Builder: commit this spec as `specs/fix-g-27.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G27 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net
must stay green).

## Screens and flows this touches

**Tests tab**

| Item | Mark |
|---|---|
| Severity on each finding | changes (value only): capped at the rule's severity (S1) |
| Counts of Must fix, Should fix, FYI | changes (value only, S1) |
| Accept, Dispute, Edit, Withdraw, Send N disputes | stays |
| Label banner and reason line | changes (value only): can become Ready for your review; shows the round written (S1, S3) |
| Line naming the later, worse round | new (S3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Build tab**

| Item | Mark |
|---|---|
| This build box and the files-written list | changes: shows the best round when it was written instead of the last (S3) |
| Line naming the later, worse round | new (S3) |
| State buttons (Re-scan, Fix my edit, My edit is right, Ready for handoff, Run tests on my changes, Discard my changes, Get help) | stays; which state shows follows the written round's findings, as today's G17 rules |
| Restore an earlier version and its picker | stays: still lists every tested round |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Chat**

| Item | Mark |
|---|---|
| Line "Round 3 made it worse ... I wrote round 2's code instead ..." | new (S3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**PDF test report**

| Item | Mark |
|---|---|
| Label, results and findings | changes (value only): the round written, capped severities |
| Everything else | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Saved values**

| Item | Mark |
|---|---|
| Finding severity saved with each finding | changes: the capped value is saved; audit `tester_severity_capped` (S1, S4) |
| Request's pinned rulebook version | stays (read for the cap) |
| Files in the developer's folder at the end of the budget | changes: the best round's files (S3) |
| Audit `best_round_written` | new (S4) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Protected folders:** no step changes `ops/` or `.claude/`.

## Saved data from older versions: what still reads it

- Findings saved before G27 keep the severity they were saved with. They are not capped again
  when drawn. A new build, or Run tests on my changes (G17 C2), applies the cap.
- Requests that ended before G27 show the round that was written then.
- Old-data pack (G12 R1) gains a row with a pre-G27 Must fix that cites a rule now set to FYI.

## What Gian saw

**CVDA-2026-0026 (passed):** 4 findings on `print('INVALID INPUT')`, citing CV-PY-001, all **FYI**
with "Required by AC-4". Ready for review, handed off.

**CVDA-2026-0028 CLI divisibility by 5 (not passing):**
- Round 1: 6 of 10. T-7 to T-10 "SystemExit: 1 (raised, not printed)".
- Round 2: **10 of 10 passed**. Tester: **4 Must fix**, all CV-PY-001, on the code's own internal
  messages: `raise ValueError("Input contains non-integer characters")`, "Input is not a valid
  integer", "Input is out of range", "Input must be an integer".
- Round 3 (fixing the 4 Must fix): **6 of 10** again, same SystemExit failures. Rounds used up,
  Not passing, and **round 3's worse code was written to the folder**.
- Gian has CV-PY-001 set to FYI in Admin at work (said 15 Dec 15:23). The seed says `should_fix`.

## Why the two requests differ (code read 15 Dec at `phase-g-fix-21`)

- `da_tester_review.split_findings` takes the **AI's own severity**. It only lowers it to FYI when
  the flagged line holds text a criterion requires word for word (`required_by`, B1 guard), an
  exception allows it (`allowed_by`), or the developer kept it (`kept_by`, G10 A7).
- 0026: `'INVALID INPUT'` is required by AC-4, so the guard made all 4 FYI.
- 0028: the flagged texts are the code's own `ValueError` messages, which no criterion names, so no
  guard applies and the AI's Must fix stands. **The rule's severity in the rulebook is never read
  for Tester findings.** G13 L5 (severity decides blocking) covered Understand only.
- Nothing keeps the best round: the last round's code is written even when an earlier round was better.

## What we build

| # | Piece |
|---|---|
| S1 | **The rule's severity is the ceiling.** In `split_findings`, after the existing guards, a finding that cites a rulebook rule (judgement or UI convention) gets `min(AI severity, the rule's severity in the request's pinned rulebook version)`, with order fyi < should_fix < must_fix. Message unchanged. A finding that cites no rulebook rule (criteria, decisions, file plan, zones) keeps today's behaviour. A rule missing from the rulebook: today's behaviour |
| S2 | **Prompt line (Tester):** the rule list it gets shows each rule's severity, and "Never give a finding a higher severity than its rule." Plain code (S1) still decides |
| S3 | **Keep the best round.** When the round budget ends Not passing and an earlier round was better, the files written to the folder are the best round's. Better = more requirement tests passed; on a tie, fewer open Must fix. The chat says: "Round 3 made it worse (6 of 10 passed). I wrote round 2's code instead (10 of 10 passed, 4 Must fix)." The Build tab, Tests tab, label and report show the round that was written, with one line naming the later, worse round. Restore an earlier version (G17) still lists every tested round |
| S4 | **Audit.** `tester_severity_capped` (finding ID, rule ID, from, to) and `best_round_written` (round written, last round) |

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G27-1 | Given CV-PY-001 set to FYI and a fake Tester Must fix citing CV-PY-001 on a `raise ValueError("...")` line, the finding is FYI and the build is Ready for your review |
| G27-2 | Given CV-PY-001 at should_fix, the same finding is Should fix |
| G27-3 | Given a fake Must fix citing AC-2 (no rulebook rule), it stays Must fix |
| G27-4 | Given rounds with 6, 10 and 6 of 10 passing and the budget used, the folder holds round 2's code, the chat shows the S3 line, and the label and report show round 2 |
| G27-5 | Given rounds 6, 8, 10 of 10, round 3 is written as today (no S3 line) |
| G27-6 | Full pytest green; B1 guard tests and G10 A7 tests green; G12 safety net green |

## Work-test lines for Gian (after merge)

1. With CV-PY-001 at FYI, a build whose only findings cite CV-PY-001 is Ready for your review.
2. A build whose last round is worse than an earlier one writes the better round and says so.
