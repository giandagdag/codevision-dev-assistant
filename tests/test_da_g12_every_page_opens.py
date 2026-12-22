"""G12-1 (R2): every request in the old-data pack opens. The page draws (no error page, no stuck
"Opening...") and shows the request ID. No browser: the page is drawn as a component tree."""

import pytest

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from callbacks.screen_callbacks.da_admin_page_callbacks import admin_content
from callbacks.screen_callbacks.da_inbox_page_callbacks import inbox_view
from db_table_functions.db_tbl_da_rulebook import list_versions, restore_version
from layouts.da_admin_address import TAB_KEYS
from layouts.da_admin_page import ADMIN_PATH
from layouts.da_inbox_page import INBOX_PATH
from tests.da_old_shapes import build_old_data_pack, open_escalation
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
    senior = make_settings(
        senior_ids=("sen-0001",), admin_ids=("sen-0001",), developer_id="sen-0001"
    )
    build_old_data_pack(senior)
    view = inbox_view(senior, INBOX_PATH, "", "sen-0001")
    assert view.listing and "could not be drawn" not in all_text(view.listing)


def test_g12_f2_rulebook_versions_from_before_and_after_upgrade_h_read(settings):
    pack = build_old_data_pack(settings)
    versions = {v.version_number: v for v in list_versions(settings.db_path)}

    assert sorted(versions) == [1, 2, 3]
    assert all(r.find_pattern == "" for r in versions[2].rulebook.rules)  # before Upgrade H
    assert versions[3].rulebook.rules[0].find_pattern == "#FF0000"  # after it
    # a whole old version can still be restored (H-22), and becomes a new version
    restored = restore_version(settings.db_path, 2, "admin-0001")
    assert restored.version_number == 4 and restored.restored_from == 2
    # requests stay pinned to v1, so their pages carry the "Rules were updated" line
    text = all_text(cb.show_page(f"?request={pack['long_snippets']}", 0))
    assert "Rules were updated to v4" in text and "could not be drawn" not in text


@pytest.mark.parametrize("label", ["long_snippets", "missing_kind", "plain_options"])
def test_g12_f2_inbox_opens_an_old_request(make_settings, label):
    senior = make_settings(
        senior_ids=("sen-0001",), admin_ids=("sen-0001",), developer_id="sen-0001"
    )
    pack =build_old_data_pack(senior)
    escalation_id = open_escalation(senior, pack[label])

    view = inbox_view(senior, INBOX_PATH, f"?escalation={escalation_id}", "sen-0001")

    text = all_text(view.detail)
    assert pack[label] in text and "could not be drawn" not in text


def test_g12_1_home_opens(settings):
    build_old_data_pack(settings)
    text = all_text(cb.show_page("", 0))
    assert "My recent requests" in text and "could not be drawn" not in text
