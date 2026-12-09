"""Fix G14 step 8 (I7, I8, G14-6): Find related always answers, with counts for 0 found."""

import agents.da_admin_rebuild as rebuild
from agents.da_admin_tag_store import save_store
from agents.da_find_related import find_related, write_find_cards
from callbacks.screen_callbacks import da_admin_page_callbacks as page
from db_table_functions.db_tbl_da_rulebook import get_active_version
from layouts.da_admin_catalog_tab import FIND_RESULT, catalog_list
from tests.da_find_samples import CAPS, GRAPH, TAGS, approved
from tests.test_da_admin_page import all_text

ADMIN = "admin-0001"


def _run(tmp_path, tags, capability):
    save_store({"modules": dict(tags), "runs": []}, tmp_path)
    return write_find_cards(GRAPH, capability, CAPS, ADMIN, tmp_path)


def test_walls_are_counted_by_capability_and_own_seeds_are_left_out():
    result = find_related(GRAPH, TAGS, "Markdown", CAPS)

    assert result["elsewhere"] == {"Config": 1}  # the foundation wall; md_writer itself is no wall
    assert [c["path"] for c in result["candidates"]][0] == "agents/md_utils.py"  # unchanged


def test_nothing_found_names_the_placed_programs_with_counts(tmp_path):
    tags = {**TAGS, "agents/md_utils.py": approved("Limits")}

    result = _run(tmp_path, tags, "Markdown")

    assert result["cards"] == 0
    assert result["line"] == (
        "Find related for Markdown: 0 suggestions. 2 programs are linked within 3 steps, but all "
        "are already in a capability (Config 1, Limits 1). "
        "Only unplaced programs can be suggested."
    )


def test_nothing_found_with_no_links_at_all(tmp_path):
    tags = {**TAGS, "agents/lim_helper.py": approved("Limits")}

    result = _run(tmp_path, tags, "Limits")

    assert result["line"] == "No unplaced programs are linked to Limits within 3 steps."


def test_the_result_line_sits_under_that_capabilitys_button(
    db_path, published_rulebook, monkeypatch
):
    monkeypatch.setattr(rebuild, "running_since", lambda: None)
    caps = get_active_version(db_path).rulebook.policy.capabilities
    name = caps[0].name
    token = FIND_RESULT.set({"capability": name, "line": "Nothing here.", "cards": 2})
    try:
        text = all_text(catalog_list(caps, []))
    finally:
        FIND_RESULT.reset(token)

    assert text.count("Nothing here.") == 1 and text.count("Open the Review queue") == 1
    assert "Nothing here." not in all_text(catalog_list(caps, []))


def test_a_running_job_gives_the_disabled_line(
    db_path, published_rulebook, make_settings, monkeypatch
):
    monkeypatch.setattr(page, "running_since", lambda: "now")
    monkeypatch.setattr("layouts.da_admin_catalog_tab.running_since", lambda: "now")
    monkeypatch.setattr("layouts.da_admin_catalog_tab.read_status", lambda: {"mode": "recheck"})

    found = page._find_related(make_settings(), "Markdown")

    assert found == {"line": "Another catalog job is running: Re-checking programs.", "cards": 0}


def test_a_find_click_draws_the_line_under_the_button_even_with_no_cards(
    db_path, published_rulebook, make_settings, monkeypatch
):
    monkeypatch.setattr(rebuild, "running_since", lambda: None)
    monkeypatch.setattr(page, "_find_related", lambda *_: {"line": "Zero, said so.", "cards": 0})
    name = get_active_version(db_path).rulebook.policy.capabilities[0].name
    action = {"type": "q", "action": "find_related", "uid": 0, "cap": name, "state": ""}

    content = page.run_queue_action(make_settings(admin_ids=(ADMIN,)), action, {}, {}, 1)

    assert all_text(content).count("Zero, said so.") == 1
    assert FIND_RESULT.get() is None
