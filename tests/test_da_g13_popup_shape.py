"""G13 step 9g (P7-4, P7-6): a question always has options; Build is first and filled."""

from types import SimpleNamespace

from agents import da_question_popup as qp
from layouts import da_developer_assistant_page as page
from layouts import da_question_popup_layout as popup
from pydantic_classes.da_workspace_models import WorkspaceView


def _flat(node):
    """Every component below `node`, in reading order."""
    yield node
    kids = getattr(node, "children", None)
    for kid in kids if isinstance(kids, list) else [kids]:
        if kid is not None and not isinstance(kid, str):
            yield from _flat(kid)


def test_question_without_options_gets_my_own_answer_and_one_log_line(caplog):  # P7-e
    bare = qp.Question("gap:x", qp.GAP, "A question with nothing to pick", ())
    session = SimpleNamespace(request_id="REQ-0001")
    with caplog.at_level("WARNING"):
        fixed = qp._with_fallback(session, bare)
    assert [o.label for o in fixed.options] == [qp.OWN_ANSWER]
    line = " ".join(r.getMessage() for r in caplog.records)
    assert "REQ-0001" in line and "gap" in line and "DA-E-" in line
    assert "nothing to pick" not in line  # no question text in the log


def test_question_with_options_is_left_alone():
    ok = qp.Question("gap:x", qp.GAP, "q", (qp.Option("A"),))
    assert qp._with_fallback(SimpleNamespace(request_id="R"), ok) is ok


def test_back_and_next_are_always_drawn_even_for_one_question():
    one = qp.Question("gap:x", qp.GAP, "q", (qp.Option("A"), qp.Option(qp.OWN_ANSWER, own=True)))
    ids = [getattr(c, "id", None) for c in _flat(popup.question_modal([one], 0, {}))]
    assert popup.QUESTION_BACK_ID in ids and popup.QUESTION_NEXT_ID in ids


def test_build_is_first_and_filled_change_folder_is_light():  # P7-g
    view = WorkspaceView.model_construct(
        step="ws_ready", mode="picker", buttons=[],
        browser_buttons=[("change_folder", "Pick a different folder")], note="",
    )  # fmt: skip
    buttons = [c for c in _flat(page._workspace_buttons(view)) if hasattr(c, "variant")]
    visible = [b for b in buttons if not (b.style or {}).get("display") == "none"]
    assert visible[0].children == page.BUILD_LABEL
    assert visible[0].variant == "filled"
    folder = next(b for b in visible if b.children == "Pick a different folder")
    assert folder.variant != "filled"
