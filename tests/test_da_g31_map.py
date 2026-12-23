"""G31 step 5 (V2 to V4, V6, T6 for the map, G31-4): agent lines on the capability map.

Made-up Harbour Loans agents only."""

import copy
from types import SimpleNamespace

import pytest
from dash import Dash

from agents import da_agent_yaml
from agents.da_agent_links_store import CARD_CHANGED, make_links, save_links
from agents.da_agent_state import read_agent_files
from agents.da_capability_map import add_agent_links
from agents.da_code_graph import build_graph, save_graph
from agents.da_code_impact_graph import with_catalog_tags
from callbacks.screen_callbacks import da_capability_map_callbacks as cb
from layouts.da_capability_map_view import (
    AGENT_LEGEND,
    BASE_PX,
    HIDDEN,
    MAP_AGENTS_BOX_ID,
    MAP_HOVER_ID,
    MAP_PATH,
    START_STATE,
    STYLESHEET,
    VIEW_LINKS,
    VIEW_MAP,
    _elements,
    hover_agent_lines,
    hover_lines,
    legend_view,
    map_shell,
    pick_view,
    status_line,
)
from pydantic_classes.da_rulebook_models import Capability
from styles import da_styles
from tests.da_g31_demo import DEMO, DEMO_SRC, ENTRIES
from tests.da_tree import all_text

CHECK_STEP, CHECK_FLOW = "harbour_steps.rate.step_check", "harbour_flows.rate.flow_check"
LOOKUP_STEP, LOOKUP_FLOW = "harbour_steps.rate.step_lookup", "harbour_flows.rate.flow_lookup"
CATALOG = [
    Capability(name=name, description="Made up", named_senior="Lead", path_patterns=patterns)
    for name, patterns in (("Checks", ["*check.py"]), ("Lookups", ["*lookup.py"]))
]
OPTS = {"show_unassigned": True, "top_only": True, "min_calls": 1}
CHECKS = {**START_STATE, "cap": "Checks"}
GONE = {"display": "none"}


@pytest.fixture
def policy(seed_rulebook, monkeypatch):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: ENTRIES)
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


@pytest.fixture
def data(policy):
    return make_links(read_agent_files(DEMO, policy), policy)


@pytest.fixture(scope="module")
def graph():
    paths = [p.relative_to(DEMO_SRC).as_posix() for p in DEMO_SRC.rglob("*.py")]
    return build_graph(DEMO_SRC, paths).graph


def drawn(graph, data, state, switch_on, **more):
    tags = with_catalog_tags(graph, {}, CATALOG) if graph else {}
    view = pick_view(graph, tags, state, "", CATALOG, OPTS)
    add_agent_links(view, graph, tags, data, state, switch_on, **more)
    return view


def lines(view):
    return [(e["source"], e["target"]) for e in view.agent_edges]


def at(module, cap="Checks"):
    return {**START_STATE, "cap": cap, "module": module}


# --- which lines show at which level ---


def test_level_one_shows_a_line_between_two_capabilities_only_with_the_switch(graph, data):
    assert lines(drawn(graph, data, START_STATE, False)) == []
    assert lines(drawn(graph, data, START_STATE, True)) == [("Checks", "Lookups")]


def test_level_one_never_adds_a_bubble(graph, data):
    tags = with_catalog_tags(graph, {}, CATALOG[1:])  # the reader sits in Unassigned
    view = pick_view(graph, tags, START_STATE, "", CATALOG[1:], {**OPTS, "show_unassigned": False})
    add_agent_links(view, graph, tags, data, START_STATE, True)
    assert view.agent_edges == [] and view.agent_nodes == []


def test_level_two_adds_the_other_capability_when_it_is_missing(graph, data):
    assert lines(drawn(graph, data, CHECKS, False)) == []
    view = drawn(graph, data, CHECKS, True)

    assert lines(view) == [(CHECK_STEP, "Lookups")]
    assert [(n["id"], n["role"], n["faded"]) for n in view.agent_nodes] == [
        ("Lookups", "outside", True)]
    assert "Lookups" not in {n["id"] for n in view.nodes}


