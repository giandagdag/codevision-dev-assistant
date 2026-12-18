"""Fix G25 A3: a failed Switch says why, comes back once without Switch, never loops (G25-3)."""

import pytest

from agents import da_question_popup as qp
from agents import da_understand_advice as advice
from agents.da_understand_answers import popup_next
from db_table_functions.db_tbl_da_understand import get_session
from tests.test_da_advice_buttons import RewordClient, _advised
from tests.test_da_understand_advice import rid

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _labels(settings, after):
    (question,) = qp.popup_questions(get_session(settings.db_path, rid(after)))
    return [(o.label, o.recommended) for o in question.options]


def test_g25_3_a_failed_switch_comes_back_once_without_switch(settings):
    after = _advised(settings)

    failed = popup_next(
        settings, rid(after), "", "", after.revision, client=RewordClient(reword_fails=True)
    )

    line = advice.SWITCH_FAILED.format(suggest="json", about="SUMMARY")
    assert line in [m.text for m in failed.messages]
    assert _labels(settings, failed) == [
        ("Keep markdown", False), ("My own answer", False), ("I need help", False),
    ]  # fmt: skip


def test_my_own_answer_replaces_the_sentence_and_records_it_as_switched(settings):
    after = _advised(settings)
    failed = popup_next(
        settings, rid(after), "", "", after.revision, client=RewordClient(reword_fails=True)
    )

    done = popup_next(
        settings, rid(failed), "My own answer", "It writes the report as CSV", failed.revision,
        client=RewordClient(),
    )  # fmt: skip

    assert done.record.expected_behaviour == "It writes the report as CSV"
    assert done.record.advice_notes == ["AV-1: switched markdown to It writes the report as CSV "
                                        "for SUMMARY (ADV-1)"]  # fmt: skip
    assert done.open_questions == 0


def test_a_second_failure_is_not_offered_again(settings, monkeypatch):
    after = _advised(settings)
    failed = popup_next(
        settings, rid(after), "", "", after.revision, client=RewordClient(reword_fails=True)
    )

    def gone(record, conflict):  # the sentence he typed over has vanished meanwhile
        raise ValueError("place gone")

    monkeypatch.setattr("agents.da_understand_answers.rules.with_wording", gone)
    twice = popup_next(
        settings, rid(failed), "My own answer", "CSV", failed.revision, client=RewordClient()
    )

    assert twice.open_questions == 0
    assert advice.RETRY_FAILED.format(suggest="CSV", about="SUMMARY") in [
        m.text for m in twice.messages
    ]
