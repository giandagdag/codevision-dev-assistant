"""G13 P7-2 (P7-c): a suggestion with two possible results gets no Recommended option."""

from agents.da_question_popup import _conflict_question, _gap_question
from agents.da_rule_conflicts import TWO_RESULTS_LINE, is_either_or, is_pure_reword
from pydantic_classes.da_request_record_models import Gap
from pydantic_classes.da_rule_conflict_models import RuleConflict

TWO = "then the output is 'ELIGIBLE for VOTING' or 'INPUT MUST BE A NUMERIC VALUE'"


def test_two_quoted_outputs_joined_by_or_are_flagged():
    assert is_either_or(TWO)
    assert is_either_or('it shows "A" or "B"')
    assert is_either_or("it returns a message or raises ValueError")
    assert not is_either_or("the output is 'ELIGIBLE for VOTING'")
    assert not is_either_or("it prints 'cats' and 'dogs', or nothing")


def test_gap_suggestion_with_two_results_has_no_recommended_option():
    gap = Gap(case="age", question="What?", suggested_criterion=f"Given 5, when run, {TWO}")

    question = _gap_question(gap)

    assert not any(o.recommended for o in question.options)
    assert TWO_RESULTS_LINE in question.text


def test_gap_suggestion_with_one_result_stays_recommended():
    gap = Gap(case="age", question="What?", suggested_criterion="Given 5, when run, then 'OK'")

    assert any(o.recommended for o in _gap_question(gap).options)


def test_conflict_wording_with_two_results_has_no_recommended_option():
    conflict = RuleConflict("AC-1", "CV-PY-003", "Not plain", TWO)

    question = _conflict_question(conflict, _session())

    assert not any(o.recommended for o in question.options)
    assert TWO_RESULTS_LINE in question.text


def test_an_either_or_wording_is_never_applied_as_a_reword():
    assert not is_pure_reword("then it prints 'A'", "then it prints 'A' or 'B'")


def _session():
    from pydantic_classes.da_request_record_models import RequestRecord, UnderstandSession

    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)
    return UnderstandSession(request_id=record.request_id, record=record)
