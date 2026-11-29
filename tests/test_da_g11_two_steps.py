"""G11 step 4: the two steps of users switch (W7)."""

from agents.da_capability_map import HUB_MIN, MAX_NODES, module_view
from layouts.da_capability_map_view import _elements, pick_view, status_line
from styles import da_styles
from tests.test_da_g11_map_roles import entry, graph_with_hub, tag


def test_off_by_default_shows_only_direct_users():
    graph, tags = graph_with_hub()
    view = module_view(graph, tags, "lib.util")
    assert {n["id"] for n in view.nodes if n["kind"] == "module"} == {"lib.util", "lib.core"}
    assert "affected_2" not in view.details


def test_users_of_users_are_lighter_with_dashed_links():
    graph, tags = graph_with_hub()
    view = module_view(graph, tags, "lib.util", two_steps=True)
    far = [n for n in view.nodes if n.get("role") == "lighter"]
    assert len(far) == HUB_MIN + 1  # five Lib users and other.api
    assert all(n["faded"] for n in far)
    dashed = [e for e in view.edges if e.get("also")]
    assert len(dashed) == len(far) and all(e["target"] == "lib.core" for e in dashed)
    elements = _elements(view)
    light = [e for e in elements if e["data"].get("color") == da_styles.ROLE_LIGHTER]
    assert len(light) == len(far)
    assert sum("also" in e["classes"] for e in elements) == len(dashed)


def test_status_line_counts_modules_affected_within_2_steps():
    graph, tags = graph_with_hub()
    state = {"cap": "", "module": "lib.util"}
    view = pick_view(graph, tags, state, two_steps=True)
    assert status_line(view, state).endswith(f", {HUB_MIN + 1} modules affected within 2 steps")
    plain = status_line(pick_view(graph, tags, state), state)
    assert "affected" not in plain


def test_the_300_cap_and_note_are_kept():
    mid = entry("a.mid", [("imports", "a.mid", "a.hub")])
    files = {"a/hub.py": entry("a.hub"), "a/mid.py": mid}
    tags = {"a/hub.py": tag("A"), "a/mid.py": tag("A")}
    for n in range(MAX_NODES + 5):
        files[f"a/u{n}.py"] = entry(f"a.u{n}", [("imports", f"a.u{n}", "a.mid")])
        tags[f"a/u{n}.py"] = tag("A")
    view = module_view({"files": files}, tags, "a.hub", two_steps=True)
    assert len(view.nodes) == MAX_NODES
    assert view.note.startswith(f"Showing {MAX_NODES} of")
