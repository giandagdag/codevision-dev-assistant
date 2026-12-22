"""What the Refine part of the screen offers at `b_written` (Phase 8 step 13a, tests 8-1/2/12).

Decisions only, no components (rule R12): the layout turns a RefineBox into buttons and a text box.

AS400 picture: the command-key line at the bottom of a 5250 screen. Which keys are lit depends on
the state of the job, and this file decides which ones.
"""

import ast
from dataclasses import dataclass, field

from agents import da_refine_lanes as lanes
from agents import da_refine_owntest as owntest
from agents.da_build_checks import case_ids_from_method, find_test_methods
from agents.da_handoff_flow import NOT_PASSING_LINE, unlock_line
from agents.da_handoff_screen import CS1, CS3, read_screen
from agents.da_refine_checks import (
    cap_message,
    criterion_marks,
    diff_records,
    refine_cap_reached,
)
from agents.da_refine_flow import (
    CHECK_KEY,
    CHECK_LABEL,
    EDIT_STATUSES,
    RESCAN_KEY,
    RESTORE_KEY,
    RESTORE_LABEL,
    EditView,
    FileDiff,
    VersionRow,
    get_edit_view,
    list_versions,
    rescan_label,
)
from agents.da_refine_lanes import get_refine_state
from agents.da_refine_picks import STEP as CONFLICT_STEP
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_approach import read_approach_versions
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_refine import (
    read_all_records,
    read_conflicts,
    read_refines,
    read_test_sets,
)
from db_table_functions.db_tbl_da_requests import get_rulebook_for_request
from pydantic_classes.da_approach_models import ApproachVersion
from pydantic_classes.da_build_models import BuildView, TestRow
from pydantic_classes.da_models import STATUS_NOT_PASSING
from pydantic_classes.da_refine_models import (
    Conflict,
    RecordDiff,
    RefineRow,
    RefineState,
    TestSet,
)
from pydantic_classes.da_request_record_models import RequestRecord

REFINE_PLACEHOLDER = "Tell me what to change or fix, then press Send."
EDIT_HINT = "Edit anything, then click Re-scan."
RESCAN_HINT = "Reads your own edits so the Tester checks them."  # Fix G9 S1


@dataclass
class RefineBox:
    """`offered` False means no Refine controls at all (8-2). When the cap is reached the text box
    is closed and says why, but Re-scan and Check my edits still work (8-12)."""

    offered: bool = False
    text_open: bool = False
    placeholder: str = ""
    # (key, label): Re-scan runs in the browser, the others on the server.
    browser_buttons: list[tuple[str, str]] = field(default_factory=list)
    buttons: list[tuple[str, str]] = field(default_factory=list)
    hint: str = ""
    # Step 16: the line above the buttons, the Send button's wording, the Refine revision the page
    # sends back, and `lane` (a lane step is open: the Refine buttons replace the Build ones).
    note: str = ""
    send_label: str = "Send"
    refine_revision: int = 0
    lane: bool = False
    # The build the browser button "Restore build N" would put back (0 = none chosen yet).
    restore_build: int = 0
    # Buttons drawn greyed (F5: Restore with nothing to restore). No click reaches the server.
    disabled_keys: list[str] = field(default_factory=list)
    # F3: the Refine step of a lane bar, so the page can open the tab the step is about.
    step: str = ""
    # G17: the Part C screen (C-S1/2/3) and the line that belongs under its buttons.
    screen: str = ""
    line: str = ""
    unlock: str = ""  # the open items by id, for the merged line after his own edits
    prefill: str = ""  # G28: text the box starts with (the criterion being changed)


def make_refine_box(
    status: str,
    step: str,
    refine_count: int,
    cap: int,
    mode: str = "picker",
    has_edits: bool = False,
    state: str = "",
) -> RefineBox:
    """Pure rule: Refine is offered only at `b_written` with READY_FOR_REVIEW or NOT_PASSING.
    `state` (G17, C-S1/2/3) hides what does not belong: Re-scan only in C-S1, Run tests only in
    C-S3. Empty keeps the older full set."""
    if step != "b_written" or status not in EDIT_STATUSES:
        return RefineBox()
    capped = refine_cap_reached(refine_count, cap)
    rescan = [(RESCAN_KEY, rescan_label(mode))]
    buttons = [(CHECK_KEY, CHECK_LABEL)] if has_edits else []
    if state:
        rescan = rescan if state == CS1 else []
        buttons = [(CHECK_KEY, CHECK_LABEL)] if state == CS3 else []
    else:
        buttons.append((RESTORE_KEY, RESTORE_LABEL))
    return RefineBox(
        offered=True,
        text_open=not capped,
        placeholder=cap_message(refine_count) if capped else REFINE_PLACEHOLDER,
        browser_buttons=rescan,
        buttons=buttons,
        hint=EDIT_HINT,
        screen=state,
    )


