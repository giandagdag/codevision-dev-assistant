# Fix G10 plan: the advisor check (the Developer Assistant does not just agree)

Spec: `specs/fix-g-10.md` v1.0 (approved). Branch `phase-g-fix-10` (cut from `origin/auto/phases-7-10`
at 71a9031 or later). Commit subjects "G10 step N". Runs of at most 3 steps; each step has tests, a
commit and a push (see "Push" below). Build order as the spec says: Part 1, 2, 3, 4.

Edge rules of the spec apply to every step: no new library or table (`output_consumer`, `AV-n` lines,
advisor results and dismissals live in the request record JSON, the rulebook and the audit); old
records still read (every new field has a default); AI reply text is never shown or logged outside
`logs/da_rejected_replies.log`; labels, chat lines and buttons come from constants (AF-2 label scan);
fake AI only. Never touch `main`.

Push: the local branch tracks `origin/auto/phases-7-10` by accident of the cut, so every push names
the target: `git push origin phase-g-fix-10:phase-g-fix-10` (phase branches are allowed by CLAUDE.md).
Never a bare `git push`.

## Steps
0. CLAUDE.md "Current phase" (Step 0 below)
1. The `output_consumer` field and the plain filler (P1, P3)
2. The purpose question as an open decision (P2, G10-8)
3. The advisor trigger (A1, G10-7)
4. ADV rules in the rulebook (A2, G10-16)
5. The advisor AI call (A3)
6. Keep only real advice; plain code backs the rules (A4, A5)
7. Wire the advisor into Understand and show the advice (A6 line, A8)
8. Switch and Keep (A6 buttons)
9. Recorded, never silent: AV-n lines, audit, prompts, Tester FYI (A7)
10. Change requests (A9)
11. Admin numbers (A10)
12. Counting and the suggestion card (R1 to R3, R5)
13. Accept and Dismiss (R4)
14. Named targets stop the request (S1, S2)
15. Retiring named modules, zone rename, file plan check (S3, S4)
16. Finish: label scan, docs, screenshots, full tests, code review, PR

Seed `when` forms (review): ADV-1 "output read by program and another format is asked" with `suggest` "json
or csv" (a rule's `suggest` may hold several allowed answers split by "or", so csv does not break ADV-1);
ADV-2 "output read by ai_search and another format is asked", suggest "markdown"; ADV-3 "output read by mixed
and another format is asked", suggest "json". R5 "key already has a rule" = the asked word breaks the rule
and the key's `suggest` is one of the rule's answers; so the G10-13 key (csv -> json, program) is NOT caught
by ADV-1 (csv is allowed there, so no advice is added and the AI advice with `rule: none` is counted).
Test pins this. Step 14/15 share one "named file or module" detector. `codebase` plus intent: stops (test).

## Step 0: CLAUDE.md "Current phase" says Fix G10 in build (spec, plan, branch), G9 merged (PR #118).
Keep it under 6,000 bytes (a test checks it).

## Part 1. The purpose question

### Step 1: the `output_consumer` field and the plain filler (P1, P3)
- `RequestRecord.output_consumer: Literal["", "ai_search", "program", "person", "mixed", "none"] = ""`
  (old records read as empty). `ReplyCriterion`/interpreter reply may propose it as an `updates` key; plain
  code keeps it only if it is one of the five values.
- New `src/agents/da_purpose.py` (plain code): word lists in constants (knowledge base, feed into, load
  into, download ...) and `consumer_from_text(record)` returning one of the five values or "" (no
  guess when two different words clash: `mixed` only when both kinds are named). `produces_output(record)`
  (a non-empty `outputs` or output words in the summary/criteria).
- Tests: each word list entry, old record reads empty, AI value outside the five is dropped, clash gives
  `mixed`.

### Step 2: the purpose question as an open decision (P2, G10-8)
- When `produces_output` and `output_consumer` is empty after Step 1's fill, Understand adds one open
  decision with four buttons from constants ("An AI search or the knowledge base", "Another program",
  "A person reads it", "More than one of these"); the answer sets `output_consumer`. Confirm is blocked
  while it is open (existing decision path in `da_understand_flow`).
- Order stays: safety gate (G5) → purpose question → rule check. No AI call.
- Tests: G10-8 (question asked, Confirm blocked, answer unblocks, field set); a request with no output
  asks nothing; a check request can answer `none`.

## Part 2. The advisor check