@pytest.mark.parametrize("module, cap, expected", [
    (CHECK_STEP, "Checks", (CHECK_STEP, LOOKUP_STEP)),
    (CHECK_FLOW, "Checks", (CHECK_FLOW, LOOKUP_STEP)),
    (LOOKUP_STEP, "Lookups", (CHECK_STEP, LOOKUP_STEP)),
    (LOOKUP_FLOW, "Lookups", (CHECK_STEP, LOOKUP_FLOW)),
])  # fmt: skip
def test_v3_a_module_of_an_agent_shows_its_lines_without_the_switch(
    graph, data, module, cap, expected
):
    view = drawn(graph, data, at(module, cap), False)
    assert lines(view) == [expected]
    assert [n["label"] for n in view.agent_nodes] == [
        next(x for x in expected if x != module).rsplit(".", 1)[-1]]


def test_a_module_of_no_agent_shows_none(graph, data):
    assert lines(drawn(graph, data, at("harbour_flows.formats", ""), True)) == []


def test_a_writer_without_one_known_file_is_shown_at_its_workflow(graph, data):
    data["links"][0]["writer_file"] = ""
    assert lines(drawn(graph, data, at(CHECK_STEP), False)) == [(CHECK_STEP, LOOKUP_FLOW)]
    data["agents"]["RATE_LOOKUP"]["module"] = "harbour_flows.gone"  # not in the index
    assert lines(drawn(graph, data, at(CHECK_STEP), False)) == []


def test_the_filter_fades_an_added_bubble(graph, data):
    view = drawn(graph, data, at(CHECK_STEP), False, highlight="Lookups")
    assert [n["faded"] for n in view.agent_nodes] == [False]
    view = drawn(graph, data, at(CHECK_STEP), False, highlight="Checks")
    assert [n["faded"] for n in view.agent_nodes] == [True]


def test_no_data_and_no_graph_change_nothing(graph, data):
    assert lines(drawn(graph, None, at(CHECK_STEP), True)) == []
    assert lines(drawn(None, data, START_STATE, True)) == []


# --- V4: nothing else changes ---


@pytest.mark.parametrize("state", [START_STATE, CHECKS, at(CHECK_STEP), at(LOOKUP_FLOW, "Lookups")])
def test_v4_every_number_and_bubble_is_the_same_with_lines(graph, data, state):
    plain, linked = drawn(graph, None, state, True), drawn(graph, data, state, True)
    assert linked.agent_edges
    without = copy.deepcopy(linked)
    without.agent_edges, without.agent_nodes = [], []

    assert without == plain
    assert status_line(linked, state) == status_line(plain, state)
    before, after = _elements(plain), _elements(linked)
    assert [e for e in before if e not in after] == []


def test_the_lines_are_dotted_in_a_colour_of_their_own_and_added_bubbles_are_small(graph, data):
    elements = _elements(drawn(graph, data, at(CHECK_STEP), False))
    line = next(e for e in elements if e["classes"] == "agent")
    assert (line["data"]["source"], line["data"]["target"]) == (CHECK_STEP, LOOKUP_STEP)
    added = next(e for e in elements if e["data"]["id"] == LOOKUP_STEP)
    assert added["data"]["px"] == BASE_PX

    style = next(s["style"] for s in STYLESHEET if s["selector"] == ".agent")
    assert style["line-style"] == "dotted" and style["line-color"] == da_styles.AGENT_LINK
    others = [v for k, v in vars(da_styles).items() if k.startswith("ROLE_")]
    assert da_styles.AGENT_LINK not in others


# --- the hover card and the legend ---


def test_the_hover_card_names_the_agent_and_both_sides(graph, data):
    assert hover_agent_lines(data, LOOKUP_STEP) == [
        "Agent: RATE_LOOKUP", "Read by: RATE_CHECK, field rate", "Reads: none"]
    assert hover_agent_lines(data, CHECK_FLOW) == [
        "Agent: RATE_CHECK", "Read by: none", "Reads: RATE_LOOKUP, field rate"]
    assert hover_agent_lines(data, "harbour_flows.formats") == []
    assert hover_agent_lines(None, LOOKUP_STEP) == []

    data["agents"]["RATE_CHECK"]["enabled"] = False
    data["links"][0]["field"] = ""
    agent = hover_agent_lines(data, LOOKUP_STEP)
    assert agent[1] == "Read by: RATE_CHECK (Switched off), field not clear"
    card = hover_lines(graph, {}, {"id": LOOKUP_STEP, "kind": "module"}, "", agent)
    assert card[-4:-1] == agent and card[-1] == "Click to open"


