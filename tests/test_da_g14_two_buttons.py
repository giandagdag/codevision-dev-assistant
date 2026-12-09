"""Fix G14 step 7 (I1, I3, G14-1 to G14-3): Check impact and Publish now on the edit bar."""

import pytest

from agents import da_admin_audit
from agents.da_rule_draft import read_draft
from agents.da_rule_publish_now import CONFIRM_TEXT
from callbacks.screen_callbacks.da_admin_page_callbacks import run_action
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from tests.test_da_admin_page import all_text
from tests.test_da_check_impact import ui_form

ADMIN = "admin-0001"
NOTE = "Reworded the reason"


@pytest.fixture
def settings(make_settings, published_rulebook, tmp_path, monkeypatch):
    monkeypatch.setattr(da_admin_audit, "index_dir", lambda: tmp_path)
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


def click(settings, name, tab="ui", form=None, note=NOTE):
    action = {"type": "adm-act", "action": name}
    return run_action(settings, tab, action, form or {}, note, 1)


def good_form(settings):
    return ui_form(get_active_version(settings.db_path).rulebook, why="A new reason for this rule.")


@pytest.mark.parametrize("tab", ["ui", "coding"])
def test_g14_1_draft_tabs_show_both_buttons(settings, tab):
    content, editing = click(settings, "edit", tab)
    text = all_text(content)
    assert editing and "Check impact" in text and "Publish now" in text


def test_other_tabs_have_no_publish_now(settings):
    content, _ = click(settings, "edit", "build")
    text = all_text(content)
    assert "Publish now" not in text and "Save as new version" in text


def test_publish_now_asks_then_saves_one_version_with_no_draft(settings):
    form = good_form(settings)

    content, editing = click(settings, "publish-now", form=form)

    assert editing and CONFIRM_TEXT.format(number=2) in all_text(content)
    assert len(list_versions(settings.db_path)) == 1  # nothing saved by the first click

    content, editing = click(settings, "publish-now-yes", form=form)

    assert not editing
    assert len(list_versions(settings.db_path)) == 2
    assert get_active_version(settings.db_path).change_note == NOTE
    assert read_draft(settings.db_path) == {}


def test_publish_now_refuses_a_short_note_without_asking(settings):
    content, editing = click(settings, "publish-now", form=good_form(settings), note="short")

    assert editing and "at least 10 characters" in all_text(content)
    assert "without an impact report" not in all_text(content)


def test_check_impact_still_makes_a_draft(settings, monkeypatch):
    from callbacks.screen_callbacks import da_admin_draft_callbacks as cb

    monkeypatch.setattr(cb, "start_report", lambda *a, **k: (False, ""))
    click(settings, "save", form=good_form(settings))
    assert read_draft(settings.db_path)["state"] == "open"
    assert len(list_versions(settings.db_path)) == 1
