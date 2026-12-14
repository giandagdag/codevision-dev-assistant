"""The Handoff actions the screen calls (Phase 10 spec sections 2 to 4).

Same pattern as Build and Refine: read with no lock, the browser's file read happens outside any
transaction, then ONE write transaction holds the state, the rows, the audit events and the chat
lines together (rule B3). Handoff has its own revision for the stale-window check.

AS400 picture: the promotion request. First the clerk ticks the checklist (ready_for_handoff),
then compares the member in the library with the one that was tested (final_check), and only
then is the object promoted and locked.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from agents.da_build_flow import BuildTx, _save, _save_prescan
from agents.da_escalation_flow import escalate as open_escalation
from agents.da_escalation_flow import request_triggers
from agents.da_escalation_triggers import get_help
from agents.da_handoff_checks import compare_fingerprints, findings_check, fingerprints_from_facts
from agents.da_handoff_facts import gather_summary_facts
from agents.da_handoff_summary import build_summary
from agents.da_tester_flow import DONE_STEPS, get_tester_view
from agents.da_understand_flow import open_new_request
from db_table_functions.da_db import begin_write, open_db
from db_table_functions.db_tbl_da_approach import read_approach_state, save_approach_state
from db_table_functions.db_tbl_da_audit import ensure_audit_table, insert_audit_event
from db_table_functions.db_tbl_da_build import (
    ensure_build_tables,
    read_build_revision,
    read_build_state,
)
from db_table_functions.db_tbl_da_enhance import ensure_enhance_tables
from db_table_functions.db_tbl_da_handoff import (
    HandoffLockedError,
    get_last_tested_fingerprints,
    insert_handoff,
    read_handoff,
    read_handoff_state,
    refuse_if_locked,
    save_handoff_state,
)
from db_table_functions.db_tbl_da_refine import read_tested
from db_table_functions.db_tbl_da_requests import (
    get_rulebook_for_request,
    read_request,
    update_request,
)
from db_table_functions.db_tbl_da_rulebook import ensure_rulebook_tables
from db_table_functions.db_tbl_da_understand import (
    STALE_MESSAGE,
    StaleRevisionError,
    UnderstandError,
    add_message,
    ensure_understand_tables,
)
from db_table_functions.db_tbl_da_workspace import ensure_workspace_tables, read_workspace_state
from pydantic_classes.da_handoff_models import (
    ESCALATION_OPEN_MESSAGE,
    HandoffRow,
    HandoffState,
    HandoffView,
)
from pydantic_classes.da_models import (
    STATUS_ESCALATION,
    STATUS_HANDED_OFF,
    STATUS_NOT_PASSING,
    STATUS_READY_FOR_REVIEW,
    Request,
)
from pydantic_classes.da_workspace_models import FolderFacts

READY_LABEL = "Ready for handoff"
HELP_LABEL = "Get help"
ESCALATED_PREFIX = "Escalated in Handoff: "
NOT_PASSING_LINE = "Handoff needs a passing build. Refine, or Get help."
HANDOFF_LOCKED_LINE = "Handoff unlocks when {items} {verb} {action}."  # G17 C-S1
HANDOFF_HINT = "Last step: checks your folder still matches the tested version, then hands off."
UPLOAD_HANDOFF_HINT = "Asks you to upload your folder."  # download mode (C8)
FOLDER_DIFFERS_LINE = (
    "Your folder differs from the last test: {files}. Run tests on your changes or discard them."
)
FOLDER_UNREAD_LINE = (
    "Your folder differs from the last test: {files} is missing or too big to read. "
    "Put the file back (or make it smaller), then press Ready for handoff again."
)
# Older rows may still sit at h_checking or h_blocked_folder; they open like h_start (G17).
HANDOFF_OPEN_STEPS = ("h_start", "h_blocked_findings", "h_checking", "h_blocked_folder")
NOT_READY_MESSAGE = "Handoff is only possible when the request is READY FOR REVIEW."
WRONG_STEP_MESSAGE = "That is not possible at this step of the Handoff."
DONE_LINE = (
    "Handed off. The request is locked. Copy the PR summary from the Audit tab into your pull "
    "request."
)
CLONE_TEXT = (
    "Commit the changed files from your folder and open the pull request in Bitbucket. Paste the "
    "summary from the Audit tab into the PR description."
)
ZIP_TEXT = (
    "Upload the files listed under Files in the summary to the Bitbucket branch and open the pull "
    "request. Paste the summary into the PR description."
)
SENIOR_TEXT = " Add {senior} as a reviewer."


class HandoffError(UnderstandError):
    """A Handoff action that is not possible now (the message is shown to the developer)."""


# --- reading ---


def get_handoff_view(settings, request_id: str) -> HandoffView:
    """Everything the screen needs about Handoff, read with no lock."""
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)
        conn.execute("BEGIN")
        request = read_request(conn, request_id)
        state = read_handoff_state(conn, request_id) or HandoffState(request_id=request_id)
        row = read_handoff(conn, request_id)
    status = request.status if request else ""
    return HandoffView(
        state=state,
        handoff=row,
        can_start=status == STATUS_READY_FOR_REVIEW
        and state.step in ("h_start", "h_blocked_findings"),
        locked=status == STATUS_HANDED_OFF,
    )


def get_open_fixes(settings, request_id: str) -> list:
    """G17: the same guard `ready_for_handoff` runs, read with no lock so the screen can decide
    which buttons to draw (C-S1 when anything is open)."""
    report = get_tester_view(settings, request_id)
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)
        conn.execute("BEGIN")
        build = read_build_state(conn, request_id)
    finished = build is not None and build.step in DONE_STEPS
    return findings_check(report.label, report.rows, finished)


def unlock_line(blockers: list) -> str:
    """The line under the buttons in C-S1: the open items by id, or a label blocker's own text."""
    ids = [item.finding_id for item in blockers if item.finding_id]
    if not ids:
        return blockers[0].text if blockers else NOT_PASSING_LINE
    names = ids[0] if len(ids) == 1 else ", ".join(ids[:-1]) + " and " + ids[-1]
    only_should = all(item.kind == "should_fix" for item in blockers if item.finding_id)
    return HANDOFF_LOCKED_LINE.format(
        items=names,
        verb="is" if len(ids) == 1 else "are",
        action="fixed or accepted" if only_should else "fixed",
    )


