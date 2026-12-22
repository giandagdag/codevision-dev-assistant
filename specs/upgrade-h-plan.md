# Upgrade H plan: rule impact report, Publish, and quick rule undo

Spec: `specs/upgrade-h.md` v1.0 (approved 29 Nov 2026). Branch `phase-upgrade-h`, cut from
`origin/auto/phases-7-10` after Fix G11 (PR #125) was merged. Commit subjects "H step N". Runs of at
most 3 steps; each step has tests, a commit and a push. Build order as the spec says: Part 1, 2, 3, 4, 5.

Edge rules of the spec apply to every step: no new library; the only AI is C3 with `policy.tester_model`
(tests use the `fake` provider or a stub, never a real AI); nothing edits code (H-23); append-only
rulebook stays append-only, drafts live outside the versions table; Admin only; labels, buttons and
lines from constants (AF-2 label scan); colours and fonts from `styles/` brand constants; data stays
plain dicts in `agents/`, PDF layout only in `da_rule_impact_pdf.py`; module paths from `src/` down,
never a server path; no code text in the PDF, audit or log; fake data only. Never touch `main`.

Push: every push names the target, `git push origin phase-upgrade-h:phase-upgrade-h`. Never a bare
`git push` (the local branch tracks `origin/auto/phases-7-10` and must never be pushed to).
`ops/work_queue.json` has an uncommitted local edit that belongs to the chief: never add it.

## Steps
0. CLAUDE.md "Current phase" (Step 0 below)
1. Draft store: one draft file, replace, out of date, discard (D2, D3, D6, H-2, H-3 data part)
2. `Rule.find_pattern`, pattern checks, and Check impact = the Save checks without saving
   (D1 data part, C2 field, H-1, H-7, H-22)
3. Publish with the one-more-question rule and audit (D5, H-3, H-4 data part, H-5 data part)
4. Admin screen: Check impact button, draft banner, (draft) marks, Publish, Discard, saved notice
   (D1, D4, D5, D6 screen part, H-1 to H-5)
5. Open request line D7 (D7, H-21)
6. Report data, exact scans: change list, find-pattern scan, brand constant scan, library scan,
   deleted and other changes, read-only code reading (C1, C2, C4 to C8, H-6, H-9, H-10, H-11, H-23)
7. AI check: shortlist, prompt file, reply reader, "could not check" (C3, H-8)
8. Risk and estimate (R1 to R4, H-12, H-13)
9. PDF writer drawing parts `tiles` and `bar_chart` (P3, H-15)
10. PDF pages (P4, P5, H-14 PDF part)
11. Report job: status file, Stop, panel line, exclusion with the index job, reports kept (P1, P2, P7,
    H-16, H-17, H-18 first part)
12. Screen: report state in the banner, Download report with P6 name, History row "Impact report"
    (P6, P2, D4, H-14 download part, H-18 second part)
13. Undo data: changed items of a version, build the undone rulebook, refusal U3 (U1, U2, U3, H-19, H-20)
14. Undo screen: "Undo a change" list, confirm, notice, audit (U1, U2, U4)
15. Finish: label scan, `docs/build-work-test.md` (work test of the spec), smoke check addition, sample
    PDF from fake data opened and checked, full pytest, ruff, code review (max 3 rounds, results written
    here), PR with `--body-file`

## Step 0: CLAUDE.md "Current phase" says Upgrade H in build (spec, plan, branch), G11 merged (PR #125).
Keep CLAUDE.md under 6,000 bytes (a test checks it).

## Part 1. Draft, Check impact, Publish

### Step 1: draft store (`agents/da_rule_draft.py`, new)
- File `da_rulebook_draft.json` next to the database (`db_path.parent`). Fields exactly as D2 plus
  `state` ("open", "published", "discarded") and `published_version` (0 until published).
- Functions: `read_draft(db_path)` (empty dict when none or damaged), `has_open_draft`,
  `write_draft(db_path, rulebook, base_version, tab, note, user, now)` writing a temp file and
  `os.replace`, returns the draft dict; `new_draft_id`; `replace_question(draft)` giving the D2 words
  ("Replace the draft by <who> from <time>?", time in SGT with `sgt` already in `agents/`);
  `is_out_of_date(draft, active_number)` and `out_of_date_text` (D3 words); `discard_draft`
  (state "discarded", file kept, D6).
- Writing over an open draft needs `replace=True`, otherwise `DraftExistsError` carrying the question.
  A published or discarded draft never asks. Whatever is replaced is first moved with `os.replace` to
  `da_rule_drafts_closed/<draft_id>.json` (an open one is marked "replaced"), so no draft file is ever
  deleted (D6; decision made here for the review's Should fix 3, no need to ask Gian).
- `discard_draft(db_path, user, directory=None)` also audits `rule_draft_discarded` (D6) through
  `add_admin_event`, with an `audit_dir` parameter so tests never write to the real folder.
- Tests (`tests/test_da_rule_draft.py`): write and read round trip; no temp file is left behind; second
  write without `replace` raises with the question; with `replace` it works; draft ids differ; out of
  date after the active version moves; discard keeps the file and sets the state; damaged file reads as
  none; the rulebook in the draft loads back as a `Rulebook`.
- Check: pytest of that file passes; ruff clean.

### Step 2: find pattern field and Check impact checks (built as 2a and 2b, two commits)
Plan review Must fix 1: most Save checks live inside `save_new_version`, not in `save_from_form`.
- **2a** `pydantic_classes/da_rulebook_models.py`: `Rule.find_pattern: str = ""` (old versions read as
  empty, `extra="forbid"` stays). `agents/da_admin_forms.py::_rules_from_form` reads `find_pattern`
  (typed lines kept, blank lines dropped); a row **without** a `find_pattern` key keeps the current
  rule's pattern, so a Save before the screen has the field never wipes patterns (review Should fix).
  A line starting with `re:` is compiled with `re.compile`; a bad one is a problem naming the rule and
  the line (H-7).
- **2b** `db_table_functions/db_tbl_da_rulebook.py`: pull the checks out of `save_new_version` into
  `_check_new_version(conn, rulebook, base_version)` (stale base, `find_rulebook_problems`,
  `_ids_not_handed_out`, unchanged), called by `save_new_version` in the same order, so Save behaves
  exactly as today. Add public `check_before_save(db_path, rulebook, base_version, saved_by, note)`
  which runs `_check_saved_by_and_note` and `_check_new_version` in a read-only look and inserts
  nothing; it raises the same `RulebookError` / `StaleSaveError`.
- **2b** `agents/da_admin_forms.py`: `rulebook_and_problems(db_path, tab, form, base_version)` returns
  `(rulebook, None)` or `(None, SaveResult)` for the form parse and `_tab_problems` part (shared by
  `save_from_form`, same results). New `check_impact_from_form(db_path, tab, form, base_version, user,
  note, replace=False)`: UI and Coding tabs only (D-D; other tabs get a "not a draft tab" problem);
  runs the form checks, then `check_before_save` (so note, stale base, never-handed-out IDs and "No
  changes" refuse here and a draft Publish would refuse can never be made), then writes the draft and
  never calls `save_new_version`. New result kinds `RESULT_DRAFTED` (draft id) and `RESULT_ASK_REPLACE`
  (the D2 question).
- `check_before_save` returns the cleaned rulebook (retired fields removed first, as
  `save_new_version` does), and that cleaned rulebook is what the draft stores. Its refusals map to
  `SaveResult` kinds with the same mapping `save_from_form` uses (`RESULT_STALE`, `_result_from_refusal`).
- Tests (`tests/test_da_check_impact.py`): a form differing only by retired fields gives "No changes";
  H-1 (draft exists, active version number unchanged, a new
  request still pins the old version); H-2 (second call asks, with `replace=True` replaces); H-7 (bad
  `re:(` names the rule and the line, no draft file); unchanged form says no changes; empty note, stale
  base and a hand-typed rule ID each give no draft; other tab refused; a form row without
  `find_pattern` keeps the stored one; H-22 (a rulebook file without `find_pattern` loads, an older
  stored version reads with empty pattern, `restore_version` still works); `check_before_save` leaves
  the version count unchanged; the existing `test_da_admin_forms` and rulebook db tests pass unchanged.
- Check: full pytest of the admin form and rulebook tests and the new file passes.

### Step 3: Publish (data part)
- In `agents/da_rule_draft.py` (or `agents/da_rule_publish.py` if the file passes 200 lines):
  `publish_draft(db_path, user, report_state, confirmed_without_report=False)`.
  - Out of date: refuse with the `StaleSaveError` words (H-3); nothing saved.
  - `report_state` "failed", "stopped" or "none": returns `ASK_WITHOUT_REPORT` with the question
    "Publish without an impact report?" unless `confirmed_without_report` (H-5). "running": refused
    with "The impact report is still running." "ready": goes on.
  - Takes `audit_dir` so tests write the audit to a temp folder. The version-to-report link is kept in
    the draft file (`published_version`, `report_id`) and later in `report.json` (`published_version`);
    the append-only versions table never holds it.
  - Calls `save_new_version(db_path, draft.rulebook, draft.base_version, user, draft.note)`, marks the
    draft "published" with `published_version`, audits `rule_published` through
    `add_admin_event` (version, report id, counts only), returns the saved version.
  - A `RulebookError` from the save (for example "No changes") leaves the draft open and is returned.
- Tests: H-3 (v9 published meanwhile, Publish refused, v9 not duplicated); H-4 (v9 exists, draft state
  "published", audit row `rule_published` holds no code or text of the rulebook); H-5 (failed report
  asks first, then with the flag publishes); running report refused; discarded or published draft
  cannot be published; second Publish of the same draft refused.
- Check: tests pass; the rulebook version count rises by exactly 1.

### Step 4: Admin screen (built)
- `layouts/da_admin_draft.py` (new): words and ids (Check impact, Publish as v<N+1>, Discard draft, the
  question buttons), `draft_banner` (D4, out of date D3 shows the stale words and no Publish).
- `da_admin_page.py`: `find_pattern` column on the rule table with the hint, edit bar of the UI and
  Coding tabs says "Check impact" and "Nothing changes for developers until you publish."; the read view
  shows the draft's values with "(draft)" in the counter line. Other tabs unchanged.
- `callbacks/screen_callbacks/da_admin_draft_callbacks.py` (new): `check_impact`, `draft_action`
  (Publish, Publish without a report, Discard, Replace draft), `open_draft_for`; `_save` branches for the
  two tabs, `_content` adds the banner. Report state is "none" until step 11, so Publish always asks first.
- Not in step 4: Download report button (step 12). The banner shows the draft only on the tab it was made on.
- Tests: `tests/test_da_admin_draft_screen.py`; old floating bar tests updated for the two tabs.

### Step 5: open request line D7 (built)
- `agents/da_rule_update_line.py::rules_updated_line(db_path, request_id)` gives "Rules were updated to
  v9. This request stays on v8." only when the pinned version is older than the active one.
- `layouts/da_developer_assistant_page.py::add_rules_line` puts it between the title row and the chat;
  `show_page` calls it for every request page (same place as `add_pill_note`). Nothing else changes.
- Tests: `tests/test_da_rule_update_line.py` (H-21).

## Later steps (written in full when reached; outline only)
- Part 1 screen (4 and 5): `layouts/da_admin_ui_standards.py` and `da_admin_coding_tab.py` get the
  button "Check impact" in place of Save and a find pattern field on the rule row;
  `layouts/da_admin_page.py` gets the banner and the confirm modals; callbacks in
  `da_admin_page_callbacks.py::_save` branch for the two tabs; the request page gets the D7 line.
- Part 2 and 3 (6 to 8): `agents/da_rule_impact.py` (plain dicts) using `diff_rulebooks`,
  `da_code_graph`, `da_code_impact_graph` (`who_uses`, `impact_of`), `da_search_index` for the
  shortlist, and the index's own file rules (`source_folder`, skip rules, `looks_secret`) for C8.
  Constants (`AI_SHORTLIST`, `MODULE_TEXT_LIMIT`, `HUB_MIN`, `LOOKS_MIN_PER_HIT`, `LOGIC_MIN_PER_HIT`,
  `MIN_PER_MODULE`, `REPORTS_KEPT`) sit together at the top of that file.
- Part 4 (9 to 12): `da_pdf_writer.py` drawing parts, `da_rule_impact_pdf.py`, job file pattern copied
  from `da_admin_job.py`.
- Part 5 (13, 14): in `da_admin_diff.py` / a new `da_rule_undo.py`; History tab row in
  `da_admin_history_tab.py`.

## Decisions made in this plan (spec silent; Gian may change before step 11)
- Closed drafts are archived, never overwritten or deleted (Step 1).
- H-16 "the report waits": it gets state "waiting" with the reason and does NOT start by itself when the
  index job ends ("nothing runs by itself", spec section 2). The banner offers "Run report" once the
  index job is done. To be confirmed by Gian before step 11.

- Publish with report state "none" also asks "Publish without an impact report?" (goes beyond D5,
  which names failed and stopped only). Publish with no draft or a damaged draft file is refused in
  plain words (a test in Step 3).

- Step 11 (built): the report job shares the index job's lock, status file (`mode: "impact"`) and Stop
  file (like the Suggest capabilities job) instead of its own `da_rule_impact_job.json`; spec P1 asked
  for its own files. Reason: the job panel, the Stop button and "one job at a time" then work in both
  directions with no panel changes. Report id = draft id. Reports live next to the database.
- Step 12 (built): the banner offers "Run report" for waiting, failed or stopped; Publish writes
  `published_version` into `report.json`; History button "Impact report" shows only while the PDF exists.
- Step 13 (built): `agents/da_rule_undo.py`; an undo twice is refused with the U3 words naming the
  version that holds the newer state (acceptable wording).

- Step 14 (built): History side panel lists "Undo a change" rows from `changed_items`; the button ids hold
  the list position (`undo:<n>`, `undook:<n>`), never the item path (AF-2 label scan reads ids). Cancel
  is a plain View click. The confirm shows `open_request_lines`.

## Review results
- Plan review round 2: APPROVE, 0 Must fix. Its one Should fix (retired fields) is in Step 2b.
- Plan review round 1: 1 Must fix (Save checks live inside `save_new_version`; fixed in Step 2),
  4 Should fix (find_pattern kept on rows without the key, draft archive and report link, waiting
  report decision, discard audit; all written into Steps 1 to 3 and the decisions above).
- Code review round 1: 2 Must fix, 8 Should fix, 4 FYI. Fixed: Must fix 1 (`set_report_state` takes
  the draft id, a late result never lands on a replaced draft); Must fix 2 (`other_notes` carries deleted
  rules, style readers and constant notes into report.json and a PDF "Other effects" section); Should
  fix: missing or damaged index gives the note, `busy_reason` names a running report for all index jobs,
  `re:` is case-insensitive in the scan, `tiles` default colour is `NAVY`. Not done (left for Gian or a
  later fix): old and new field values for a changed rule, Edit starting from the draft's values, the
  "Download report (PDF)" and "Find pattern (optional)" wording, "unsure" label, report order by
  `created_at`. The two plan decisions (shared job files, "waiting" report) still await Gian.
- Full pytest: the whole suite did not finish inside the 25 minute limit in one run; the 390 tests of
  every area touched pass, ruff passes, smoke check passes. Sample PDF: built from fake data
  (`logs/sample_rule_impact.pdf`), the page count and words are tested; it could not be rendered here
  (no pdftoppm), so Gian should open it once.
