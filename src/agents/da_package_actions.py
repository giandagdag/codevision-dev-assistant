"""Fix G13 K4: what an Admin does with a "package install" escalation.

"Installed, check again" reads the server's package list fresh; when every package asked for is
there, the request goes back to its step. "Not allowed" returns the request with the reason; the
question stays open for the developer. AS400 picture: the operator confirms the library was added
to the library list, and the job is released.
"""

from datetime import UTC, datetime

from agents.da_escalation_return import restore_flow_steps, return_status_for
from agents.da_installed_packages import allowed, check_again
from agents.da_package_question import BUILD_ASK, add_issue
from agents.da_rule_exception_actions import NOTE_MESSAGE
from agents.da_senior_actions import (
    NOTE_MAX_CHARS,
    SeniorActionError,
    _audit,
    _open_row,
    _say,
    _write,
)
from db_table_functions.db_tbl_da_escalation import update_escalation
from db_table_functions.db_tbl_da_requests import update_request
from db_table_functions.db_tbl_da_rulebook import active_version_on
from db_table_functions.db_tbl_da_understand import read_session, save_session
from pydantic_classes.da_escalation_models import EscalationRow
from pydantic_classes.da_models import STATUS_ESCALATION

INSTALLED_LABEL = "Installed, check again"
NOT_ALLOWED_LABEL = "Not allowed"
NOT_A_PACKAGE_ASK = "This escalation is not a package install request."


def installed_check_again(
    settings, escalation_id: int, base_revision: int, admin_id: str, note: str,
    now: datetime | None = None,
) -> str:  # fmt: skip
    """Re-read the server list. Returns the green line; raises when a package is still missing."""
    clean = _clean(note)
    check_again(settings)  # forget the cached list so the read below is fresh
    now = now or datetime.now(UTC)
    with _write(settings.db_path) as conn:
        row = _open_row(conn, escalation_id, base_revision)
        names = _names(row)
        active = active_version_on(conn)
        policy = active.rulebook.policy if active else None
        missing = [n for n in names if policy is None or not allowed(n, policy)]
        if missing:  # nothing changes: the row stays open
            raise SeniorActionError(f"Still not installed: {', '.join(missing)}.")
        _close(conn, row, base_revision, admin_id, clean, now)
        _audit(conn, row, "package_install_done", admin_id, {"packages": ", ".join(names)}, now)
        _say(conn, row, admin_id, f"Installed on the server: {', '.join(names)}. {clean}", now)
        if any(ask.criterion != BUILD_ASK for ask in row.package_asks):
            _back_to_check(conn, row.request_id, now)  # a build-stage ask has no check to redo
    return f"Installed: {', '.join(names)}"


def package_not_allowed(
    settings, escalation_id: int, base_revision: int, admin_id: str, note: str,
    now: datetime | None = None,
) -> str:  # fmt: skip
    """Refuse the install. The developer gets the question again, with the reason in the chat."""
    clean = _clean(note)
    now = now or datetime.now(UTC)
    with _write(settings.db_path) as conn:
        row = _open_row(conn, escalation_id, base_revision)
        names = _names(row)
        _close(conn, row, base_revision, admin_id, clean, now)
        _audit(conn, row, "package_install_refused", admin_id, {"packages": ", ".join(names)}, now)
        _say(conn, row, admin_id, f"Not allowed on the server ({', '.join(names)}): {clean}", now)
        active = active_version_on(conn)
        if active is not None:  # K4: after a build stop the developer gets the question again
            for ask in row.package_asks:
                if ask.criterion == BUILD_ASK:
                    add_issue(conn, row.request_id, ask.rule.removeprefix("LIB:"),
                              active.rulebook.policy, now)  # fmt: skip
    return f"Refused: {', '.join(names)}"


def _clean(note: str) -> str:
    clean = " ".join((note or "").split())
    if not 1 <= len(clean) <= NOTE_MAX_CHARS:
        raise SeniorActionError(NOTE_MESSAGE)
    return clean


def _names(row: EscalationRow) -> list[str]:
    if not row.package_asks:
        raise SeniorActionError(NOT_A_PACKAGE_ASK)
    return [a.rule.removeprefix("LIB:") for a in row.package_asks]


def _close(conn, row: EscalationRow, base_revision: int, admin_id: str, note: str, now) -> None:
    """Settle only the package reason; other reasons on the same row keep it open (rule X1)."""
    triggers = [name for name in row.triggers if name != "package_install"]
    if triggers:
        mine = {f"Please install {a.rule.removeprefix('LIB:')} on the server. "
                f"Needed by {a.criterion}: {a.reason}" for a in row.package_asks}  # fmt: skip
        reasons = [text for text in row.reasons if text not in mine]
        item = row.open_item if row.open_item not in mine else (reasons[0] if reasons else "")
        rest = row.model_copy(
            update={"triggers": triggers, "reasons": reasons, "open_item": item, "package_asks": []}
        )
        update_escalation(conn, rest, base_revision, now)
        return
    done = {"outcome": "returned", "close_note": note, "closed_by": admin_id}
    closed = row.model_copy(update=done)
    update_escalation(conn, closed, base_revision, now)
    target, _note = return_status_for(conn, row)
    update_request(conn, row.request_id, now=now, status=target)
    _audit(conn, row, "status_changed", admin_id, {"from": STATUS_ESCALATION, "to": target}, now)
    restore_flow_steps(conn, row.request_id, target, now)


def _back_to_check(conn, request_id: str, now: datetime) -> None:
    """Like an approved exception: Proceed again re-checks all, and the package now passes."""
    session = read_session(conn, request_id)
    if session is not None:
        session.step = "checkpoint"
        session.rule_check_for = ""  # the old check named the package as missing: read it again
        save_session(conn, session, session.revision, now)
