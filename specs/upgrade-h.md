# Upgrade H: rule impact report, Publish, and quick rule undo (Phase 1 of rule-change refactoring)

Version 1.0 APPROVED, 29 Nov 2026 12:59 SGT. From the director's feedback (29 Nov): when a rule
changes, show what it would touch in the existing programs before it goes live. Gian's answers in the
project chat: how to find code = **both** (an optional find pattern for exact results, AI check for
the rest, marked "estimate"); **the same Admin publishes** (no second approver, as decided for
maker-checker); queued **after Fix G11**. Gian: "Make sure that this agreed enhancement is queued."

**Queued after Fix G11.** Branch `phase-upgrade-h`, cut from the newest `origin/auto/phases-7-10`
**after the G11 PR is merged**. Builder: commit this spec as `specs/upgrade-h.md` as the first commit
on the branch. Normal build: plan `specs/upgrade-h-plan.md` with a `## Steps` list, plan review, small
steps with tests, code review (max 3 rounds; write the review results into the plan), full pytest,
ruff, smoke check, a sample PDF from fake data opened and checked. Commit subjects "H step N". PR into
`auto/phases-7-10` with `--body-file`; the chief merges. Build order: Part 1, 2, 3, 4, 5.

## 0. Why, and the phases

Today a rule saved in the Admin console is live at once (`save_from_form` calls `save_new_version`).
Nobody sees which existing programs already break the new rule. The full idea has 3 phases:

| Phase | What | Touches programs? |
|---|---|---|
| **1 = Upgrade H (this spec)** | Draft, impact report PDF, Publish (new requests use it), quick undo of one rule change | No |
| 2 (later, not specced) | Handoff rule check, locks on modules in open requests, "Assign to developers" | No |
| 3 (later, not specced) | Sweep on a copy of the repo on the OCP server, by batch, undo per batch. Waits for Gian's answers: Git on OCP, Bitbucket service account | Yes |

AS400 picture: before you change a file's field, you run DSPDBR and DSPPGMREF and print the list of
programs that use it. Then you decide. Upgrade H prints that list for a rule change.

Example that must work: the brand team changes the primary colour. The report lists the modules that
still have the **old hex code typed in** (they will not change by themselves) and counts the ones that
read it from the styles module (they will).

## 1. Code facts (read 29 Nov at 71a9031)

- `db_table_functions/db_tbl_da_rulebook.py`: versions are append-only (triggers block UPDATE and
  DELETE) and **the active version is always the newest row**. So a draft can NOT be a row there.
  `save_new_version(db, rulebook, base_version, user, note)` refuses a stale base (`StaleSaveError`).
  `restore_version` copies a whole old version into a new one.
- `agents/da_admin_forms.py::save_from_form(db, tab, form, base_version, user, note)` validates and
  saves one tab (`rulebook_from_form`, `_tab_problems`, `find_rulebook_problems`, `_warnings`).
- `layouts/da_admin_page.py::saved_notice` already says "New requests use it from now; requests in
  progress keep their version." plus `agents/da_admin_diff.py::open_request_lines` (G5g).
- `agents/da_admin_diff.py`: `diff_rulebooks`, `flatten_rulebook` (items keyed by `rule_id`, `name`,
  `term`, `title`, never by position), `areas_touched`, `build_timeline`.
- Rule model (`pydantic_classes/da_rulebook_models.py`): `rule_id`, `title`, `kind`
  (`judgement` | `ui_convention`), `tags`, `severity`, `why`, `good_example`, `bad_example`, `source`;
  `extra="forbid"`. `BrandConstant`: `name`, `value`, `source`. Policy has `build_blocked_imports`,
  `approved_libraries`, `tester_model`, flag-review and never-generate zones.
- Requests are pinned to a rulebook version (`get_active_version_number`, `list_pinned_request_ids`).
- `agents/da_pdf_writer.py`: standard-library PDF, Helvetica, A4 landscape, `heading`, `paragraph`,
  `table`. No drawing of boxes yet. `clean()` turns non-ASCII into "?".
- `agents/da_admin_job.py`: job status file + Stop file pattern for the index job panel.
- Graph and users: `agents/da_code_graph.py` (imports edges), `agents/da_code_impact_graph.py`
  (`who_uses`, `impact_of`). Meaning search: `agents/da_search_index.py`.
