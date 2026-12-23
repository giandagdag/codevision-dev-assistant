"""G31 T5: what must stay the same with and without agent links (Q2 and V4). Written before any agent
link code: the code links, Find related programs, the cluster suggestions, the map and the risk."""

import pytest

from agents.da_capability_map import capabilities_view, capability_view, module_view, readable_view
from agents.da_code_clusters import suggestions
from agents.da_code_graph import load_graph
from agents.da_code_impact_graph import with_catalog_tags
from agents.da_code_index import FakeEmbedder
from agents.da_find_related import find_related
from agents.da_rule_impact_risk import users_of
from da_build_code_index import build_index
from tests.da_g31_demo import CATALOG, DEMO_SRC

LOOKUP_STEP = "harbour_steps.rate.step_lookup"
LOOKUP_FLOW = "harbour_flows.rate.flow_lookup"
CHECK_FLOW = "harbour_flows.rate.flow_check"
BROKEN_FLOW = "harbour_flows.rate.flow_broken"
UNPLACED = ["harbour_flows/formats.py", "harbour_flows/harbour_graph_stub.py",
            "harbour_steps/answer/step_writer.py", "harbour_steps/rate/step_check.py",
            "harbour_steps/rate/step_lookup.py"]  # fmt: skip


@pytest.fixture
def graph(tmp_path):
    build_index(DEMO_SRC, tmp_path, FakeEmbedder(), say=lambda _text: None)
    return load_graph(tmp_path)


def sizes(view):
    return {n["id"]: n["size"] for n in view.nodes}


def links(view):
    return {(e["source"], e["target"]): e["weight"] for e in view.edges}


def check_today(graph) -> None:
    """Every number here was read from the code before G31."""
    tags = with_catalog_tags(graph, {}, CATALOG)

    assert sum(len(f["edges"]) for f in graph["files"].values()) == 15
    assert users_of(graph, "harbour_steps/rate/step_lookup.py") == (1, 1)
    found = find_related(graph, tags, "Rates", CATALOG)
    assert [c["path"] for c in found["candidates"]] == [
        p for p in UNPLACED if "answer" not in p]
    cards = suggestions(graph, {"modules": tags}, {})
    assert [(c.path, c.capability, c.count, c.total) for c in cards] == [
        (p, "Rates", 3, 4) for p in UNPLACED]

    top = capabilities_view(graph, tags)
    assert sizes(top) == {"Answers": 1, "Rates": 3, "Unassigned": 5}
    assert links(top) == {("Answers", "Unassigned"): 4, ("Rates", "Unassigned"): 11}
    readable = readable_view(graph, tags)
    assert (readable.total_links, readable.unassigned) == (2, 5)
    rates = capability_view(graph, tags, "Rates")
    assert sizes(rates) == {BROKEN_FLOW: 1, CHECK_FLOW: 1, LOOKUP_FLOW: 1, "Unassigned": 3}
    assert links(rates) == {(BROKEN_FLOW, "Unassigned"): 3, (CHECK_FLOW, "Unassigned"): 4,
                            (LOOKUP_FLOW, "Unassigned"): 4}
    step = module_view(graph, tags, LOOKUP_STEP)
    assert sizes(step) == {LOOKUP_STEP: 1, f"{LOOKUP_STEP}.run": 1, LOOKUP_FLOW: 1}
    assert links(step) == {(LOOKUP_FLOW, LOOKUP_STEP): 1}


def test_t5_the_numbers_of_today(graph):
    check_today(graph)
