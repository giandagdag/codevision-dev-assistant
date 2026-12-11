"""G16 C1, C7: the question card sits in the chat column (no Modal), on both composers, and
survives the chat lock."""

from datetime import UTC, datetime

import pytest

from agents.da_package_question import ask_about_package
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts import da_developer_assistant_page as page
from layouts import da_question_popup_layout as popup
from tests import da_old_shapes
from tests.da_build_play import ready_with_workspace
from tests.da_tree import all_text, by_id, components

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _draw(settings, monkeypatch, request_id):
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return cb.show_page(f"?request={request_id}", 0)


def test_the_card_is_in_the_chat_box_and_there_is_no_modal(make_settings, monkeypatch):
    settings = make_settings()
    request_id = da_old_shapes.three_questions_popup_closed_request(settings)

    tree = _draw(settings, monkeypatch, request_id)

    chat = page.chat_box_of(tree)
    card = by_id(chat.children[-1], popup.QUESTION_MODAL_ID)
    assert card is not None and not components(tree, "Modal")
    assert by_id(chat.children[-1], popup.COMPOSER_SLOT_ID) is not None
    # closed popup: the card is hidden and the composer (with the reopen button) shows
    assert card.style == popup.CARD_HIDDEN
    assert by_id(tree, popup.COMPOSER_SLOT_ID).style == {}
    assert by_id(tree, popup.QUESTION_REOPEN_ID) is not None


def test_the_package_question_card_is_drawn_on_the_build_screen(make_settings, monkeypatch):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    ask_about_package(settings, request_id, "yaml2", datetime(2026, 12, 9, tzinfo=UTC))

    tree = _draw(settings, monkeypatch, request_id)

    card = by_id(page.chat_box_of(tree).children[-1], popup.QUESTION_MODAL_ID)
    assert card is not None and "yaml2 is needed but not installed" in all_text(card)
    assert not components(tree, "Modal")
    assert by_id(tree, popup.QUESTION_REOPEN_ID) is not None  # added for this composer
    assert by_id(tree, page.SEND_ID).disabled is True


def test_a_locked_chat_keeps_the_card_and_shows_the_waiting_line(make_settings, monkeypatch):
    settings = make_settings()
    request_id = da_old_shapes.three_questions_popup_closed_request(settings)
    tree = _draw(settings, monkeypatch, request_id)

    page.replace_composer(tree, "Waiting for the senior", "CVDA-1")

    assert by_id(tree, popup.QUESTION_MODAL_ID) is not None
    assert "Waiting for the senior" in all_text(by_id(tree, popup.COMPOSER_SLOT_ID))
    assert by_id(tree, popup.COMPOSER_SLOT_ID).style == {}
