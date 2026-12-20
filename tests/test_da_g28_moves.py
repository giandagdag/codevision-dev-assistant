"""Fix G28 C2 (G28-9): the "Change the criterion" moves (the three of the spec and the two
back) exist only behind one keyword, and no code path but agents/da_criterion_change.py
may pass it."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_requests import create_request, get_request, update_request
from pydantic_classes.da_models import (
    ALLOWED_MOVES,
    CRITERION_CHANGE_MOVES,
    STATUSES,
    StatusMoveError,
    check_status_move,
)

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
THREE = [
    ("APPROACH_PROPOSED", "CLARIFICATION_IN_PROGRESS"),
    ("READY_TO_BUILD", "CLARIFICATION_IN_PROGRESS"),
    ("CONFIRMED_FOR_DISCOVERY", "DISCOVERY_CONFIRMED"),
    # #192 item 1 (Gian, Option A): the two ways back, used only by Cancel the change
    ("CLARIFICATION_IN_PROGRESS", "APPROACH_PROPOSED"),
    ("CLARIFICATION_IN_PROGRESS", "READY_TO_BUILD"),
]

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _request_at(db_path, status):
    request = create_request(db_path, "Username check", "dev-0001", now=NOW)
    with open_db(db_path) as conn:  # set the status directly: the test is about the next move
        conn.execute("UPDATE da_requests SET status = ?", (status,))
    return request.request_id


def _move(db_path, request_id, status, **flags):
    with open_db(db_path) as conn:
        return update_request(conn, request_id, now=NOW, status=status, **flags)


def test_the_table_holds_exactly_the_five_moves():
    pairs = {(old, new) for old, targets in CRITERION_CHANGE_MOVES.items() for new in targets}

    assert pairs == set(THREE)
    assert not pairs & {(o, n) for o, ts in ALLOWED_MOVES.items() for n in ts}


@pytest.mark.parametrize(("old", "new"), THREE)
def test_each_move_is_refused_without_the_keyword_and_works_with_it(db_path, old, new):
    request_id = _request_at(db_path, old)

    with pytest.raises(StatusMoveError, match=f"cannot move from {old} to {new}"):
        _move(db_path, request_id, new)
    assert get_request(db_path, request_id).status == old

    assert _move(db_path, request_id, new, criterion_change=True).status == new


def test_the_keyword_opens_no_other_move():
    allowed_with = {
        (old, new)
        for old in STATUSES
        for new in STATUSES
        if new != old and _accepts(old, new)
    }
    normal = {(o, n) for o, ts in ALLOWED_MOVES.items() for n in ts}

    assert allowed_with - normal == set(THREE)


def _accepts(old, new):
    try:
        check_status_move(old, new, criterion_change=True)
    except StatusMoveError:
        return False
    return True


def test_only_the_criterion_change_module_passes_the_keyword():
    src = Path(__file__).resolve().parent.parent / "src"
    users = [
        path.name
        for path in src.rglob("*.py")
        if "criterion_change=True" in path.read_text(encoding="utf-8")
    ]

    assert set(users) <= {"da_criterion_change.py"}
