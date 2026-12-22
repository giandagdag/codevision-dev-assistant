"""G32 Part 3: Everyone, search results and the result card show the same status pill as Mine."""

import pytest

from agents.da_request_search import RequestRow
from db_table_functions.da_db import open_db
from layouts import da_home_search as hs
from tests.da_tree import all_text, components
from tests.test_da_g29_home_search import EMAIL_TEXT, as_person, make

pytestmark = pytest.mark.usefixtures("published_rulebook")


def row(request_id="CVDA-2026-0001", status="ESCALATION_REQUIRED"):
    return RequestRow(request_id, "A change", status, "01 Dec 2026 10:00", "DEV001",
                      "Dee Tan (DEV001)", True)


def status_cells(table):
    """The Status cell of every body row: the third cell."""
    body = [c for c in components(table, "TableTbody")][0]
    return [tr.children[2] for tr in body.children]


def test_v1_tables_put_a_badge_with_the_note_in_every_status_cell():
    rows = [row(), row("CVDA-2026-0002", "DISCOVERY_CONFIRMED")]
    notes = {"CVDA-2026-0001": "with Sen One"}
    for table in (hs.everyone_table(rows, [], notes), hs._table(rows, notes)):
        cells = status_cells(table)
        assert all([c for c in components(cell, "Badge")] for cell in cells)
        text = all_text(table)
        assert "ESCALATION REQUIRED, with Sen One" in text
        assert "ESCALATION_REQUIRED" not in text and "DISCOVERY_CONFIRMED" not in text


def test_v3_result_card_shows_step_then_a_pill_then_updated():
    card = hs.result_card(row(), {"CVDA-2026-0001": "with Sen One"})
    assert components(card, "Badge")
    text = all_text(card)
    assert "Step:" in text and "ESCALATION REQUIRED, with Sen One" in text
    assert "Updated: 01 Dec 2026 10:00" in text and "ESCALATION_REQUIRED" not in text


@pytest.fixture
def home(make_settings, monkeypatch):
    from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb

    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return cb, settings


def test_v2_one_notes_read_per_draw_and_g32_4_everyone_shows_the_pill(
    home, monkeypatch, tmp_path
):
    cb, settings = home
    request_id = make(settings, monkeypatch, tmp_path, "DEV001", EMAIL_TEXT)
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE da_requests SET status = 'ESCALATION_REQUIRED'")
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")
    calls = []

    def fake_notes(_settings, ids):
        calls.append(list(ids))
        return {request_id: "with Sen One"}

    monkeypatch.setattr(cb, "pill_notes", fake_notes)
    # Everyone view with a search on top: two lists could want notes, one read serves them.
    for query in ("?view=everyone&q=email", "?view=everyone", "?q=email", "?"):
        calls.clear()
        text = all_text(cb.show_page(query, 0))
        assert len(calls) == 1, query
        if "everyone" in query:
            assert request_id in calls[0]
            assert "ESCALATION REQUIRED, with Sen One" in text
            assert "ESCALATION_REQUIRED" not in text
