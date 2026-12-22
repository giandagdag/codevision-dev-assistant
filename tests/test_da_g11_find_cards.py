"""G11 step 11 (F5 to F7, F10, G11-10, G11-12): Find related cards: confidence, why, audit."""

from agents.da_admin_audit import read_admin_events
from agents.da_admin_tag_store import read_store, save_store
from agents.da_code_clusters import _is_untagged
from agents.da_find_related import FIND_MAX, confidence, why, write_find_cards
from tests.da_find_samples import CAPS, GRAPH, TAGS


def _run(tmp_path, tags=None, graph=GRAPH):
    save_store({"modules": dict(tags if tags is not None else TAGS), "runs": []}, tmp_path)
    return write_find_cards(graph, "Markdown", CAPS, "admin", tmp_path)


def test_g11_10_high_for_one_step_with_a_word_and_low_for_three_steps_without_one(tmp_path):
    result = _run(tmp_path)
    mods = read_store(tmp_path)["modules"]
    near, far = mods["agents/md_utils.py"], mods["agents/md_far.py"]
    assert near["confidence"] == "high" and near["source"] == "find" and near["state"] == "proposed"
    assert near["reason"] == (
        "1 step from md_writer (md_writer calls it). Words: markdown, export (function names).")
    assert far["confidence"] == "low" and far["steps"] == 3
    assert result["cards"] == 3
    assert result["line"] == "Find related for Markdown: 3 suggestions."


def test_confidence_table():
    assert confidence({"steps": 1, "words": []}) == "medium"
    assert confidence({"steps": 2, "words": ["x"]}) == "medium"
    assert confidence({"steps": 2, "words": []}) == "low"
    assert why({"steps": 2, "seed": "agents/md_writer.py", "words": [], "where": []}) == (
        "2 steps from md_writer.")


def test_g11_12_a_module_with_an_open_card_for_another_capability_is_skipped_and_counted(tmp_path):
    tags = {**TAGS, "agents/md_utils.py": {"state": "proposed", "proposed_capability": "Limits"}}
    result = _run(tmp_path, tags)
    assert result["line"] == (
        "Find related for Markdown: 2 suggestions, 1 program skipped "
        "(they already have an open suggestion).")
    assert read_store(tmp_path)["modules"]["agents/md_utils.py"]["proposed_capability"] == "Limits"


def test_a_second_run_refreshes_cards_and_does_not_double_them(tmp_path):
    _run(tmp_path)
    write_find_cards(GRAPH, "Markdown", CAPS, "admin", tmp_path)
    mods = read_store(tmp_path)["modules"]
    assert sum(1 for e in mods.values() if e.get("source") == "find") == 3


def test_an_undecided_ai_tag_is_kept_under_ai_and_put_back_when_the_card_goes(tmp_path):
    ai = {"state": "proposed", "proposed_capability": "Markdown", "summary": "Exports"}
    _run(tmp_path, {**TAGS, "agents/md_utils.py": ai})
    card = read_store(tmp_path)["modules"]["agents/md_utils.py"]
    assert card["ai"] == ai and card["summary"] == "Exports"
    graph = {"files": {p: e for p, e in GRAPH["files"].items() if p != "agents/md_utils.py"}}
    write_find_cards(graph, "Markdown", CAPS, "admin", tmp_path)
    assert read_store(tmp_path)["modules"].get("agents/md_utils.py") == ai


def test_no_seeds_makes_no_cards_and_no_audit(tmp_path):
    result = _run(tmp_path, {})
    assert result["cards"] == 0 and result["line"]
    assert read_admin_events(tmp_path) == [] and read_store(tmp_path)["modules"] == {}


def test_audit_has_counts_only(tmp_path):
    tags = {**TAGS, "agents/md_utils.py": {"state": "proposed", "proposed_capability": "Limits",
                                           "summary": "SECRET SUMMARY"}}
    _run(tmp_path, tags)
    (event,) = read_admin_events(tmp_path)
    assert event["kind"] == "find_related_run" and event["who"] == "admin"
    assert event["text"] == "Markdown: 1 seeds, 2 cards, 1 skipped"
    assert "SECRET" not in str(event) and "md_" not in event["text"]


def test_a_run_stops_at_find_max_cards(tmp_path):
    files = dict(GRAPH["files"])
    for i in range(FIND_MAX + 5):  # 35 programs one step from the seed
        files[f"agents/md_x{i}.py"] = {"module": f"agents.md_x{i}", "defs": {}, "edges": [
            ["imports", f"agents.md_x{i}", "agents.md_writer"]]}
    result = _run(tmp_path, graph={"files": files})
    mods = read_store(tmp_path)["modules"]
    assert FIND_MAX == 30 and result["cards"] == 30
    assert sum(1 for e in mods.values() if e.get("source") == "find") == 30


def test_a_g6_links_rerun_leaves_an_open_find_card_alone(tmp_path):
    _run(tmp_path)
    card = read_store(tmp_path)["modules"]["agents/md_utils.py"]
    assert _is_untagged(card) is False