def get_refine_box(settings, request_id: str, status: str, step: str, mode: str) -> RefineBox:
    """Reads the Refine count, the cap and whether re-scanned edits wait, then decides."""
    if step != "b_written" or status not in EDIT_STATUSES:
        return RefineBox()
    state = get_refine_state(settings, request_id)
    count = state.refine_count if state else 0
    cap = get_rulebook_for_request(settings.db_path, request_id).rulebook.policy
    read = read_screen(settings, request_id, status)
    box = make_refine_box(
        status, step, count, cap.refine_max_per_request, mode, bool(read.changed), read.state
    )
    box.line = screen_line(read, status)
    box.unlock = unlock_line(read.blockers) if read.blockers else ""
    return box


def screen_line(read, status: str) -> str:
    """The one line under the buttons for each screen (G17 C-S1 and C-S3)."""
    if read.state == CS3:
        return f"I found your edits in {', '.join(read.changed)}. They are not tested yet."
    if read.state == CS1:
        return NOT_PASSING_LINE if status == STATUS_NOT_PASSING else unlock_line(read.blockers)
    return ""


# --- the Build tab parts (step 13d) ---

# The demo's "How your edits are protected" card, worded as built.
PROTECTION_RULES = [
    "Before every write the app checks that your files are the ones it expects. If not, it stops "
    "and says Re-scan first.",
    "A rebuild starts from the text you scanned and changes only the lines it needs.",
    "If the AI's change touches or sits next to your lines, you pick Keep mine or Take the AI's "
    "for each place. Nothing is written until you have picked.",
    "Every version is kept. You can put back a whole earlier set with Restore.",
]
LANE_WORDS = {"requirement": "requirement", "bug": "bug", "approach": "approach"}


@dataclass
class RefineBuildPanel:
    """Extra parts of the Build tab: his edits side by side, conflicts, Versions, the Refine tag."""

    tag: str = ""
    diffs: list[FileDiff] = field(default_factory=list)
    not_tested_line: str = ""
    only_planned_line: str = ""
    conflicts: list[Conflict] = field(default_factory=list)
    versions: list[VersionRow] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)


def refine_tag(rows: list[RefineRow], build_number: int) -> str:
    """Pure rule: "Refine 2: bug" for the build a Refine produced, else empty."""
    for row in reversed(rows):
        if row.build_number == build_number and row.chosen_lane:
            return f"Refine {row.refine_number}: {LANE_WORDS.get(row.chosen_lane, row.chosen_lane)}"
    return ""


def get_refine_build_panel(settings, request_id: str, build: BuildView) -> RefineBuildPanel:
    step = build.state.step
    number = build.state.build_number
    edits = get_edit_view(settings, request_id) if step == "b_written" else EditView()
    with open_db(settings.db_path) as conn:
        tag = refine_tag(read_refines(conn, request_id), number)
        conflicts = read_conflicts(conn, request_id, number) if step == CONFLICT_STEP else []
    versions = list_versions(settings, request_id) if step == "b_written" else []
    return RefineBuildPanel(
        tag=tag,
        diffs=edits.diffs,
        not_tested_line=edits.not_tested_line,
        only_planned_line=edits.only_planned_line if edits.diffs else "",
        conflicts=conflicts,
        versions=versions,
        rules=PROTECTION_RULES if step in ("b_written", CONFLICT_STEP) else [],
    )


# --- tags on the Tests tab (step 13c) ---


def _method_docs(text: str) -> dict[str, str]:
    """case id -> first line of the test method's docstring."""
    docs: dict[str, str] = {}
    try:
        methods = find_test_methods(ast.parse(text))
    except SyntaxError:
        return docs
    for name, method in methods.items():
        ids = case_ids_from_method(name)
        if ids:
            docs[ids[0]] = (ast.get_docstring(method) or "").split("\n")[0]
    return docs


def _row_tag(row: TestRow, new_ids: set[str]) -> str:
    if row.yours:
        return "Yours"
    return "New" if row.test_id in new_ids else ""


PENDING_TEXT = {
    owntest.STEP_OWN_FAILS: "Fails today, waiting for your choice",
    owntest.STEP_OWN_CONFIRM: "Passes today, waiting for your choice",
}


def pending_row(state: RefineState | None) -> TestRow | None:
    """F1: the new test case waiting for his choice, read from the Refine state (nothing stored)."""
    if state is None or state.repro is None or state.step not in PENDING_TEXT:
        return None
    return TestRow(
        test_id=state.repro.case_id,
        criterion_id=state.repro.criterion_id,
        tag="Yours",
        description=state.repro.expect,
        pending=PENDING_TEXT[state.step],
    )


