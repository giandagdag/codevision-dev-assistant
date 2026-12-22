"""G15 L3 (browser half): the hand-written error boundary, as a Dash component.

The JavaScript is da_part_boundary.js. It is put straight into the page (like da_workspace.js), so
nothing is needed from CodeVision's `assets` folder. Dash draws any component whose namespace is a
browser global, so these two classes are all the Python side needs.
"""

import sys
from pathlib import Path

from dash.development.base_component import Component

# #205: Dash imports a component's namespace by its bare name while it draws. Give it this module,
# never a second copy (src/web is on the path when the server file is started as a script).
sys.modules["da_part_boundary"] = sys.modules[__name__]

SCRIPT = Path(__file__).with_name("da_part_boundary.js").read_text(encoding="utf-8")

# The script must run after React is loaded; Dash's own renderer start comes after {%scripts%}.
INDEX_WITH_BOUNDARY = "{%scripts%}\n<script>\n" + SCRIPT + "\n</script>"


def add_boundary(app) -> None:
    """Put the boundary script in the app's page."""
    app.index_string = app.index_string.replace("{%scripts%}", INDEX_WITH_BOUNDARY)

BROWSER_ERROR_TEXT = (
    "Part of this page could not be drawn ({code}). Your work is saved. Send this code and the "
    "browser console lines to the Developer Assistant team."
)


class PartBoundary(Component):
    """Shows `message` (with {code} filled in) in place of children that throw in the browser."""

    _namespace = "da_part_boundary"
    _type = "PartBoundary"
    _prop_names = ["children", "id", "message"]
    _valid_wildcard_attributes: list[str] = []
    available_properties = _prop_names
    available_wildcard_properties: list[str] = []

    def __init__(self, children=None, message=BROWSER_ERROR_TEXT, **kwargs):
        super().__init__(children=children, message=message, **kwargs)


class Thrower(Component):
    """Test helper: a part that throws while the browser draws it."""

    _namespace = "da_part_boundary"
    _type = "Thrower"
    _prop_names = ["id"]
    _valid_wildcard_attributes: list[str] = []
    available_properties = _prop_names
    available_wildcard_properties: list[str] = []

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
