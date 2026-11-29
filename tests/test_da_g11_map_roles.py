"""G11 step 2: role colours, size by links, the legend at levels 2 and 3 (W1, W2; G11-1, G11-2)."""

from agents.da_capability_map import (
    HUB_MIN,
    MapView,
    capabilities_view,
    capability_view,
    module_view,
)
from layouts.da_capability_map_view import (
    ROLE_COLOURS,
    ROLE_LEGEND,
    START_STATE,
    _elements,
    legend_view,
    pick_view,
    status_line,
)
from styles import da_styles


def entry(module, edges=()):
    return {"module": module, "defs": {"run": "function"}, "edges": [list(e) for e in edges],
            "unresolved": 0}  # fmt: skip


def tag(capability):
    return {"state": "approved", "proposed_capability": capability}


def graph_with_hub():
    """Six users call `lib.core` (a hub); `lib.core` calls `lib.util`; `lib.lonely` is used by
    nobody; `other.api` is in another capability and calls `lib.core`."""
    files = {"lib/core.py": entry("lib.core", [("imports", "lib.core", "lib.util")]),
             "lib/util.py": entry("lib.util"),
             "lib/lonely.py": entry("lib.lonely"),
             "other/api.py": entry("other.api", [("imports", "other.api", "lib.core")]),
             }  # fmt: skip
    tags = {"lib/core.py": tag("Lib"), "lib/util.py": tag("Lib"), "lib/lonely.py": tag("Lib"),
            "other/api.py": tag("Other")}  # fmt: skip
    for n in range(HUB_MIN):
        files[f"lib/user{n}.py"] = entry(f"lib.user{n}", [("imports", f"lib.user{n}", "lib.core")])
        tags[f"lib/user{n}.py"] = tag("Lib")
    return {"files": files}, tags


def roles(view):
    return {n["id"]: n.get("role") for n in view.nodes}


def test_level_two_roles_hub_nobody_normal_outside():  # G11-1
    graph, tags = graph_with_hub()
    found = roles(capability_view(graph, tags, "Lib"))
    assert found["lib.core"] == "hub"  # five Lib users plus other.api
    assert found["lib.lonely"] == "nobody"
    assert found["lib.util"] == "normal"  # used by one module
    assert found["Other"] == "outside"


def test_level_three_focus_hub_and_outside():
    graph, tags = graph_with_hub()
    view = module_view(graph, tags, "lib.util")
    assert roles(view)["lib.util"] == "focus"
    assert roles(view)["lib.core"] == "hub"
    assert not {n["id"]: n["faded"] for n in view.nodes}["lib.core"]  # same capability: bright
    outside = roles(module_view(graph, tags, "lib.core"))
    assert outside["other.api"] == "outside"
    assert {n["id"]: n["faded"] for n in module_view(graph, tags, "lib.core").nodes}["other.api"]


def test_level_one_has_no_roles():
    graph, tags = graph_with_hub()
    assert all("role" not in n for n in capabilities_view(graph, tags).nodes)


def test_bubble_size_follows_links_and_is_capped_at_three_times():  # G11-2
    graph, tags = graph_with_hub()
    view = capability_view(graph, tags, "Lib")
    sizes = {n["id"]: n["size"] for n in view.nodes}
    assert sizes["lib.core"] > sizes["lib.lonely"] == 1
    px = {e["data"]["id"]: e["data"]["px"] for e in _elements(view) if "label" in e["data"]}
    assert max(px.values()) <= 3 * min(px.values())
    assert px["lib.core"] == 3 * px["lib.lonely"]


def test_elements_colour_by_role_and_focus_has_a_class():
    graph, tags = graph_with_hub()
    elements = {e["data"]["id"]: e for e in _elements(module_view(graph, tags, "lib.util"))}
    assert elements["lib.util"]["data"]["color"] == da_styles.ROLE_FOCUS
    assert "focus" in elements["lib.util"]["classes"]
    assert elements["lib.core"]["data"]["color"] == da_styles.ROLE_HUB


def test_status_line_at_each_level():  # G11-7
    graph, tags = graph_with_hub()
    opts = {"show_unassigned": False, "top_only": False, "min_calls": 1}
    top = pick_view(graph, tags, START_STATE, "", [], opts)
    assert status_line(top, START_STATE) == "2 capabilities, 1 of 1 links shown"
    state = {**START_STATE, "cap": "Lib"}
    inside = 6  # user0..4 -> core (5) and core -> util (1); the one link out is other.api
    assert status_line(pick_view(graph, tags, state), state) == (
        f"Lib: 8 programs, {inside} links inside, 1 links out")
    state = {**START_STATE, "cap": "Lib", "module": "lib.core"}
    assert status_line(pick_view(graph, tags, state), state) == (
        "core: uses 1 modules, used by 6, 1 functions, 9 shown")
    assert status_line(MapView(), START_STATE) == ""


def test_legend_shows_the_role_words_at_levels_two_and_three_only():
    assert legend_view({"cap": "", "module": ""}) == []
    for state in ({"cap": "Lib", "module": ""}, {"cap": "Lib", "module": "lib.core"}):
        text = " ".join(str(span.children[1]) for span in legend_view(state))
        for _role, _colour, words in ROLE_LEGEND:
            assert words in text
    assert set(ROLE_COLOURS) == {"focus", "hub", "nobody", "normal", "outside"}
