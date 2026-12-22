"""G11 step 7 (W3): the hover card lines for module, capability and function bubbles."""

from dash import Dash

from callbacks.screen_callbacks import da_capability_map_callbacks as cb
from layouts.da_capability_map_view import (
    HOVER_CAPABILITY_CLICK,
    HOVER_MODULE_CLICK,
    MAP_HOVER_ID,
    hover_lines,
    map_shell,
)

GRAPH = {"files": {
    "agents/md_writer.py": {"module": "agents.md_writer", "defs": {"write": 1, "tidy": 2},
                            "unresolved": 3,
                            "edges": [["imports", "agents.md_writer", "agents.md_utils"]]},
    "agents/md_utils.py": {"module": "agents.md_utils", "defs": {"clean": 1}, "edges": []},
    "agents/pay.py": {"module": "agents.pay", "defs": {}, "edges": [
        ["imports", "agents.pay", "agents.md_utils"]]},
}}
TAGS = {"agents/md_writer.py": {"capability": "Markdown", "status": "approved"}}


def test_module_card_has_the_facts_and_a_source_relative_path():
    lines = hover_lines(GRAPH, {}, {"id": "agents.md_utils", "kind": "module"})
    assert lines[0] == "agents.md_utils" and lines[1] == "File: agents/md_utils.py"
    assert "Used by 2 modules, uses 0" in lines
    assert "Functions: 1, unresolved calls: 0" in lines and lines[-1] == HOVER_MODULE_CLICK
    assert not any(":\\" in line or line.startswith("File: /") for line in lines)


def test_capability_and_function_cards():
    caps = hover_lines(GRAPH, {}, {"id": "Unassigned", "kind": "capability"})
    assert caps[1] == "3 programs" and caps[-1] == HOVER_CAPABILITY_CLICK
    func = hover_lines(GRAPH, {}, {"id": "agents.md_writer.write", "label": "write",
                                   "kind": "function"})
    assert func == ["write (function)", "In module: agents.md_writer"]
    assert hover_lines(GRAPH, {}, None) == []
    assert hover_lines(None, {}, {"id": "x", "kind": "module"}) == []


def test_the_hover_box_is_in_the_shell_and_the_callback_registers():
    app = Dash(__name__, suppress_callback_exceptions=True)
    app.layout = map_shell()
    cb.register_da_capability_map_callbacks(app)
    assert any(MAP_HOVER_ID in key for key in app.callback_map)
