"""Fix G51: a "Change an existing program" request never gets the card 1 offer to switch to Enhance,
and no text on the screen names a build phase. Made-up data, the fake AI, no browser."""

from datetime import UTC, datetime

import pytest

from agents import da_enhance_flow as enhance
from agents import da_understand_flow as understand
from agents.da_search_index import FakeSearchIndex, IndexData, IndexPiece
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import insert_audit_event, list_audit_events
from db_table_functions.db_tbl_da_understand import get_session, list_messages
from layouts import da_developer_assistant_page as page
from pydantic_classes.da_workspace_models import FileFact
from tests import da_play
from tests.da_tree import by_id

pytestmark = pytest.mark.usefixtures("published_rulebook")

LIMITS = "src/agents/limits_expiry_report.py"
OFFER_WORDS = "This sounds like a change to"


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    piece = IndexPiece(
        piece_no=0, path=LIMITS, symbol="format_expiry", line_start=1, kind="code",
        language="python", snippet="def format_expiry(day): date text",
    )  # fmt: skip
    index = FakeSearchIndex(IndexData(build_id="t", built_at="", pieces=(piece,)))
    # The offer makes its own search after the form, so it must be able to find the program.
    monkeypatch.setattr(enhance, "get_search_index", lambda _settings: index)
    return settings


@pytest.fixture
def card_2_id(settings):
    """A "Change an existing program" request, just after Submit on the form."""
    started = enhance.start_enhance_request(settings)
    request_id = started.request_id
    found = enhance.find_program(settings, request_id, "limits_expiry_report", started.revision)
    done = enhance.confirm_targets(settings, request_id, [LIMITS], {}, found.revision)
    text = (settings.fake_main_dir / LIMITS).read_text(encoding="utf-8")
    fact = FileFact(path=LIMITS, exists=True, parent_exists=True, text=text)
    fresh = enhance.run_freshness(settings, request_id, [fact], done.revision)
    enhance.start_understand(settings, request_id, fresh.revision)
    session = get_session(settings.db_path, request_id)
    answers = ["It shows the date.", "Show the month name.", "Keep it", "Date in, text out.", ""]
    understand.submit_form(settings, request_id, answers, session.revision)
    assert get_session(settings.db_path, request_id).step != "form"  # the form really went through
    return request_id


def offers_saved(settings, request_id):
    events = list_audit_events(settings.db_path, request_id)
    return [e for e in events if e.event_type == enhance.OFFER_EVENT]


def offer_lines(settings, request_id):
    return [m.text for m in list_messages(settings.db_path, request_id) if OFFER_WORDS in m.text]


def buttons_on_the_page(request_id):
    """The two offer buttons, as the callback draws the request page."""
    drawn = cb.show_page(f"?request={request_id}", 0)
    return [key for key in (page.SWITCH_ID, page.DECLINE_ID) if by_id(drawn, key) is not None]


def test_g51_1_a_change_to_an_existing_program_gets_no_offer(settings, card_2_id):
    assert offers_saved(settings, card_2_id) == []
    assert offer_lines(settings, card_2_id) == []
    assert not enhance.has_open_offer(settings, card_2_id)
    assert buttons_on_the_page(card_2_id) == []


def test_g51_2_an_offer_saved_before_the_fix_shows_no_buttons(settings, card_2_id):
    with open_db(settings.db_path) as conn:
        insert_audit_event(
            conn, card_2_id, "system", enhance.OFFER_EVENT, {"path": LIMITS}, datetime.now(UTC)
        )

    assert len(offers_saved(settings, card_2_id)) == 1  # the saved line stays
    assert not enhance.has_open_offer(settings, card_2_id)
    assert buttons_on_the_page(card_2_id) == []


def test_g51_3_a_start_a_change_request_still_gets_the_offer_once(settings):
    view = understand.create_understand_request(
        settings, "limits_expiry_report shows the wrong date at weekends"
    )
    request_id = da_play.submit_form(settings, view).request.request_id

    assert len(offers_saved(settings, request_id)) == 1
    assert len(offer_lines(settings, request_id)) == 1
    assert buttons_on_the_page(request_id) == [page.SWITCH_ID, page.DECLINE_ID]
