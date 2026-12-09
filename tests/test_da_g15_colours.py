"""Fix G15 L5 (G15-4): no Mantine colour prop the browser cannot parse.

Walks the drawn trees of the old-data pack (every request status) and the two G15 states, and
fails on a `color`, `c` or `bg` that is not a string, a Mantine theme colour (with an optional
shade, `blue.6`), a Mantine text keyword, a hex/rgb/hsl/var() value or a plain CSS colour word.
"""

import re

import pytest

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests import da_old_shapes as shapes

pytestmark = pytest.mark.usefixtures("published_rulebook")

THEME = {
    "dark", "gray", "red", "pink", "grape", "violet", "indigo", "blue", "cyan", "teal",
    "green", "lime", "yellow", "orange",
}
KEYWORDS = {"dimmed", "bright", "text", "body", "anchor", "error", "white", "black",
            "transparent", "inherit", "primary"}
CSS_WORDS = {"gray", "grey", "silver", "gold", "purple", "brown", "navy", "maroon", "olive"}
FUNCTIONAL = re.compile(r"^(#[0-9a-fA-F]{3,8}|(rgb|rgba|hsl|hsla|var|light-dark)\(.+\))$")


def _valid(value) -> bool:
    if not isinstance(value, str) or not value:
        return False
    base = value.split(".")[0] if re.fullmatch(r"[a-z]+\.\d", value) else value
    return base in THEME | KEYWORDS | CSS_WORDS or bool(FUNCTIONAL.match(value))


def bad_colours(node, path=""):
    if isinstance(node, (list, tuple)):
        for i, child in enumerate(node):
            yield from bad_colours(child, f"{path}[{i}]")
    elif hasattr(node, "to_plotly_json"):
        props = node.to_plotly_json()["props"]
        here = f"{path}.{type(node).__name__}"
        for key in ("color", "c", "bg"):
            if key in props and not _valid(props[key]):
                yield f"{here}.{key}={props[key]!r}"
        for key, value in props.items():  # components kept in other props (labels, rightSection)
            nested = isinstance(value, (list, tuple)) or hasattr(value, "to_plotly_json")
            if key != "children" and nested:
                yield from bad_colours(value, f"{here}.{key}")
        yield from bad_colours(props.get("children"), here)


def test_no_unparseable_colour_in_the_drawn_pages(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    pack = shapes.build_old_data_pack(settings)
    pack["restore_picker"] = shapes.restore_picker_with_untested_edits(settings)[0]
    found = []
    for label, request_id in pack.items():
        found += [f"{label}: {f}" for f in bad_colours(cb.show_page(f"?request={request_id}", 0))]
    found += [f"home: {f}" for f in bad_colours(cb.show_page("", 0))]
    assert found == []


def test_the_checker_catches_a_missing_colour_and_a_custom_word():
    import dash_mantine_components as dmc

    tree = [dmc.Text("x", c=None), dmc.Badge("y", color="fancy"), dmc.Text("z", c="red.6")]
    assert len(list(bad_colours(tree))) == 2
