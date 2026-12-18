"""Fix G25 old-data row (G12 R1): an open advice question saved before G25 still reads and shows."""

import pytest

from agents import da_question_popup as qp
from db_table_functions.db_tbl_da_understand import get_session
from pydantic_classes.da_request_record_models import UnderstandSession
from tests.test_da_advice_buttons import _advised
from tests.test_da_understand_advice import rid

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_a_session_saved_before_g25_has_no_failed_list_and_keeps_switch(make_settings):
    settings = make_settings()
    after = _advised(settings)
    saved = get_session(settings.db_path, rid(after)).model_dump()
    del saved["advice_failed"]  # an old save never had this field

    old = UnderstandSession.model_validate(saved)

    assert old.advice_failed == []
    (question,) = qp.popup_questions(old)
    assert question.options[0].label == "Switch to json" and question.options[0].recommended