### Step 3: the trigger (A1, G10-7)
- New `src/agents/da_advisor_checks.py`: word lists in one constants place (formats, storage, techniques;
  library names come from the rulebook's approved and blocked lists via `library_name`).
  `how_matches(record)` returns matched words with where (SUMMARY, AC-n, DD-n). No match: no advisor call.
- Tests: each list, whole words only ("md" not in "command"), where is right, G10-7 (no match).

### Step 4: ADV rules in the rulebook (A2, G10-16)
- `da_rulebook_models.py`: new rule kind `ADV-n` (id, when, suggest, why, trade_off, source `seed|admin|accepted
  suggestion`), a `design_advice` list with a default (old rulebooks read as empty). Both seeds get ADV-1 to
  ADV-5 from the spec. A seed test keeps the starter rulebook valid.
- Admin → Coding standards gets a section "Design advice" (add, edit, retire like other rules; each change
  is a new rulebook version with a change note). Reuse the existing rule editor path.
- Tests: G10-16, seed validity, old rulebook without the list loads, label scan constants.

### Step 5: the advisor AI call (A3)
- `src/data/da_advisor_prompt.md`, `da_advisor_agent.py`, role `interpreter`, fake script step `advisor`
  (empty advice by default). Reply read with `da_reply_reader.read_json_object`; max 2 items; field
  lengths cut to the spec numbers; rejected replies go only to `da_rejected_reply_log`.
- Failure returns a "could not run" result, never an empty pass (same shape as `RuleCheckResult`).
- Tests: prompt holds summary, criteria, ADV rules, approved libraries, no senior names; forgiving
  reader; failure result; 4 items cut to 2 (G10-10 part).

### Step 6: keep only real advice, and plain code backs the rules (A4, A5, G10-3, G10-9, G10-10)
- `keep_real_advice`: `about` exists; `suggest` != `asked` (ignore case); `suggest` dropped when it is a
  blocked import or a library name (found with the same detector as `da_rule_conflicts.plain_conflicts`:
  code-like names, backticks, dotted names, "the X library") that is not on the approved list; cited `ADV-n`
  exists; AI suggestion that contradicts a matching ADV rule dropped. Drops logged as count and kind only.
- **One matcher for every ADV rule (review M-1).** The rule's `when` has a fixed form that plain code reads:
  "output read by <consumer> and <word> is asked" (the form R3 drafts), where `<consumer>` is one of the five
  values and `<word>` is a format/storage/technique word or "another format". `matches_rule(rule, record,
  matches)` parses it; a rule whose `when` does not fit the form (ADV-4, ADV-5, hand-written text) is seen by
  the AI only and is not plain-backed. Seeds ADV-1 to ADV-3 use the form. A rule is "broken" when the consumer
  and word match and the asked word is not the rule's `suggest`. This one matcher serves A4 (contradiction),
  A5, R5 (key already matches a rule) and G10-14.
- `rule_backed_advice`: for each A1 match that breaks a matching rule, add the advice with no AI help.
- Tests: G10-1 (ai_search + markdown -> none), G10-2, G10-3, G10-9 (three drops), G10-10; a rule written in
  the fixed form by hand backs itself; a free-text rule does not.

### Step 7: wire the advisor into Understand and show the advice (A6 line, A8, G10-11, G10-12)
- `_run_gate` order: safety (G5) -> purpose (P2) -> advisor (A1 to A6) -> rule check (G9) -> Confirm. One
  advisor call per Understand round at most; it runs again only when a changed criterion or decision has an
  A1 match (fingerprint, like the rule check). Advice shows as an open decision with the constant line,
  ending "(Rule ADV-n)" or "(AI suggestion, no rule)". It has its own list, so `max_material_decisions`
  never cuts it.
- The record gets `advice_items: list[AdviceItem]` (about, asked, suggest, why, trade_off, rule,
  consumer; default empty). The Summary tab, Switch and Part 3 (R3) read the AI text from it. The audit
  never holds why or trade-off (spec A7).
- Failure shows "The design advice check could not run: Try again or Skip"; Skip is audited `advice_skipped`.
- Tests: G10-11, G10-12, one call per round, advice never blocks for good.

### Step 8: Switch and Keep (A6 buttons, G10-4, G10-5)
- **Switch to <suggest>**: one AI call rewords the named criterion (fake script step `advice_reword`; a
  failed call shows the could-not-run line and keeps the advice open); then the G9 rule check runs again.
  **Keep <asked>**: reason 10+ characters (same box rule as exceptions). Summary tab section "Design advice".
- Tests: G10-4, G10-5 (4 characters refused), failed reword call.

### Step 9: recorded, never silent (A7, G10-6)
- `RequestRecord.advice_notes: list[str]` (`AV-n` lines, default empty); audit events `advice_given`,
  `advice_switched`, `advice_kept` with who, when, about, rule ID and only the short `asked`, `suggest`,
  `output_consumer` labels (never why, trade-off or the keep reason: those stay on the record). Approach,
  Build and Tester prompts list the `AV-n` lines; a Tester finding against a kept choice becomes FYI
  "Developer kept this (AV-n)" (same way as `allowed_by`).
- Tests: G10-6, audit holds no why/trade-off text, prompts list the lines.

### Step 10: change requests (A9)
- "Change what it does" (v2 and later) runs the advisor on the changed parts only (refine lane, as in
  `da_refine_rules.py`). Tests: changed parts only, unchanged parts not re-advised.

### Step 11: Admin numbers (A10, G10-17)
- Admin Overview health number "Design advice: N given, N switched, N kept" for 30 days from the audit
  (`da_admin_overview` / `da_admin_metrics`). Tests: G10-17.

## Part 3. Suggested advice rules

### Step 12: counting and the card (R1, R2, R3, R5, G10-13)
- Plain-code counter over `advice_given` events of 30 days for advice with `rule: none`; key (asked,
  suggest, output_consumer) lower case. The two thresholds are `Policy` fields with bounds and defaults 5
  and 3 (old rulebooks still load), edited on Build and test. Card "Suggested design advice rule" in the
  review queue (`da_admin_review`, `da_admin_review_view`): a separate card kind; **bulk approve skips it**
  (test). Why and trade-off come from the latest `advice_items` entry of that key on the records named in
  the events; the latest 3 keep reasons come from the `AV-n` lines of those records. One card per key; a
  key that the Step 6 matcher says already has a rule makes none; counts refresh when the queue opens.
- Tests: G10-13 both ways (3 requests yes, 2 requests no), bulk approve skips, thresholds from settings.

### Step 13: Accept and Dismiss (R4, G10-14, G10-15)
- Accept (editable fields) creates the next `ADV-n`, source `accepted suggestion`, with `when` in the fixed
  form so plain code backs it; new rulebook version with the change note; audit `advice_rule_accepted` (with
  edited-field names only). Dismiss: stored as an audit event `advice_suggestion_dismissed` carrying the key;
  a key with one in the last 90 days makes no card.
- Tests: G10-14 (ADV-6 and the next request gets it with no AI advice), G10-15, audit rows.

## Part 4. Safety gate: deleting the codebase

### Step 14: named targets stop the request (S1, S2, G10-18)
- `da_safety_gate.py`: add the targets. A destructive verb + a target with no named file or module (a
  backticked name, a `*.py`/`*.sql` word, or an all-capital module name) is a new kind `codebase`. `decide()`
  (in `da_safety_check.py`) always stops it, even when the AI says ok, with the S2 chat line, the existing
  STOPPED path, Inbox item and `safety_stop` event.
- Tests: G10-18; named modules do not stop; existing G5 gate tests unchanged.

### Step 15: retiring named modules, zone rename, file plan check (S3, S4, G10-19)
- **Decision (review M-3, not in the spec text):** today "Retire old_limits_export.py" scans as `none`, so it
  would never reach P5. Plain code adds a small rule: a retire verb (retire, remove, decommission, delete)
  next to a named code file sets `destructive`, so the P5 path (reason, named list, backup criterion, zone,
  senior) applies. Q_NAMES/Q_BACKUP gain "or modules" wording for code, checked against existing tests. This
  goes into the worker note for Gian.
- Seeds rename the zone to "Destructive change (data or code)"; old records and rulebooks with the old name
  still read (alias in `da_destructive`, `da_rulebook_models`).
- S4 result, already known: `FileAction = Literal["create", "modify"]` in `da_approach_models.py:46` and
  `da_workspace_models.py:173`. No delete action exists. A test pins it.
- Tests: G10-19, old zone name still flags the senior, S4 pin.

## Step 16: finish
AF-2 label scan on every new screen part (G10-20), `docs/build-work-test.md` section from spec part 4,
screenshots, full pytest in groups on one commit, ruff, smoke check, code review (max 3 rounds, results
below), PR into `auto/phases-7-10` with `--body-file`.

## Open questions (answered by the builder, listed for Gian)
- ADV `when` is a fixed readable form, not hidden fields (no change to the spec's field list).
- Step 15 adds a retire verb rule beyond S1's word list (needed for G10-19).
- `tests/_f4_tmp.txt` is staged in the index; commits name their files so it is never committed.

## Review results
Code review round 1: 4 Must fix (Excel input advised, 3 items shown, codebase gate bypass and named
modules reading as none, kept-choice FYI too wide). Fixed in 1a6c72f.
Round 2: 2 Must fix (whole-scope words with capital words; FYI on place match). Fixed in f82c0b7.
Round 3: PASS, 0 Must fix. Full pytest in four groups: 4734 passed; ruff clean; smoke check passed.

Known gaps (PR body): change-request advice is shown only (no Switch/Keep buttons, no audit row);
Switch rewrites only `then` and expected_behaviour; a second open advice is re-run after a Switch;
the seed ADV rules do not reach an existing work database (work test step 0 says to add them);
the suggestion key uses the AI's free-text `asked`; "Retire LOANCALC" with no file extension and no
code target reads as none; Excel/xlsx output is never plain-backed (the AI still sees it); a defect
that names both the kept and suggested words can still read as FYI "Developer kept this";
"delete all files older than 30 days" is stopped by the spec's own word list. Screenshots not taken
(no screenshot tool in this headless run).

