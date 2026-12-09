import pytest

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests import da_old_shapes as shapes

pytestmark = pytest.mark.usefixtures("published_rulebook")


def walk(node, path=""):
    if isinstance(node, (list, tuple)):
        for i, n in enumerate(node):
            yield from walk(n, f"{path}[{i}]")
    elif hasattr(node, "to_plotly_json"):
        props = node.to_plotly_json()["props"]
        for key in ("color", "c", "bg"):
            if key in props and not isinstance(props[key], str):
                yield f"{path}.{type(node).__name__}.{key}={props[key]!r} id={props.get('id')}"
        yield from walk(props.get("children"), f"{path}.{type(node).__name__}")


def test_probe(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id, _ = shapes.restore_picker_with_untested_edits(settings)
    found = list(walk(cb.show_page(f"?request={request_id}", 0)))
    # G15 step 3 cause, no browser: two cells carry bg=None. Step 4 flips this to `== []`.
    assert len(found) == 2 and all(".bg=None" in line for line in found)