# --- actions ---


def ready_for_handoff(
    settings,
    request_id: str,
    base_revision: int,
    facts: FolderFacts,
    build_revision: int,
    now: datetime | None = None,
) -> HandoffState:
    """G17 C6: Ready for handoff in one step (it was Ready, then Check my folder).

    `facts` is what the browser read from the planned files. ONE transaction runs (1) the findings
    guard: open fixes are refused with the old chat line and audit event, then (2) the compare with
    the last tested text. Equal: hand off (PR summary, status, audit, chat). Different: the
    differing text is saved as scanned edits, exactly as a Re-scan does, and the screen shows
    "Your edits found". `base_revision` is the Handoff state's, `build_revision` the Build's."""
    now = now or datetime.now(UTC)
    report = get_tester_view(settings, request_id)  # read before the write lock opens
    policy = get_rulebook_for_request(settings.db_path, request_id).rulebook.policy
    with _write(settings.db_path) as conn:
        request = _require_open(conn, request_id)
        state = _load_state(conn, request_id, base_revision)
        _require_ready(request)
        if state.step not in HANDOFF_OPEN_STEPS:
            raise HandoffError(WRONG_STEP_MESSAGE)
        _refuse_if_escalated(conn, request_id)
        build = read_build_state(conn, request_id)
        if read_build_revision(conn, request_id) != build_revision:
            raise StaleRevisionError(STALE_MESSAGE)
        finished = build is not None and build.step in DONE_STEPS
        blockers = findings_check(report.label, report.rows, finished)
        _say(conn, request_id, "developer", READY_LABEL, now)
        if blockers:
            insert_audit_event(
                conn, request_id, "system", "handoff_blocked",
                {"blockers": [item.text for item in blockers]}, now,
            )  # fmt: skip
            _say(conn, request_id, "assistant", "\n".join(item.text for item in blockers), now)
            changes = {"step": "h_blocked_findings", "blockers": blockers, "checks": []}
            return save_handoff_state(conn, state.model_copy(update=changes), base_revision, now)
        expected = get_last_tested_fingerprints(conn, request_id)
        approach = read_approach_state(conn, request_id)
        planned = _planned_paths(conn, request_id, expected)
        checks = compare_fingerprints(planned, fingerprints_from_facts(facts), expected)
        differing = [item.path for item in checks if item.result != "equal"]
        insert_audit_event(
            conn, request_id, "system", "handoff_checked",
            {"result": "blocked" if differing else "equal", "paths": len(checks)}, now,
        )  # fmt: skip
        if differing:
            _save_his_edits(conn, request, build, build_revision, facts, now)
            line = _differs_line(differing, facts)
            _say(conn, request_id, "assistant", line, now)
            changes = {"step": "h_start", "blockers": [], "checks": []}
            return save_handoff_state(conn, state.model_copy(update=changes), base_revision, now)
        return _hand_off(
            conn, request, state, base_revision, checks, approach,
            policy.handoff_summary_max_chars, now,
        )  # fmt: skip


