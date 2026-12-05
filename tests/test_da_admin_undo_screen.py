"""G12 U1 to U4: no per-change Undo on the History tab; "Undo v<N>" on the active version only."""

import pytest

from agents import da_admin_audit
from agents.da_admin_audit import read_admin_events
from callbacks.screen_callbacks.da_admin_page_callbacks import run_history_action
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    get_version,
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


def test_g12_9_no_per_change_undo_list_or_button(settings):
    text = all_text(run_history_action(settings, click("view", 3), None))

    assert "Undo a change" not in text and "(changed)" not in text


def test_undo_is_offered_on_the_active_version_only(settings):
    newest = all_text(run_history_action(settings, click("view", 3), None))
    assert "Undo v3 (go back to v2)" in newest
    assert "Undo v2" not in all_text(run_history_action(settings, click("view", 2), None))


def test_g12_10_undo_asks_first_then_saves_the_older_version_again(settings):
    asked = all_text(run_history_action(settings, click("undo", 3), None))
    assert "as a new version?" in asked and len(list_versions(settings.db_path)) == 3

    run_history_action(settings, click("undook", 3), "Undo v3 (back to v2)")

    active = get_active_version(settings.db_path)
    assert active.version_number == 4
    assert active.rulebook == get_version(settings.db_path, 2).rulebook
    assert active.restored_from == 2
    event = read_admin_events(None)[0]
    assert event["kind"] == "version_undone" and "undo_of: 3" in event["text"]


def test_a_stale_undo_click_on_an_older_version_saves_nothing(settings):
    text = all_text(run_history_action(settings, click("undook", 2), None))

    assert "Only the newest version can be undone" in text
    assert len(list_versions(settings.db_path)) == 3


def test_u4_an_old_per_change_undo_version_is_tagged(settings, seed_rulebook):
    save_new_version(settings.db_path, seed_rulebook, 3, ADMIN, "Undo Max fix rounds from v2")

    text = all_text(run_history_action(settings, click("cancel", 0), None))

    assert "Undone item (older feature)" in text
