"""Fix G13 step 4 (L1): numbers keep their sign in the criterion compare."""

import pytest

from agents.da_rule_conflicts import _norm, plain_conflicts
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord


def _ac(number, given, then):
    return AcceptanceCriterion(
        id=f"AC-{number}", kind="success", given=given, when="max is called", then=then
    )


def _outcome(*criteria):
    record = RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, acceptance_criteria=list(criteria)
    )
    rulebook = load_rulebook_file(SEED_RULEBOOK_FILE)
    return [c for c in plain_conflicts(record, rulebook) if c.rule == "CONSISTENCY:outcome"]


def test_g13_1_negative_inputs_are_not_the_same_case():
    first = _ac(1, "The list is 5, 10, 3", "It returns 10")
    fifth = _ac(5, "The list is -5, -10, -3", "It returns -3")

    assert _outcome(first, fifth) == []


def test_g13_2_same_input_with_another_result_still_conflicts():
    first = _ac(1, "The list is 5, 10, 3", "It returns 10")
    sixth = _ac(6, "The list is 5, 10, 3", "It returns 7")

    assert [c.criterion for c in _outcome(first, sixth)] == ["AC-6"]


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [("-5", "5", False), ("1e100", "1E100", True), ("10.0", "10", True), ("+5", "5", True)],
)
def test_numbers_compare_as_numbers(one, other, same):
    assert (_norm(f"it returns {one}") == _norm(f"it returns {other}")) is same


def test_other_text_still_ignores_case_and_punctuation():
    assert _norm("Return the Text, now!") == _norm("return the text now")
    assert _norm("a-b") == "a b"  # a hyphen inside a word is not a sign
    assert _norm("max-5") == _norm("max 5")
