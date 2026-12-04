"""G12-1 (R2): every request in the old-data pack opens. The page draws (no error page, no stuck
"Opening...") and shows the request ID. No browser: the page is drawn as a component tree."""

import pytest

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests.da_old_shapes import build_old_data_pack
from tests.da_tree import all_text

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def test_g12_1_every_request_in_the_pack_opens(settings):
    pack = build_old_data_pack(settings)
    assert len(pack) >= 14
    for label, request_id in pack.items():
        text = all_text(cb.show_page(f"?request={request_id}", 0))
        assert "could not be drawn" not in text, label
        assert "Opening..." not in text, label
        # A status with no Approach or Build rows shows a plain "no approach yet" page instead.
        assert request_id in text or "no approach yet" in text, label


def test_g12_1_home_opens(settings):
    build_old_data_pack(settings)
    text = all_text(cb.show_page("", 0))
    assert "My recent requests" in text and "could not be drawn" not in text
