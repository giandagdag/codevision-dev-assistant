"""Fix G15 L3 (Python side, G15-2): a page part that throws shows a DA-E line in its place."""

import pytest

from agents.da_part_guard import guarded
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from db_table_functions.da_db import DatabaseBusyError
from tests.da_old_shapes import passing_check_with_a_must_fix

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _boom(*_):
    raise RuntimeError("bad part")


def test_guard_returns_none_and_adds_a_notice():
    notices: list[str] = []
    assert guarded("Thing", _boom, 1, notices=notices, let_through=()) is None
    assert len(notices) == 1 and "Thing" in notices[0] and "DA-E-" in notices[0]


def test_guard_lets_the_named_errors_through():
    with pytest.raises(DatabaseBusyError):
        guarded("T", lambda: (_ for _ in ()).throw(DatabaseBusyError("x")),
                notices=[], let_through=(DatabaseBusyError,))


def test_a_throwing_history_part_leaves_the_rest_of_the_page(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)
    monkeypatch.setattr(cb, "get_history", _boom)

    page = cb.show_page(f"?request={request_id}", 0, "/")

    assert "DA-E-" in str(page) and "History" in str(page)
    assert "Back to Home" not in str(page)  # not the whole-page error: the rest still drew
