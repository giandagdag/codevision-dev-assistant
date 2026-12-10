"""Fix G10 step 1: the output_consumer field and the plain filler (P1, P3)."""

import pytest

from agents.da_purpose import (
    CONSUMER_WORDS,
    accepted_consumer,
    consumer_from_text,
    produces_output,
    with_consumer,
)
from agents.da_understand_checks import build_candidate
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    InterpreterReply,
    RequestRecord,
)


def test_reading_a_file_and_returning_a_number_is_not_asked():
    from agents.da_purpose import needs_purpose_question

    record = _record(
        objective="Read a CSV file and add up the amounts", outputs="The total as a number"
    )

    assert not needs_purpose_question(record)


def _record(**changes) -> RequestRecord:
    criterion = AcceptanceCriterion(
        id="AC-1", kind="success", given="A sheet is loaded", when="They press go", then="Done"
    )
    base = {
        "request_id": "CVDA-2026-0001",
        "rulebook_version": 1,
        "acceptance_criteria": [criterion],
    }
    return RequestRecord(**(base | changes))


def test_old_record_reads_as_empty():
    data = _record().model_dump()
    del data["output_consumer"]
    assert RequestRecord.model_validate(data).output_consumer == ""


@pytest.mark.parametrize(
    ("kind", "word"), [(k, w) for k, words in CONSUMER_WORDS.items() for w in words]
)
def test_every_word_fills_its_kind(kind, word):
    assert consumer_from_text(_record(objective=f"Write the summary {word} today")) == kind


def test_no_clear_reader_is_empty():
    assert consumer_from_text(_record(objective="An Excel ingestion module")) == ""


def test_two_kinds_make_mixed():
    text = "Write a file for the knowledge base that is also loaded into the limits program"
    assert consumer_from_text(_record(objective=text)) == "mixed"


def test_whole_words_only():
    assert consumer_from_text(_record(objective="Handle a capital storage rate")) == ""


def test_ai_value_outside_the_five_is_dropped():
    assert accepted_consumer("program") == "program"
    assert accepted_consumer(" Person ") == "person"
    assert accepted_consumer("robot") == ""
    assert accepted_consumer(["program"]) == ""


def test_reply_update_is_kept_only_when_valid_and_never_over_a_known_value():
    good = InterpreterReply(updates={"output_consumer": "program"})
    assert build_candidate(_record(), good).output_consumer == "program"
    bad = InterpreterReply(updates={"output_consumer": "robot"})
    assert build_candidate(_record(), bad).output_consumer == ""
    assert build_candidate(_record(output_consumer="person"), good).output_consumer == "person"


def test_q_6_purpose_question_only_for_files():
    """G12 Q8: a function returning a number is not asked who reads the file."""
    from agents.da_purpose import needs_purpose_question

    number = _record(objective="Count the characters in a text", outputs="The number of characters")
    assert not needs_purpose_question(number)
    assert needs_purpose_question(_record(outputs="A markdown file"))
    assert not needs_purpose_question(_record(outputs="A markdown file", output_consumer="person"))


def test_produces_output():
    assert produces_output(_record(outputs="A markdown file"))
    assert produces_output(_record(objective="An Excel module that creates markdown"))
    assert not produces_output(_record(objective="Check that a rate is in range"))


def test_with_consumer_fills_only_when_empty():
    record = _record(objective="Rates to load into the limits program")
    assert with_consumer(record).output_consumer == "program"
    kept = _record(objective="Rates to load into the limits program", output_consumer="person")
    assert with_consumer(kept).output_consumer == "person"