def _differs_line(differing: list[str], facts: FolderFacts) -> str:
    """The advice names buttons only when an edit was really saved (they show only then). A file
    that is missing or too big to read is never saved, so it gets its own words."""
    readable = {item.path for item in facts.files if item.exists and item.text is not None}
    saved = [path for path in differing if path in readable]
    unread = [path for path in differing if path not in readable]
    parts = []
    if saved:
        parts.append(FOLDER_DIFFERS_LINE.format(files=", ".join(saved)))
    if unread:
        parts.append(FOLDER_UNREAD_LINE.format(files=", ".join(unread)))
    return " ".join(parts)


def _save_his_edits(conn, request, build, build_revision, facts, now) -> None:
    """The differing text becomes `scanned` rows in the same transaction, as a Re-scan would."""
    tx = BuildTx(conn, request, build, now)
    changed = _save_prescan(tx, build.approach_version, facts)
    tx.audit("developer", "rescan", {"changed": changed, "from": "ready_for_handoff"})
    tx.set()  # the Build revision goes up, so an old window is refused
    _save(tx, build_revision)


def start_follow_up(
    settings, request_id: str, developer_id: str, now: datetime | None = None
) -> Request:
    """A new request that follows a handed-off one. Only the link is kept (nothing is copied)."""
    now = now or datetime.now(UTC)
    with _write(settings.db_path) as conn:
        old = read_request(conn, request_id)
        if old is None or old.status != STATUS_HANDED_OFF:
            raise HandoffError("A follow-up can only start from a handed-off request.")
        title = f"Follow-up to {old.title}"[:200]
        opening = f"This follows {request_id}: {old.title}"
        new = open_new_request(conn, developer_id, opening, now, title, request_id)
        insert_audit_event(
            conn, request_id, "developer", "follow_up_started", {"new_request": new.request_id}, now
        )
        insert_audit_event(
            conn, new.request_id, "system", "follow_up_started", {"follows": request_id}, now
        )
        return new


def request_help(
    settings, request_id: str, base_revision: int, now: datetime | None = None
) -> HandoffState:
    """Get help inside Handoff (H7): ESCALATION_REQUIRED, open item `Escalated in Handoff: ...`."""
    now = now or datetime.now(UTC)
    with _write(settings.db_path) as conn:
        request = _require_open(conn, request_id)
        state = _load_state(conn, request_id, base_revision)
        _require_ready(request)
        approach = read_approach_state(conn, request_id)
        if approach is None:
            raise HandoffError("There is no approach to escalate.")
        open_item = f"{ESCALATED_PREFIX}{state.step}"
        _say(conn, request_id, "developer", HELP_LABEL, now)
        decision = get_help(request_triggers(conn, request_id), "Handoff", state.step)
        if open_escalation(conn, request_id, decision, now, open_item).switched_off:
            return state  # D-I: the buttons stay, nothing moves
        revision = approach.revision
        approach.step = "escalated"
        approach.open_item = open_item
        save_approach_state(conn, approach, revision, now)
        insert_audit_event(
            conn, request_id, "developer", "escalated",
            {"step": state.step, "open_item": open_item}, now,
        )  # fmt: skip
        _move(conn, request, STATUS_ESCALATION, now)
        _say(conn, request_id, "assistant", "A senior developer will pick this up.", now)
        reset = state.model_copy(update={"step": "h_start", "blockers": [], "checks": []})
        return save_handoff_state(conn, reset, base_revision, now)


# --- helpers ---


