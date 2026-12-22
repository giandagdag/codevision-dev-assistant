"""G11 step 9 (H2, H3): how a program was placed, shown on the map and in Browse modules."""

from types import SimpleNamespace

from agents.da_capability_map import MapView
from callbacks.screen_callbacks import da_capability_map_callbacks as cb
from layouts.da_admin_catalog_panels import HOW_PLACED_HEAD, modules_table
from layouts.da_capability_map_view import details_lines, hover_lines, panel_lines

GRAPH = {"files": {
    "agents/md_writer.py": {"module": "agents.md_writer", "defs": {}, "edges": [
        ["imports", "agents.md_writer", "agents.md_utils"]]},
    "agents/md_utils.py": {"module": "agents.md_utils", "defs": {}, "edges": []},
}}

RAW = {"agents/md_utils.py": {"state": "approved", "decided_at": "2026-11-27T02:00:00+00:00"}}
CAPS = [SimpleNamespace(name="Markdown", path_patterns=["agents/md_writer.py"], kind="Business")]


def _text(component) -> str:
    if isinstance(component, str):
        return component
    kids = getattr(component, "children", None)
    kids = kids if isinstance(kids, list) else [kids]
    return " ".join(_text(k) for k in kids if k is not None)


def test_hover_and_details_show_the_line(monkeypatch):
    monkeypatch.setattr(cb, "read_tags", lambda: RAW)
    monkeypatch.setattr(cb, "catalog_capabilities", lambda: CAPS)
    placed = cb.module_placed(GRAPH, "agents.md_utils")
    assert placed == "AI tag, confirmed by Admin, 27 Nov"
    hover = hover_lines(GRAPH, {}, {"id": "agents.md_utils", "kind": "module"}, placed)
    assert f"Placed by: {placed}" in hover
    view = MapView(details={"capability": "x", "functions": [], "callers": [], "callees": [],
                            "unresolved": 0, "placed": placed})
    assert f"Placed by: {placed}" in details_lines(view)
    assert cb.module_placed(GRAPH, "no.such") == ""


def test_level_1_focus_line(monkeypatch):
    monkeypatch.setattr(cb, "read_tags", lambda: RAW)
    monkeypatch.setattr(cb, "catalog_capabilities", lambda: CAPS)
    line = cb.focus_placed(GRAPH, {}, "Unassigned")
    assert line.startswith("Placed: ") and "AI tag" in line
    panel = {"out": [], "in": [], "top_programs": []}
    assert panel_lines("Unassigned", panel, line)[1] == line
    assert cb.focus_placed(GRAPH, {}, "") == ""


def test_browse_modules_has_a_how_placed_column():
    text = _text(modules_table(CAPS, ["agents/md_utils.py"], {}, "Markdown",
                               unassigned_only=False, tags=RAW))
    assert HOW_PLACED_HEAD in text and "AI tag, confirmed by Admin, 27 Nov" in text