- Audit: `agents/da_admin_audit.py::add_admin_event`.

## Part 1. Draft, Check impact, Publish

| # | Piece |
|---|---|
| D1 | On the **UI standards** and **Coding standards** tabs, Save becomes **"Check impact"**. Other tabs save exactly as today. It runs the same checks as `save_from_form` (form, tab problems, rulebook problems); if they pass, the edited rulebook is saved as a **draft**, not a version |
| D2 | Draft = one JSON file `da_rulebook_draft.json` next to the database: `draft_id`, `base_version`, `tab`, `rulebook`, `note`, `created_by`, `created_at` (UTC, shown in SGT), `report_id`. **One draft at a time.** A new Check impact when a draft exists asks "Replace the draft by <who> from <time>?" Written with a temp file and `os.replace` |
| D3 | A draft whose `base_version` is no longer active is shown as **out of date** ("v9 was published after this draft. Discard it and redo your change."); Publish is refused, same words as `StaleSaveError` |
| D4 | Banner on the tab while a draft exists: "Draft based on v8 by <who>, <time>. Impact report: <state>." Buttons **Download report (PDF)**, **Publish as v9**, **Discard draft**. The tab's fields show the draft's values, marked "(draft)" |
| D5 | **Publish** = `save_new_version(draft.rulebook, draft.base_version, user, note)`. Enabled when the report is ready. If the report failed or was stopped, Publish asks once more: "Publish without an impact report?" Same Admin may publish (no second approver, decided). Then the existing `saved_notice` with `open_request_lines`, the draft file is marked published (kept, not deleted), audit `rule_published` (version, report id, counts only) |
| D6 | **Discard** marks the draft discarded (file kept with `state`), audit `rule_draft_discarded`. No file is deleted |
| D7 | Open request page: when its pinned version is older than the active one, one line under the title: "Rules were updated to v9. This request stays on v8." No other change to open requests in Upgrade H |

## Part 2. What the report checks

| # | Piece |
|---|---|
| C1 | The report compares the draft with its base using `diff_rulebooks`. Only **changed items** are checked, each one by its type below |
| C2 | **Rule added or changed, with a find pattern:** exact scan. New optional field on `Rule`: `find_pattern: str = ""` (old versions read as empty). One pattern per line; plain text, case-insensitive; a line starting with `re:` is a regular expression, checked when the draft is made (bad pattern = a tab problem with the line). Shown on the rule row as "Find pattern (optional)" with the hint "Exact text that breaks this rule, e.g. #FF0000" |
| C3 | **Rule added or changed, no find pattern:** AI check, marked **estimate**. Shortlist: meaning search with the rule's title, why and bad example, the best `AI_SHORTLIST = 25` modules. One AI call per module with `policy.tester_model` and new prompt `data/da_rule_impact_prompt.md`. Module text cut at `MODULE_TEXT_LIMIT = 12000` characters. Reply JSON `{"breaks": "yes"/"no"/"unsure", "lines": [numbers], "why": "..."}`, read by plain code. A failed or unreadable call is **"could not check"**, never "no". The report says "AI checked the 25 most likely of N modules; the others were not checked" |
| C4 | **Brand constant value changed:** exact scan for the **old value** (case-insensitive) in Python files outside the styles folder = "typed in, will NOT change by itself". Plus a count of modules that use the constant's name = "reads it from styles, changes by itself". `Pending brand guide` as old value: no scan, a note |
| C5 | **Library blocked or no longer approved** (`build_blocked_imports` added, `approved_libraries` removed): modules importing it, exact, from the graph's imports edges (no graph: plain `ast` import scan) |
| C6 | **Rule deleted:** no scan. Listed under "Stops being checked", with the open requests on older versions that still use it |
| C7 | **Any other changed field** (limits, wording only, tags): listed under "Changed, not checked against the code" |
| C8 | Code read: the server's reference copy, same `source_folder`, skip rules, `looks_secret` and index exclusions as the index. Python files only. **Never edits a file** |

## Part 3. Risk and estimate (plain code, explainable)

