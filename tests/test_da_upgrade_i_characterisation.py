"""Upgrade I step 1 (G13 Z2): pin today's behaviour of what Upgrade I touches.

These tests change no code. They must stay green in every later Upgrade I step.
"""

from agents.da_admin_forms import RESULT_SAVED, save_from_form
from agents.da_rule_publish_now import publish_now
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    list_versions,
    restore_version,
)
from layouts.da_admin_page import charter_view
from tests.test_da_admin_page import all_text
from tests.test_da_check_impact import ADMIN, ui_form

NOTE = "Characterisation of today"


def test_charter_view_order_and_cards_are_as_before(published_rulebook):
    # Steps 4 and 5 (planned) add the map card and the rules card below Purpose.
    cards = charter_view(published_rulebook).children
    purpose, _map_card, _rules_card, pair1, pair2, glossary = cards

    text = all_text(charter_view(published_rulebook))
    assert len(pair1.children) == 2 and len(pair2.children) == 2
    for title in ("Purpose", "Glossary", "In scope", "Constraints"):
        assert title in text
    assert "Not set. An Admin can add layers" in text  # step 5: empty rules read as before, with a note


def test_a_charter_save_makes_exactly_one_new_version(db_path, published_rulebook):
    form = {"purpose": "A new purpose for the demo bank app."}

    result = save_from_form(db_path, "charter", form, 1, ADMIN, NOTE)

    assert result.kind == RESULT_SAVED
    assert sorted(v.version_number for v in list_versions(db_path)) == [1, 2]
    assert get_active_version(db_path).rulebook.charter.purpose == form["purpose"]


def test_restore_brings_the_whole_old_rulebook_back(db_path, published_rulebook):
    save_from_form(db_path, "charter", {"purpose": "Changed purpose here."}, 1, ADMIN, NOTE)

    restore_version(db_path, 1, ADMIN)

    active = get_active_version(db_path)
    assert active.version_number == 3 and active.restored_from == 1
    assert active.rulebook.charter == published_rulebook.rulebook.charter


def test_publish_now_makes_one_version(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")

    result = publish_now(db_path, "ui", form, 1, ADMIN, "Reworded the reason", confirmed=True)

    assert result.kind == RESULT_SAVED
    assert len(list_versions(db_path)) == 2


def test_an_old_charter_has_no_architecture_text(published_rulebook):
    charter = published_rulebook.rulebook.charter

    assert not hasattr(charter, "arch_map") or charter.arch_map == ""
