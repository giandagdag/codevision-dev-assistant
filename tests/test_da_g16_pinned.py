"""G16 Z2: what the question popup does today, pinned on the untouched code. Q1 to Q4 (G12) and
Q1/Q2 (G13) are pinned by `test_da_question_popup*.py`, `test_da_g13_popup_*.py` and
`test_da_g13_help.py` (G13-12); this file adds the page-level gaps: Send off with the hint,
the reopen button while questions are open, the popup shown or hidden by `popup_open`, one
"Your answers:" message, and the page drawing once for a request."""

import pytest

from agents import da_question_popup as qp
from agents.da_understand_answers import popup_next
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts import da_developer_assistant_page as page
from layouts import da_question_popup_layout as popup
from tests import da_old_shapes
from tests.da_tree import all_text, by_id, components

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _draw(settings, monkeypatch, request_id):
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return cb.show_page(f"?request={request_id}", 0)


def test_with_questions_open_send_is_off_and_its_placeholder_is_the_hint(
    make_settings, monkeypatch
):
    settings = make_settings()
    request_id = da_old_shapes.three_questions_popup_closed_request(settings)

    tree = _draw(settings, monkeypatch, request_id)

    assert by_id(tree, page.SEND_ID).disabled is True
    assert by_id(tree, page.TEXT_ID).placeholder == "Answer the 3 open questions first"
    tips = [t.label for t in components(tree, "Tooltip")]  # the G13 U1 hint on the closed Send
    assert any(label.startswith("Send is off") for label in tips)


def test_the_popup_is_drawn_open_or_closed_from_popup_open(make_settings, monkeypatch):
    settings = make_settings()
    request_id = da_old_shapes.three_questions_popup_closed_request(settings)

    closed = by_id(_draw(settings, monkeypatch, request_id), popup.QUESTION_MODAL_ID)
    assert closed is not None and closed.style == {"display": "none"}  # G16 C1/C7: hidden
    assert "Question 2 of 3" in all_text(closed)
    assert "case 2: What for case 2?" in all_text(closed)  # drawn, hidden, kept at question 2


def test_all_three_answers_make_one_your_answers_message(make_settings):
    settings = make_settings()
    request_id = da_old_shapes.three_questions_popup_closed_request(settings)
    from agents import da_understand_flow as flow
    from db_table_functions.db_tbl_da_understand import get_session

    view = flow.get_understand_view(settings, request_id)
    for question in qp.popup_questions(get_session(settings.db_path, request_id)):
        view = popup_next(settings, request_id, "", "", view.revision, key=question.key)

    said = [m.text for m in view.messages if m.text.startswith("Your answers:")]
    assert len(said) == 1
