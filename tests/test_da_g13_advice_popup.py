"""G13 step 9a (Q3): design advice is a popup question with Switch (recommended) and Keep."""

import pytest

from agents import da_question_popup as qp
from agents import da_understand_advice as advice
from agents.da_understand_answers import popup_next
from db_table_functions.db_tbl_da_understand import UnderstandError, get_session
from tests.test_da_advice_buttons import RewordClient, _advised
from tests.test_da_understand_advice import rid

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def test_the_advice_question_has_switch_recommended_and_keep_with_a_reason(settings):
    after = _advised(settings)
    (question,) = qp.popup_questions(get_session(settings.db_path, rid(after)))

    assert question.kind == qp.ADVICE
    assert [(o.label, o.recommended, o.needs_reason) for o in question.options] == [
        ("Switch to json", True, False),
        ("Keep markdown", False, True),
        ("I need help", False, False),  # G13 Q4
    ]
    assert "You asked for markdown" in question.text


def test_finish_with_nothing_clicked_switches_and_records_the_note(settings):
    after = _advised(settings)
    client = RewordClient()

    done = popup_next(settings, rid(after), "", "", after.revision, client=client)

    assert done.record.expected_behaviour == "It writes the report as JSON"
    assert done.record.advice_notes == ["AV-1: switched markdown to json for SUMMARY (ADV-1)"]
    assert done.open_questions == 0
    assert any("Advice 1" in m.text for m in done.messages)


def test_keep_needs_a_reason_then_keeps_the_choice_and_the_advice_is_not_given_again(settings):
    after = _advised(settings)

    with pytest.raises(UnderstandError):
        popup_next(settings, rid(after), "Keep markdown", "okay", after.revision)
    done = popup_next(
        settings, rid(after), "Keep markdown", "The wiki needs markdown", after.revision,
        client=RewordClient(),
    )  # fmt: skip

    assert done.record.advice_notes[0].startswith("AV-1: kept markdown for SUMMARY")
    assert done.record.expected_behaviour == "It writes the report as markdown"
    assert advice.open_advice(get_session(settings.db_path, rid(after))) == []


def test_a_failed_switch_leaves_the_advice_open(settings):
    after = _advised(settings)

    done = popup_next(
        settings, rid(after), "", "", after.revision, client=RewordClient(reword_fails=True)
    )

    assert advice.SWITCH_FAILED.format(suggest="json", about="SUMMARY") in [
        m.text for m in done.messages
    ]
    assert done.record.advice_notes == [] and done.open_questions == 1
