"""Fix G13 K3: a package the build cannot use becomes a popup question.

Like a CHKOBJ that fails in a CL program: the job stops at that point, and the operator is asked
what to do. Here the build stops (Layer A refused the same package twice, or the tests could not
load for a missing package), this module notes the package on the request's session, and the popup
asks: use an installed alternative, ask an Admin to install it, or ask for help. No AI call: the
alternative comes from the design-advice check that already ran (`advice_open`).
"""

import sqlite3
from datetime import UTC, datetime

from agents.da_installed_packages import allowed
from da_logging import get_logger
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_requests import get_rulebook_for_request
from db_table_functions.db_tbl_da_understand import read_session, save_session
from pydantic_classes.da_request_record_models import PackageIssue, UnderstandSession

logger = get_logger(__name__)

BUILD_ASK = "Build"  # the "criterion" of an install ask made after a build stopped


def session_or_none(conn, request_id: str) -> UnderstandSession | None:
    """The request's session; None when it has none or the table is not there (a bare build)."""
    try:
        return read_session(conn, request_id)
    except sqlite3.OperationalError:
        return None


def _same(left: str, right: str) -> bool:
    return left.strip().lower().replace("-", "_") == right.strip().lower().replace("-", "_")


def alternative_for(session: UnderstandSession, name: str, policy) -> str:
    """An installed package the design-advice check suggested instead of `name`, or "". Only a
    name the server allows (installed or standard library, not blocked) is ever returned."""
    for item in session.advice_open:
        if _same(item.asked, name) and allowed(item.suggest, policy):
            return item.suggest
    return ""


def ask_about_package(settings, request_id: str, name: str, now: datetime | None = None) -> bool:
    """Put the question for `name` on the session. True when it is open now. A request with no
    session (nothing to show the popup on) or a name already asked leaves things as they are.
    Never raises: the build has stopped with its own sentence already."""
    now = now or datetime.now(UTC)
    try:
        policy = get_rulebook_for_request(settings.db_path, request_id).rulebook.policy
        with open_db(settings.db_path) as conn:
            return add_issue(conn, request_id, name, policy, now)
    except Exception:  # noqa: BLE001 - a failed note must not hide the build's own stop
        logger.exception("The package question could not be saved (request %s).", request_id)
        return False


def add_issue(conn, request_id: str, name: str, policy, now: datetime) -> bool:
    """Open the question for `name` on the session (once). False when the request has no session.
    It restarts the popup, which is safe here: nothing else is open once a build has begun."""
    session = read_session(conn, request_id)
    if session is None:
        return False
    if any(_same(i.name, name) for i in session.package_issues):
        return True
    issue = PackageIssue(name=name, alternative=alternative_for(session, name, policy))
    session.package_issues = [*session.package_issues, issue]
    session.popup_index, session.popup_open = 0, True
    session.question_answers = []
    save_session(conn, session, session.revision, now)
    return True