| # | Piece |
|---|---|
| R1 | **Kind of change:** `ui_convention` rules and brand constants = **looks**; `judgement` rules and library rules = **logic** |
| R2 | **Users:** number of modules that use the module (`who_uses`), and 2-level total from `impact_of` |
| R3 | **Risk:** LOW = looks and fewer than `HUB_MIN = 5` users. MEDIUM = looks with 5+ users, or logic with fewer than 5. HIGH = logic with 5+ users, or the module is in a flag-review or never-generate zone. **Logic is never LOW** (CodeVision has no automated tests). Each row gets its reason in words: "Logic change, used by 7 modules" |
| R4 | **Estimate (rough, labelled so):** lines to touch = hits; manual time = `LOOKS_MIN_PER_HIT = 5` or `LOGIC_MIN_PER_HIT = 20` minutes per hit, plus `MIN_PER_MODULE = 15` per module, shown in hours rounded up to 0.5. AI build rounds = 1 per module. Constants in one place |

## Part 4. The report job and the PDF

| # | Piece |
|---|---|
| P1 | New `agents/da_rule_impact.py` (data: plain dicts, no PDF code) and `agents/da_rule_impact_pdf.py` (layout). Runs as a background job after Check impact, own status file `da_rule_impact_job.json` and Stop file, same pattern as `da_admin_job`. Shown in the right-hand job panel: "Checking rule impact: 120 of 480 modules". Refused while an index rebuild or tag job runs (it reads the index), and the reverse |
| P2 | Saved in `da_rule_impact_reports/<report_id>/` as `report.json` + `report.pdf`. The last `REPORTS_KEPT = 20` are kept; older ones keep `report.json` only. A published version keeps its `report_id`, and the History tab row shows **"Impact report"** to download it |
| P3 | `da_pdf_writer.py` gets 2 drawing parts, standard library only: `tiles([(label, number)])` (big number boxes) and `bar_chart(title, rows=[(label, value, colour)], note)` (horizontal bars, value printed at the end, longest bar = full width, at most 15 bars then "+N more"). Filled rectangles with PDF `re f`; colours from brand constants (hex to RGB), never hard-coded |
| P4 | Pages: **1 Summary** (what changed: old vs new text per item, base and draft version, who, when; tiles: modules affected, hits, HIGH count, open requests). **2 By capability** (bar chart of affected modules per capability, from `with_catalog_tags`; "Not placed" as its own bar). **3 Risk** (bar chart LOW / MEDIUM / HIGH in risk colours, then the reason count). **4 Modules** (table: Module, Capability, Rule, Hits, Lines, Used by, Risk, Est. hours, How found: Exact / AI estimate / Could not check). **5 Open requests** (request id, title, pinned version; "keeps its version"). **6 Notes** (estimates, AI coverage line, "no automated tests in CodeVision", items not checked) |
| P5 | The PDF shows **line numbers, never code text**. Module paths from `src/` down, never a server path. ASCII words for risk (LOW, MEDIUM, HIGH) next to the colour box, since the writer cleans non-ASCII |
| P6 | Download starts automatically, no new tab (same as the test report, 21 Nov decision). File name `rule-impact-v<base>-<draft_id>.pdf` |
| P7 | Audit `rule_impact_report` (draft id, counts, minutes taken). No code, no summaries in audit or log |

## Part 5. Quick undo of one rule change

| # | Piece |
|---|---|
| U1 | History tab: a version row with changes gets **"Undo a change"**: the list of its changed items (diff with the version before), each with **Undo** |
| U2 | Undo builds the **active** rulebook with only that item put back (added → removed, deleted → back, changed → old value) and saves it as a new version at once, note "Undo <item> from v<N>". No draft, no report. The confirm shows `open_request_lines`. Audit `rule_undone` |
| U3 | Refused when the item changed again after v<N>: "This item changed again in v<K>. Undo the change in v<K> instead." |
| U4 | Whole-version **Restore** stays exactly as today. Undo and Restore never touch programs |

## 2. Edge rules

- No new library. Standard library and what is installed. The only AI is C3, with `tester_model`.
- Nothing edits code. Nothing runs by itself: the report starts only from Check impact.
- Append-only rulebook stays append-only; drafts live outside the versions table.
- Admin only. Labels, buttons and lines from constants; AF-2 label scan passes. Colours and fonts from
  `styles/` brand constants.
- Fake data only at home (fake catalog, fake graph, fake index, made-up modules with a made-up old hex
  code). Never touch `main`.

## 3. Acceptance criteria (Given / When / Then)

