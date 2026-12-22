"""G22: at the folder step the bar shows two folder buttons, never three."""

from pathlib import Path

from agents import da_workspace_flow as flow
from callbacks.screen_callbacks import da_workspace_callbacks as callbacks
from layouts import da_developer_assistant_page as page
from layouts import da_workspace_panel as panel
from pydantic_classes.da_workspace_models import WorkspaceView

SRC = Path(__file__).resolve().parents[1] / "src"


def _flat(node):
    yield node
    kids = getattr(node, "children", None)
    for kid in kids if isinstance(kids, list) else [kids]:
        if kid is not None and not isinstance(kid, str):
            yield from _flat(kid)


def _start_bar(linked: bool):
    _, browser, _ = flow._buttons_for("start", "picker", False, linked)
    view = WorkspaceView.model_construct(
        step="start", mode="picker", buttons=[], browser_buttons=browser, note=""
    )
    return [c for c in _flat(page._workspace_buttons(view)) if hasattr(c, "variant")]


def _ids(buttons):
    return [b.id["index"] for b in buttons]


def test_g22_1_linked_start_is_use_then_pick_a_different_folder():
    buttons = _start_bar(linked=True)

    assert _ids(buttons) == [panel.USE_KEY, flow.CHANGE_FOLDER_KEY]
    use, pick = buttons
    assert use.style == {"display": "none"}  # the browser shows it as "Use /<name>"
    assert pick.children == "Pick a different folder" and pick.variant != "filled"
    # The browser names it "Use /<folder>" and fills it (G17 B2).
    assert "'Use /' + chip.name" in callbacks.USE_BODY and "'filled'" in callbacks.USE_BODY


def test_g22_2_unlinked_start_offers_only_choose_workspace_folder():
    buttons = _start_bar(linked=False)

    assert _ids(buttons) == [panel.USE_KEY, flow.CHOOSE_KEY]
    assert [b.children for b in buttons if b.style != {"display": "none"}] == [
        "Choose workspace folder"
    ]


def test_g22_4_no_screen_note_or_chat_line_says_change_folder():
    texts = [
        flow.CHANGE_FOLDER_LABEL,
        flow.different_folder_text("x"),
        flow._wrong_step_message("ws_ready"),
        *page.WORKSPACE_NOTES.values(),
    ]
    assert not [t for t in texts if "Change folder" in t]
    offenders = [
        p.name for p in SRC.rglob("*.py") if "Change folder" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []
