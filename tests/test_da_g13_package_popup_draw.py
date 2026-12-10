"""G13 K3: the package question is drawn on the build screen (the popup is not only for Understand),
and a page with no open question has no popup."""

from datetime import UTC, datetime

import pytest

from agents.da_package_question import ask_about_package
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts.da_question_popup_layout import QUESTION_MODAL_ID
from tests.da_build_play import ready_with_workspace
from tests.da_tree import all_text, by_id, components

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_the_build_screen_shows_the_package_question_only_while_it_is_open(
    make_settings, monkeypatch
):  # G13-16
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id = ready_with_workspace(settings)[0]
    url = f"?request={request_id}"
    assert by_id(cb.show_page(url, 0), QUESTION_MODAL_ID) is None

    ask_about_package(settings, request_id, "yaml2", datetime(2026, 12, 9, tzinfo=UTC))

    modal = by_id(cb.show_page(url, 0), QUESTION_MODAL_ID)
    assert modal is not None
    assert "yaml2 is needed but not installed" in all_text(modal)
    labels = [radio.label for radio in components(modal, "Radio")]
    assert labels == ["Ask to install yaml2 on the server", "I need help"]
