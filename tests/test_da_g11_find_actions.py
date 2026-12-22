"""G11 step 12 (F1, F5, F8, G11-13, G11-14): the Find related button, Approve and Reject."""

import agents.da_admin_rebuild as rebuild
from agents.da_admin_tag_cards import (
    approve_all_high,
    approve_card,
    high_confidence,
    reject_card,
)
from agents.da_admin_tag_store import read_tags, save_store
from agents.da_find_related import read_find_rejects, write_find_cards
from agents.da_placed_by import FIND_RELATED, placed_by
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from layouts.da_admin_catalog_tab import FIND_BUTTON, Q_FIND, catalog_list
from tests.da_find_samples import CAPS, GRAPH, TAGS

ADMIN = "admin-0001"


def _cards(tmp_path):
    save_store({"modules": dict(TAGS), "runs": []}, tmp_path)
    write_find_cards(GRAPH, "Markdown", CAPS, ADMIN, tmp_path)


def test_g11_13_approve_adds_the_exact_pattern_with_the_find_note(
    db_path, published_rulebook, make_settings, tmp_path
):
    _cards(tmp_path)
    # Assign to another capability still names the one Find ran for
    result = approve_card(make_settings(), "agents/md_utils.py", "Uploads", ADMIN, 1, tmp_path)
    assert result.kind == "resolved" and result.new_version == 2
    note = get_active_version(db_path).change_note
    assert note == "Find related from Markdown: agents/md_utils.py, 1 step from agents/md_writer.py"
    tags = read_tags(tmp_path)
    assert placed_by("agents/md_utils.py", [], tags)["how"] == FIND_RELATED


def test_approve_all_high_does_not_take_find_cards(
    db_path, published_rulebook, make_settings, tmp_path
):
    _cards(tmp_path)
    assert read_tags(tmp_path)["agents/md_utils.py"]["confidence"] == "high"
    assert high_confidence(tmp_path) == []
    result = approve_all_high(make_settings(), ADMIN, 1, directory=tmp_path)
    assert result.kind == "refused" and len(list_versions(db_path)) == 1


def test_g11_14_a_rejected_card_does_not_come_back_for_that_capability(tmp_path):
    _cards(tmp_path)
    reject_card("agents/md_utils.py", tmp_path, ADMIN)
    assert read_find_rejects(tmp_path) == {"agents/md_utils.py": ["Markdown"]}
    result = write_find_cards(GRAPH, "Markdown", CAPS, ADMIN, tmp_path)
    assert "agents/md_utils.py" not in [c["path"] for c in result["candidates"]]
    assert read_tags(tmp_path)["agents/md_utils.py"]["state"] == "rejected"


def test_the_button_is_on_each_capability_and_greyed_while_a_job_runs(
    db_path, published_rulebook, monkeypatch
):
    caps = get_active_version(db_path).rulebook.policy.capabilities

    def buttons():
        found, stack = [], [catalog_list(caps, [])]
        while stack:
            part = stack.pop()
            kids = getattr(part, "children", None) or []
            for child in kids if isinstance(kids, list) else [kids]:  # G14 I9: a span has one child
                stack.append(child)
            if getattr(part, "children", None) == FIND_BUTTON:
                found.append(part)
        return found

    monkeypatch.setattr(rebuild, "running_since", lambda: None)
    free = buttons()
    assert len(free) == len(caps) and free[0].id["action"] == Q_FIND
    assert {b.id["cap"] for b in free} == {c.name for c in caps}
    assert not any(b.disabled for b in free)
    monkeypatch.setattr("layouts.da_admin_catalog_tab.running_since", lambda: "now")
    assert all(b.disabled for b in buttons())
