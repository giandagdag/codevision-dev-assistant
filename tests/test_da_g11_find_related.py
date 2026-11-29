"""G11 step 10 (F2 to F4, G11-9, G11-11): the Find related seeds and the walk with walls."""

from agents.da_find_related import FIND_STEPS, NO_INDEX, NO_SEEDS, find_related, words_of
from tests.da_find_samples import CAPS, GRAPH, TAGS, approved


def _paths(result):
    return [c["path"] for c in result["candidates"]]


def test_g11_9_no_seed_says_assign_first_and_makes_nothing():
    result = find_related(GRAPH, {}, "Markdown", CAPS)
    assert result["line"] == NO_SEEDS and result["candidates"] == [] and result["seeds"] == []


def test_no_code_index_says_build_the_index_first():
    result = find_related(None, TAGS, "Markdown", CAPS)
    assert result["line"] == NO_INDEX and result["line"] != NO_SEEDS


def test_walk_goes_three_steps_fewest_steps_first():
    result = find_related(GRAPH, TAGS, "Markdown", CAPS)
    assert FIND_STEPS == 3
    assert _paths(result) == ["agents/md_utils.py", "agents/md_deep.py", "agents/md_far.py"]
    first = result["candidates"][0]
    assert first["steps"] == 1 and first["seed"] == "agents/md_writer.py"
    assert result["seeds"] == ["agents/md_writer.py"]


def test_g11_11_walls_modules_behind_a_foundation_or_another_capability_are_not_proposed():
    paths = _paths(find_related(GRAPH, TAGS, "Markdown", CAPS))
    assert "agents/cfg_user.py" not in paths and "agents/lim_helper.py" not in paths
    assert "core/config.py" not in paths and "limits/limit_check.py" not in paths


def test_words_come_from_name_description_and_are_found_in_name_functions_or_summary():
    assert words_of("Markdown", "Writes the markdown export files") == [
        "markdown", "writes", "export", "files"]
    tags = {**TAGS, "agents/md_deep.py": {"state": "proposed", "proposed_capability": "Markdown",
                                          "summary": "Cleans up markdown tables"}}
    by_path = {c["path"]: c for c in find_related(GRAPH, tags, "Markdown", CAPS)["candidates"]}
    assert by_path["agents/md_utils.py"]["words"] == ["markdown", "export"]
    assert by_path["agents/md_utils.py"]["where"] == ["function names"]
    assert by_path["agents/md_deep.py"]["words"] == ["markdown"]
    assert "summary" in by_path["agents/md_deep.py"]["where"]


def test_order_more_seed_links_then_more_words_break_a_tie_in_steps():
    tags = {**TAGS, "agents/md_deep.py": approved("Markdown")}  # md_utils now touches two seeds
    graph = {"files": {**GRAPH["files"]}}
    result = find_related(graph, tags, "Markdown", CAPS)
    assert result["candidates"][0]["path"] == "agents/md_utils.py"
    assert result["candidates"][0]["seed_links"] == 2


def test_an_undecided_proposal_for_another_capability_is_skipped_and_listed():
    tags = {**TAGS, "agents/md_utils.py": {"state": "proposed", "proposed_capability": "Limits"}}
    result = find_related(GRAPH, tags, "Markdown", CAPS)
    assert "agents/md_utils.py" not in _paths(result)
    assert result["skipped"] == ["agents/md_utils.py"]