def _hand_off(conn, request, state, base_revision, checks, approach, max_chars, now):
    request_id = request.request_id
    facts = gather_summary_facts(conn, request_id)
    text = build_summary(facts, max_chars)
    tested = read_tested(conn, request_id)
    insert_handoff(
        conn,
        HandoffRow(
            request_id=request_id,
            record_version=facts.record_version,
            approach_version=approach.accepted_approach_version if approach else 0,
            last_tested_build=facts.build_number,
            last_tested_kind=tested["last_tested_kind"] or "build",
            summary_text=text,
            handed_off_by=request.developer_id,
        ),
        now,
    )
    _move(conn, request, STATUS_HANDED_OFF, now)
    insert_audit_event(
        conn, request_id, "developer", "handed_off",
        {"build": facts.build_number, "summary_chars": len(text)}, now,
    )  # fmt: skip
    senior = facts.named_senior if facts.zones else ""  # named only when a flagged zone exists
    _say(conn, request_id, "assistant", done_text(conn, request_id, senior), now)
    changes = {"step": "h_done", "blockers": [], "checks": checks}
    return save_handoff_state(conn, state.model_copy(update=changes), base_revision, now)


def done_text(conn: sqlite3.Connection, request_id: str, named_senior: str = "") -> str:
    """The chat text at h_done (spec section 6): a Git clone and a ZIP copy get different next
    steps. No Git command is shown or run. The folder kind comes from the Phase 5 check."""
    workspace = read_workspace_state(conn, request_id)
    check = workspace.last_check if workspace is not None else None
    if check is not None and check.has_git:
        next_step = CLONE_TEXT
    else:
        next_step = ZIP_TEXT
    senior = SENIOR_TEXT.format(senior=named_senior) if named_senior else ""
    return f"{DONE_LINE}\n{next_step}{senior}"


def _move(conn: sqlite3.Connection, request: Request, status: str, now: datetime) -> Request:
    moved = update_request(conn, request.request_id, now=now, status=status)
    insert_audit_event(
        conn, request.request_id, "system", "status_changed",
        {"from": request.status, "to": status}, now,
    )  # fmt: skip
    return moved


def _planned_paths(conn, request_id: str, expected: dict[str, str]) -> list[str]:
    """The planned files (R1: planned files only), in plan order. Falls back to the tested files
    when there is no accepted approach row."""
    from agents.da_handoff_facts import _accepted_approach

    approach = _accepted_approach(conn, request_id)
    if approach is None:
        return sorted(expected)
    return [item.path for item in approach.plan.files]


def _refuse_if_escalated(conn: sqlite3.Connection, request_id: str) -> None:
    """H6: an open escalation blocks Handoff. The table may not exist in a database made before
    Phase 10 and not yet opened by a build, so look first."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'da_escalations'"
    ).fetchone()
    if exists is None:
        return
    row = conn.execute(
        "SELECT 1 FROM da_escalations WHERE request_id = ? AND outcome = 'open'", (request_id,)
    ).fetchone()
    if row is not None:
        raise HandoffError(ESCALATION_OPEN_MESSAGE)


def _require_open(conn: sqlite3.Connection, request_id: str) -> Request:
    request = read_request(conn, request_id)
    if request is None:
        raise HandoffError(f"Request {request_id} does not exist.")
    refuse_if_locked(conn, request_id)
    return request


def _require_ready(request: Request) -> None:
    if request.status == STATUS_NOT_PASSING:
        raise HandoffError(NOT_PASSING_LINE)
    if request.status != STATUS_READY_FOR_REVIEW:
        raise HandoffError(NOT_READY_MESSAGE)


def _load_state(conn: sqlite3.Connection, request_id: str, base_revision: int) -> HandoffState:
    state = read_handoff_state(conn, request_id)
    if (state.revision if state else 0) != base_revision:
        raise StaleRevisionError(STALE_MESSAGE)
    return state or HandoffState(request_id=request_id)


def _say(conn, request_id: str, speaker, text: str, now: datetime) -> None:
    add_message(conn, request_id, speaker, text, now)


@contextmanager
def _write(db_path) -> Iterator[sqlite3.Connection]:
    with open_db(db_path) as conn:
        # Tables first: setting up a table ends any open transaction.
        ensure_rulebook_tables(conn)
        ensure_audit_table(conn)
        ensure_understand_tables(conn)  # a follow-up request opens with a form session
        ensure_workspace_tables(conn)
        ensure_build_tables(conn)
        ensure_enhance_tables(conn)
        begin_write(conn)
        yield conn


__all__ = ["HandoffError", "HandoffLockedError"]
