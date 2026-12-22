"""G13 step 10 (A1, A2): the same advice for two places is one question; no "Since" part when the
reader is unknown. Callback level."""

from agents import da_question_popup as qp
from agents import da_understand_advice as advice
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import RequestRecord, UnderstandSession

RID = "CVDA-2026-0001"


def _item(about, asked="regex", consumer="", **more):
    return AdviceItem(
        about=about, asked=asked, suggest="pydantic", why="Checks are shorter",
        trade_off="One more import", consumer=consumer, **more,
    )  # fmt: skip


def _session(*items) -> UnderstandSession:
    record = RequestRecord(request_id=RID, rulebook_version=1)
    session = UnderstandSession(
        request_id=RID, record=record, step="correction", advice_state="ok",
        advice_open=list(items),
    )  # fmt: skip
    session.advice_for = advice.advice_fingerprint(record)
    return session


def test_same_advice_on_two_places_is_one_question_naming_both():  # G13-15
    session = _session(_item("SUMMARY"), _item("DD-1", asked="Regex"))  # case is ignored

    (question,) = qp.popup_questions(session)

    assert "You asked for regex (SUMMARY and DD-1)." in question.text
    assert [i.about for i in advice.group_by_key(session, question.key)] == ["SUMMARY", "DD-1"]
    assert len(session.advice_open) == 2  # nothing stored is rewritten


def test_different_advice_stays_separate_and_three_places_read_with_and():
    session = _session(_item("SUMMARY"), _item("AC-1", asked="xml"), _item("DD-1"), _item("AC-2"))

    questions = qp.popup_questions(session)

    assert len(questions) == 2
    assert "(SUMMARY, DD-1 and AC-2)" in questions[0].text


def test_no_since_part_without_a_reader_and_one_with_a_reader():  # A2
    plain = advice.advice_line(_item("SUMMARY"))
    assert "Since" not in plain and "of what the output" not in plain
    assert plain.startswith("You asked for regex (SUMMARY). I suggest pydantic: Checks are")
    assert "Since a person reads the output, I suggest" in advice.advice_line(
        _item("SUMMARY", consumer="person")
    )
