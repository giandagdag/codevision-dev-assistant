"""G12-1 (R2): every request in the old-data pack opens. The page draws (no error page, no stuck
"Opening...") and shows the request ID. No browser: the page is drawn as a component tree."""

import pytest

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from callbacks.screen_callbacks.da_admin_page_callbacks import admin_content
from callbacks.screen_callbacks.da_inbox_page_callbacks import inbox_view
from layouts.da_admin_address import TAB_KEYS
from layouts.da_admin_page import ADMIN_PATH
from layouts.da_inbox_page import INBOX_PATH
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


def test_g12_1_every_admin_tab_opens(make_settings):
    admin = make_settings(admin_ids=("admin-0001",), developer_id="admin-0001")
    build_old_data_pack(admin)
    for key in TAB_KEYS:
        page = admin_content(admin, ADMIN_PATH, f"?tab={key}")
        assert "could not be drawn" not in all_text(page), key


def test_g12_1_inbox_opens(make_settings):
    senior = make_settings(senior_ids=("sen-0001",), developer_id="sen-0001")
    build_old_data_pack(senior)
    view = inbox_view(senior, INBOX_PATH, "", "sen-0001")
    assert view.listing and "could not be drawn" not in all_text(view.listing)


def test_g12_1_home_opens(settings):
    build_old_data_pack(settings)
    text = all_text(cb.show_page("", 0))
    assert "My recent requests" in text and "could not be drawn" not in text
