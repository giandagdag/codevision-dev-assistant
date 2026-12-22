# Fix G26: code tests ("Against the code") missing, and never silent

Updated 16 Dec 2026: brought up to the fix spec rules 1 to 6 (`claude/spec-rules.md`): impact
lists, builder check line after each list, old-data section, protected-folders line. No piece,
step, test or acceptance line changed.

Version 1.0 APPROVED, 15 Dec 2026 17:25 SGT (Gian: "Ok make sure all of these are queued. Another
finding."). Queued after G25. Source: `claude/work-test-2026-12-15-findings.md` (W15-9 corrected,
W15-17, W15-18).

Branch `phase-g-fix-26`, cut from the newest `origin/auto/phases-7-10` after G25 is merged.
Builder: commit this spec as `specs/fix-g-26.md` first. Plan with `## Steps`, plan review, build
with tests, code review, full pytest, ruff, smoke check. Commit subjects "G26 step N". PR into
`auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Stage files
by name, never `git add -A`. No existing working function may break (G12 regression safety net,
D1 report tests must stay green).

## Screens and flows this touches

**Tests tab**

| Item | Mark |
|---|---|
| Label banner and its reason line | stays |
| Counts "Against the requirement" | stays |
| Counts "Against the code" | changes: shows the B3 sentence when no code tests were written, or the "run only after" sentence when skipped |
| Code test rows (C-n) | changes: rows when written; the empty table is not drawn (B3) |
| Tester checks table, result word | changes (value only): "Passed, N FYI" when every finding is FYI (B4) |
| Findings table, Accept, Dispute, Edit, Withdraw, Send N disputes | stays |
| See the findings | stays |
| Download report (PDF) button | stays (content changes below) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**PDF test report**

| Item | Mark |
|---|---|
| Header block, label and reason line | stays |
| Section 1 Against the requirement | stays |
| Section 2 Against the code | changes: B3 sentence in place of an empty table |
| Section 3 Safety net (Enhance) | stays |
| Tester checks table, result word | changes (value only, B4) |
| Findings table | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Chat**

| Item | Mark |
|---|---|
| Build note "Code tests could not be written this round" | changes: adds the plain reason and "The build stands on the requirement tests." (B3) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Saved values**

| Item | Mark |
|---|---|
| Saved test report row (`da_test_reports`) | stays (read) |
| Audit `code_tests_run` | stays |
| Code test file written by `write_code_tests` | changes: a `# Targets:` comment is moved into the docstring before the checks (B2) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Protected folders:** no step changes `ops/` or `.claude/`.

## Saved data from older versions: what still reads it

- Reports saved before G26 with no code tests hold no reason. Section 2 on the Tests tab and in
  the PDF shows "Code tests could not be written this round (reason not recorded: build before
  G26)." No empty table.
- The B4 result word is worked out from the saved findings when drawn. Nothing is rewritten in
  the database.
- Old-data pack (G12 R1) gains a row for a report with 0 code tests.

## What Gian saw (CVDA-2026-0026 Stock Availability Check, build 1 round 1, 17:17)

- Against the requirement: 8 of 8 passed. Tester: 0 Must fix, 0 Should fix, 4 FYI. Ready for review.
- **Against the code: 0 / 0 / 0 / 0, and section 2 of the report is an empty table.** On 21 Nov
  (CVDA-2026-0004) the same section had 15 of 15 code tests.
- The chat says nothing about code tests.
- Tester check 6 "Judgement rules kept" shows **Failed (4)**, though all 4 findings are FYI and the
  label is Ready for your review.

Correction to W15-9: for CVDA-2026-0024 the empty section was expected. Code tests (D1 E4) run
only when the requirement tests pass, and both 0024 builds failed them. CVDA-2026-0026 passed, so
its empty section is a real problem.

## Code facts (read 15 Dec at `phase-g-fix-21`)

- `da_build_loop._code_tests` runs `write_code_tests` after Layer B passes. When the reply is not
  usable after the retry (`_ask`, `MAX_ATTEMPTS`), `ran` is None: the build note is "Code tests could
  not be written this round", audit `code_tests_run` with `tests: 0`, and the build goes on.
- The reasons are only in the server log: `Build call build_code_tests reply N was not usable: <kinds>`
  and `logs/da_rejected_replies.log` entries with `step build_code_tests`.
- `find_code_test_problems` = method names and `Targets:` lines, evidence calls, import rules
  (`_test_import_problems`, tightened by G12 Q11 and G13 K2), risky calls, file access. Any of
  these, or the G15 error contract lines in the prompt, may now refuse every real reply.

## What we build

| # | Piece |
|---|---|
| B1 | **Cause found (Gian's log, 15 Dec 17:26, CVDA-2026-0026, `step build_code_tests`, attempt 2, Qwen3.6-35B-A3B).** The only problems were 15 lines "test_cN_... needs a docstring line 'Targets: <file>:<function> <words>'". The reply was otherwise good: 15 tests, evidence in each, imports passed. Qwen wrote a one-line docstring and put the target as a **comment** on the last line of each method: `# Targets: src/agents/stock_availability.py:check_stock_availability quantity 100 is in stock`. The check (`_TARGETS` on `ast.get_docstring`) and the prompt are unchanged since D1 step 3, so the model's habit changed, and the retry note did not fix it. No `needs-gian` issue is needed |
| B2 | **Accept the comment form, by plain code.** Before the checks, `write_code_tests` moves a `# Targets: <file>:<name> <words>` comment found inside a `test_cN_` method into that method's docstring as its last line (create the docstring if none), then runs the same checks. Same file and name rules as today (the file must be in the contract). Logged as a cleanup, not a problem (G12 Q11 pattern). The prompt adds one line: "Put Targets inside the docstring, not as a comment." and the retry note shows one full example method. No other check is loosened. Test: the 15-method reply shape from the log (names changed) is accepted and runs |
| B3 | **Never silent.** When code tests could not be written, the chat line, the Tests tab summary and the PDF section 2 all say: "Code tests could not be written this round: <plain reason from problem kinds>. The build stands on the requirement tests." The empty table is not drawn. When code tests were skipped because requirement tests failed, section 2 says "Code tests run only after the requirement tests pass." |
| B4 | **Check result word matches severity.** A Tester check whose findings are all FYI shows "Passed, 4 FYI" (not "Failed (4)") on the Tests tab and in the PDF. Should fix or Must fix findings keep "Failed (n)" |

## Acceptance (fake AI unless stated)

| ID | Given / When / Then |
|---|---|
| G26-1 | Given a fake code-tests reply with `# Targets:` comments (the B1 shape), the tests are accepted after the cleanup, run, and section 2 lists them with evidence |
| G26-2 | Given a `# Targets:` comment naming a file outside the contract, it is still refused |
| G26-3 | Given a fake code-tests reply refused twice, the chat, Tests tab and PDF show the B3 sentence with the reason; no empty table |
| G26-4 | Given failing requirement tests, section 2 shows "Code tests run only after the requirement tests pass." |
| G26-5 | Given check 6 with 4 FYI findings only, the result reads "Passed, 4 FYI"; with 1 Should fix it reads "Failed (1)" |
| G26-6 | Full pytest green; D1 and G12 safety net tests green |

## Work-test line for Gian (after merge)

Build a request that passes its requirement tests: the report shows "Against the code: N of N
passed" with C-n rows, or the plain reason why there are none.