| ID | Given / When / Then |
|---|---|
| H-1 | Given a changed UI rule, when Check impact is pressed, then a draft exists, the active version is unchanged, and new requests still pin the old version |
| H-2 | Given a draft, when a second Check impact is pressed, then it asks to replace the draft |
| H-3 | Given a draft based on v8 and v9 published meanwhile, then the banner says out of date and Publish is refused |
| H-4 | Given a ready report, when Publish is pressed, then v9 exists, `rule_published` is audited, the saved notice shows the open request lines, and the draft is marked published |
| H-5 | Given a failed report, when Publish is pressed, then it asks "Publish without an impact report?" first |
| H-6 | Given a rule with find pattern `#FF0000` and 3 fake modules containing it, then the report lists those 3 with hits and line numbers, How found = Exact |
| H-7 | Given a find pattern `re:(` (bad), when Check impact is pressed, then a tab problem names the line and no draft is made |
| H-8 | Given a rule with no find pattern and a fake AI reply "yes" for 2 of the shortlisted modules and a failed call for 1, then 2 rows say AI estimate and 1 says Could not check, never "no" |
| H-9 | Given brand constant PRIMARY changed from `#123456` to `#654321`, then modules with `#123456` typed in are listed as "will NOT change by itself" and modules using the name PRIMARY are counted as "changes by itself" |
| H-10 | Given `requests` added to `build_blocked_imports`, then the modules importing it are listed, exact |
| H-11 | Given a deleted rule, then it is under "Stops being checked" with the open requests still on it, and nothing is scanned |
| H-12 | Given a logic change in a module used by 6 modules, then risk HIGH with reason "Logic change, used by 6 modules"; a looks change in a module used by 1 is LOW; a logic change is never LOW |
| H-13 | Given a module in a flag-review zone, then its risk is HIGH |
| H-14 | Given the report, then the PDF has the 6 pages, tiles and 2 bar charts, colours from brand constants, no code text, no server path, and it downloads with the P6 name without a new tab |
| H-15 | Given 20 bar rows, then 15 show with "+5 more" |
| H-16 | Given an index rebuild running, when Check impact is pressed, then the draft is saved but the report waits with the reason; and a running report blocks a rebuild with the reason |
| H-17 | Given Stop pressed during the report, then the job ends cleanly and the report state is "stopped" |
| H-18 | Given 22 reports, then the 20 newest have a PDF and the 2 oldest keep `report.json` only; a published version's History row downloads its report |
| H-19 | Given v9 changed rule R-UI-012, when Undo on that item is pressed and confirmed, then v10 has R-UI-012 as in v8, everything else as in v9, and `rule_undone` is audited |
| H-20 | Given R-UI-012 changed again in v10, when Undo on v9's change is pressed, then it is refused with the U3 words |
| H-21 | Given an open request pinned to v8 and active v9, then its page shows the D7 line |
| H-22 | Given old rulebook versions with no `find_pattern`, then they load and Restore still works |
| H-23 | AF-2 label scan passes; the scan job never opens a file for writing under the source folder (test with a read-only fake folder) |

## 4. Work test (for `docs/build-work-test.md`)

1. Change the colour of one brand constant at work (to a test value). Press Check impact. Open the
   PDF: are the modules with the old hex code typed in really the ones you know?
2. Add a find pattern to one UI rule, check impact, compare the hits with a text search in VS Code.
3. One rule with no pattern: read 5 AI rows. Are they right? Note how long the report took on Qwen.
4. Publish, start a new request (uses the new version), open an old request (keeps its version).
5. Undo that change from the History tab. Then put the real colour back.

## 5. Out of scope

- Changing any program (Phase 3), Handoff rule gate, module locks, assigning work to developers
  (Phase 2). A second approver. COBOL, RPG and CL. A picture of the capability map in the PDF.

## 6. Choices (D-x)

Decided by Gian (29 Nov 12:59): **D-A** detection both ways (pattern exact, AI estimate);
**D-B** same Admin publishes; **D-C** after Fix G11.

Chosen in this spec (Gian may change any before G11 is merged; the builder must not start changes
after that without a new version of this spec): **D-D** draft only on UI and Coding standards tabs;
**D-E** one draft at a time; **D-F** AI shortlist 25 modules with `tester_model`; **D-G** PDF shows
line numbers, not code; **D-H** undo one item, saved at once with no report; **D-I** the report job
and the index job never run together.