def tag_tests(
    build: BuildView,
    new_ids: set[str],
    yours_ids: set[str],
    test_sets: list[TestSet],
    pending: TestRow | None = None,
) -> BuildView:
    """Pure rule: New (requirement lane), Bug (repro test) or Yours on every test, repro and
    own tests that live only in the appended test sets get a row too, and a line says which test
    set version and approach version the list belongs to. `pending` (a new case waiting for his
    choice) is the last row."""
    rows = [row.model_copy(update={"tag": _row_tag(row, new_ids)}) for row in build.tests]
    if not test_sets:
        return build.model_copy(update={"tests": _with_pending(rows, pending)})
    latest = test_sets[-1]
    docs = _method_docs(latest.text)
    results = {row.test_id: row.result for row in build.tests}
    seen = {row.test_id for row in rows}
    for item in test_sets:
        for case_id in item.added_case_ids:
            if case_id in seen:
                continue
            seen.add(case_id)
            rows.append(
                TestRow(
                    test_id=case_id,
                    criterion_id="",
                    tag="Yours" if case_id in yours_ids else "Bug",
                    description=docs.get(case_id, ""),
                    result=results.get(case_id, ""),
                )
            )
    note = f"Test set version {latest.test_set_version}, approach version {latest.approach_version}"
    return build.model_copy(update={"tests": _with_pending(rows, pending), "tests_note": note})


def _with_pending(rows: list[TestRow], pending: TestRow | None) -> list[TestRow]:
    if pending is None or any(row.test_id == pending.test_id for row in rows):
        return rows
    return [*rows, pending]


def get_tagged_build(settings, request_id: str, build: BuildView, plan) -> BuildView:
    """Reads the test sets and the audit trail, then tags. `plan` is the saved test plan or None."""
    new_ids = {case.test_id for case in plan.cases if case.new} if plan else set()
    with open_db(settings.db_path) as conn:
        test_sets = read_test_sets(conn, request_id)
    events = list_audit_events(settings.db_path, request_id) if test_sets else []
    yours = {e.details.get("case") for e in events if e.event_type == "own_test_added"}
    pending = pending_row(get_refine_state(settings, request_id))
    return tag_tests(build, new_ids, yours, test_sets, pending)


# --- version history for the Summary and Approach tabs (step 13b) ---


@dataclass
class DraftRow:
    """One criterion of the draft. `tag`: "new", "changed", "removed" or "" (unchanged)."""

    criterion_id: str
    tag: str
    text: str
    old_text: str = ""


@dataclass
class VersionHistory:
    """Record diffs and the approach versions. Empty when nothing was refined."""

    diffs: list[RecordDiff] = field(default_factory=list)
    marks: dict[str, list[str]] = field(default_factory=dict)
    # (approach version, source, record version)
    approaches: list[tuple[int, str, int]] = field(default_factory=list)
    # F2: the draft v(N+1) shown at the checkpoint, before Confirm. 0 = no draft.
    draft_version: int = 0
    draft: list[DraftRow] = field(default_factory=list)


DRAFT_TAG_WORDS = {"new": "New in v{n} (not saved yet)", "changed": "Changed", "removed": "Removed"}


def make_draft(old: RequestRecord, pending: RequestRecord) -> tuple[int, list[DraftRow]]:
    """Pure rule: the criteria of the draft in order, each tagged, then the removed ones."""
    diff = diff_records(old, pending)
    by_id = {item.id: item for item in diff.criteria}
    rows = []
    for criterion in pending.acceptance_criteria:
        item = by_id.get(criterion.id)
        text = lanes.criterion_words(criterion.model_dump())
        tag = {"added": "new", "changed": "changed"}.get(item.change if item else "", "")
        old_text = lanes.criterion_words(item.old) if item and item.change == "changed" else ""
        rows.append(DraftRow(criterion.id, tag, text, old_text))
    rows += [
        DraftRow(item.id, "removed", lanes.criterion_words(item.old))
        for item in diff.criteria
        if item.change == "removed"
    ]
    return diff.to_version, rows


def make_history(records: list[RequestRecord], approaches: list[ApproachVersion]) -> VersionHistory:
    """Pure rule: one diff for each step from a record version to the next."""
    diffs = [diff_records(old, new) for old, new in zip(records, records[1:], strict=False)]
    listed = [(a.approach_version, a.source, a.record_version) for a in approaches]
    return VersionHistory(
        diffs=diffs,
        marks=criterion_marks(diffs),
        approaches=listed,
    )


def get_history(settings, request_id: str) -> VersionHistory:
    with open_db(settings.db_path) as conn:
        records = read_all_records(conn, request_id)
        history = make_history(records, read_approach_versions(conn, request_id))
    state = get_refine_state(settings, request_id)
    if records and state and state.step == lanes.STEP_REQ_CHECKPOINT and state.pending_record:
        history.draft_version, history.draft = make_draft(records[-1], state.pending_record)
    return history
