"""Upgrade H step 14: "Undo a change" on the History tab (U1, U2, U4, H-19, H-20)."""

import pytest

from agents import da_admin_audit
from agents.da_admin_audit import read_admin_events
from callbacks.screen_callbacks.da_admin_page_callbacks import run_history_action
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    list_versions,
    save_new_version,
)
from tests.test_da_admin_page import all_text

ADMIN = "admin-0001"


@pytest.fixture
def settings(make_settings, published_rulebook, seed_rulebook, tmp_path, monkeypatch):
    monkeypatch.setattr(da_admin_audit, "index_dir", lambda: tmp_path)
    found = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    for number, rounds in ((1, 4), (2, 5)):
        policy = seed_rulebook.policy.model_copy(update={"build_max_rounds": rounds})
        book = seed_rulebook.model_copy(update={"policy": policy})
        save_new_version(found.db_path, book, number, ADMIN, f"Rounds {rounds}")
    return found


def click(action, version):
    return {"type": "adm-hist", "action": action, "version": version}


def test_the_side_panel_lists_each_changed_item_with_an_undo_button(settings):
    text = all_text(run_history_action(settings, click("view", 3), None))

    assert "Undo a change" in text and "(changed)" in text
    assert text.count("Undo") >= 2


def test_undo_asks_first_then_saves_a_new_version_and_audits(settings):
    asked = all_text(run_history_action(settings, click("undo:0", 3), None))
    assert "as a new version?" in asked and len(list_versions(settings.db_path)) == 3

    done = all_text(run_history_action(settings, click("undook:0", 3), None))

    active = get_active_version(settings.db_path)
    assert active.version_number == 4 and "v4" in done
    assert read_admin_events(None)[0]["kind"] == "rule_undone"


def test_h20_an_item_changed_again_shows_the_refusal_and_saves_nothing(settings):
    text = all_text(run_history_action(settings, click("undook:0", 2), None))

    assert "changed again in v3" in text
    assert len(list_versions(settings.db_path)) == 3