def test_the_legend_has_the_line_only_while_lines_show():
    assert legend_view(START_STATE) == []
    assert AGENT_LEGEND in all_text(legend_view(START_STATE, True))  # at the top level too
    assert AGENT_LEGEND not in all_text(legend_view(CHECKS))
    assert len(legend_view(CHECKS, True)) == len(legend_view(CHECKS)) + 1


# --- the page callback ---


@pytest.fixture
def page(tmp_path, monkeypatch, graph, data, policy):
    """The real callbacks on an index folder with links. `ask` gives the picture's answers."""
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))
    save_graph(graph, tmp_path)
    save_links(data, tmp_path)
    policy = policy.model_copy(update={"capabilities": CATALOG})
    found = SimpleNamespace(policy=policy, folder=tmp_path)
    monkeypatch.setattr(cb, "active_policy", lambda: found.policy)
    app = Dash(__name__, suppress_callback_exceptions=True)
    app.layout = map_shell()
    cb.register_da_capability_map_callbacks(app)
    entry = next(e for key, e in app.callback_map.items() if MAP_AGENTS_BOX_ID in key)
    outputs = entry["output"]

    def ask(state=START_STATE, on=False, mode=VIEW_MAP, path=MAP_PATH):
        answer = entry["callback"].__wrapped__(
            mode, "", path, state, "", None, True, True, 1, False, on)
        assert len(answer) == len(outputs)
        return SimpleNamespace(
            shell=answer[0], elements=answer[1], note=answer[3], legend=all_text(answer[13]),
            box=answer[15], agents=[e for e in answer[1] if e["classes"] == "agent"])

    found.ask = ask
    found.app = app
    return found


def test_g31_4_the_switch_is_off_at_the_start_and_adds_the_lines(page):
    switch = next(c for c in map_shell()._traverse() if getattr(c, "id", "") == cb.MAP_AGENTS_ID)
    assert switch.checked is False and switch.label == "Show agent links"

    off, on = page.ask(), page.ask(on=True)

    assert off.agents == [] and off.box == {} and AGENT_LEGEND not in off.legend
    assert len(on.agents) == 1 and AGENT_LEGEND in on.legend
    assert [e for e in on.elements if e["classes"] != "agent"] == off.elements


def test_v3_an_opened_agent_module_has_its_line_and_the_legend_without_the_switch(page):
    opened = page.ask(at(CHECK_STEP))
    assert len(opened.agents) == 1 and AGENT_LEGEND in opened.legend


def test_the_other_answers_of_the_picture_hide_the_switch(page):
    assert page.ask(mode=VIEW_LINKS, on=True).box == GONE
    elsewhere = page.ask(path="/dev-assistant")
    assert elsewhere.box == GONE and elsewhere.shell == HIDDEN


def test_s4_a_changed_card_shows_the_sentence_with_the_old_lines(page):
    page.policy = page.policy.model_copy(update={"agent_required_fields": ["module"]})
    assert page.ask().note == CARD_CHANGED
    assert len(page.ask(on=True).agents) == 1


def test_v6_no_agent_data_no_switch_and_no_lines(page):
    on = page.policy
    page.policy = on.model_copy(update={"agent_standard_on": False})
    off = page.ask(at(CHECK_STEP), on=True)
    assert (off.agents, off.box, off.note) == ([], GONE, "")

    page.policy = on
    (page.folder / cb.LINKS_NAME).unlink()
    missing = page.ask(at(CHECK_STEP), on=True)
    assert missing.elements == off.elements and missing.box == GONE


def test_the_hover_callback_adds_the_agent_lines(page, monkeypatch):
    monkeypatch.setattr(cb, "ctx", SimpleNamespace(triggered_id=cb.MAP_GRAPH_ID))
    hover = next(e["callback"].__wrapped__ for k, e in page.app.callback_map.items()
                 if MAP_HOVER_ID in k)

    card, _scope = hover({"id": LOOKUP_STEP, "kind": "module"}, CHECKS, MAP_PATH, "")

    assert "Read by: RATE_CHECK, field rate" in all_text(card)
