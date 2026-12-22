"""G16 Z6: a request saved with 3 open questions, question 2 answered and the popup closed still
opens, shows the reopen button and keeps question 2 (G16-5), on the untouched code and after G16."""

import pytest

from agents import da_question_popup as qp
from agents import da_understand_flow as flow
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from db_table_functions.db_tbl_da_understand import get_session
from layouts import da_question_popup_layout as popup
from tests import da_old_shapes
from tests.da_tree import by_id

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_the_closed_popup_row_opens_with_the_reopen_button_and_question_2(
    make_settings, monkeypatch
):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id = da_old_shapes.three_questions_popup_closed_request(settings)

    view = flow.get_understand_view(settings, request_id)
    assert view.open_questions == 3 and not view.popup_open

    session = get_session(settings.db_path, request_id)
    assert session.popup_index == 1  # Reopen shows question 2
    assert [a.key for a in session.question_answers] == ["gap:case 2"]
    assert qp.popup_questions(session)[1].key == "gap:case 2"

    page = cb.show_page(f"?request={request_id}", 0)
    reopen = by_id(page, popup.QUESTION_REOPEN_ID)
    assert reopen is not None and reopen.children == "Answer the open questions (3)"
