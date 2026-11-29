"""Fix G10 step 3: the advisor trigger names a "how" in the request (A1, G10-7)."""

import pytest

from agents.da_advisor_checks import (
    KIND_FORMAT,
    KIND_LIBRARY,
    KIND_STORAGE,
    KIND_TECHNIQUE,
    WORD_LISTS,
    how_matches,
)
from pydantic_classes.da_request_record_models import AcceptanceCriterion, Decision, RequestRecord


def _record(then="The result is shown", **changes) -> RequestRecord:
    criterion = AcceptanceCriterion(
        id="AC-1", kind="success", given="A sheet is loaded", when="They press go", then=then
    )
    base = {
        "request_id": "CVDA-2026-0001",
        "rulebook_version": 1,
        "acceptance_criteria": [criterion],
    }
    return RequestRecord(**(base | changes))


@pytest.mark.parametrize(
    ("kind", "word"), [(k, w) for k, words in WORD_LISTS.items() for w in words]
)
def test_every_listed_word_is_found(kind, word):
    found = how_matches(_record(objective=f"Use {word} for this"))
    assert [(m.word, m.kind, m.place) for m in found] == [(word, kind, "SUMMARY")]


def test_g10_7_nothing_named_means_no_match():
    record = _record(objective="Check that a rate is in range", then="The check says yes or no")
    assert how_matches(record) == []


def test_whole_words_only():
    assert how_matches(_record(objective="Run the command and the pdfs")) == []


def test_where_is_named_for_summary_criteria_and_decisions():
    decision = Decision(
        question="Which format?", choice="Markdown", decided_at="2026-11-29T00:00:00Z"
    )
    record = _record(
        then="The file is JSON", objective="An Excel ingestion module", decisions=[decision]
    )
    found = {(m.word, m.place) for m in how_matches(record)}
    assert found == {("excel", "SUMMARY"), ("json", "AC-1"), ("markdown", "DD-1")}


def test_a_named_library_counts():
    record = _record(then="The rows are read with the openpyxl library")
    found = how_matches(record)
    assert [(m.word, m.kind, m.place) for m in found] == [("openpyxl", KIND_LIBRARY, "AC-1")]


def test_kinds_are_the_four_names():
    assert {KIND_FORMAT, KIND_STORAGE, KIND_TECHNIQUE, KIND_LIBRARY} == {
        "format", "storage", "technique", "library",
    }  # fmt: skip
