"""Fix G23 Part 1a (U1, U3): a criterion's quoted result must be one of the listed outputs."""

from pathlib import Path

from agents import da_question_popup as qp
from agents.da_rule_conflicts import OUTPUT_RULE, plain_conflicts, record_fingerprint
from agents.da_understand_answers import _apply_conflict
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    RequestRecord,
    UnderstandSession,
)

LISTED = "'ELIGIBLE', 'NOT ELIGIBLE', 'INVALID INPUT'"
LONG_THEN = "It prints 'Invalid input: age is required.'"
PLAN = "specs/fix-g-23-plan.md"


def _record(outputs=LISTED, kind="failure", then=LONG_THEN):
    criterion = AcceptanceCriterion(
        id="AC-11", kind=kind, given="age is missing", when="the form is sent", then=then
    )
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, outputs=outputs,
        acceptance_criteria=[criterion],
    )  # fmt: skip


def _output(record):
    rulebook = load_rulebook_file(SEED_RULEBOOK_FILE)
    return [c for c in plain_conflicts(record, rulebook) if c.rule == OUTPUT_RULE]


def _session(record):
    session = UnderstandSession(request_id=record.request_id, record=record)
    session.rule_check_state = "ok"
    session.rule_check_for = record_fingerprint(record)
    session.rule_conflicts = _output(record)
    return session


def test_g23_1_a_result_outside_the_listed_outputs_is_a_blocking_conflict():
    (conflict,) = _output(_record())

    assert conflict.criterion == "AC-11"
    assert conflict.blocks
    assert "'Invalid input: age is required.'" in conflict.why
    assert "not one of the outputs in Inputs and outputs" in conflict.why


def test_g23_1_the_card_offers_the_listed_invalid_value_as_recommended():
    (question,) = qp.open_questions(_session(_record()))

    assert [o.shown for o in question.options] == [
        "Use 'INVALID INPUT' (Recommended)", "Add it to the outputs", "My own answer",
        "I need help",
    ]  # fmt: skip
    # the fix keeps the criterion's own Then and swaps only the quoted value
    assert question.detail == "It prints 'INVALID INPUT'"


def test_g23_1_two_error_like_values_or_a_success_scenario_give_no_use_button():
    two = _record(outputs="'INVALID AGE', 'INVALID NAME', 'OK'")
    success = _record(kind="success")

    for record in (two, success):
        (question,) = qp.open_questions(_session(record))
        assert [o.label for o in question.options] == [
            "Add it to the outputs", "My own answer", "I need help",
        ]  # fmt: skip


def test_g23_1_not_eligible_never_competes_with_invalid_input():
    (conflict,) = _output(_record(outputs="'ELIGIBLE', 'NOT ELIGIBLE'"))

    assert conflict.fix == ""  # no 'invalid' or 'error' value is listed


def test_g23_2_outputs_without_quotes_give_no_conflict():
    assert _output(_record(outputs="ELIGIBLE, NOT ELIGIBLE, INVALID INPUT")) == []


def test_an_apostrophe_inside_a_word_does_not_open_a_quote():
    outputs = "The applicant's result is 'ELIGIBLE', 'NOT ELIGIBLE' or 'INVALID INPUT'"

    assert _output(_record(outputs=outputs, then="It prints 'INVALID INPUT'")) == []


def test_a_listed_result_is_fine_whatever_its_case():
    assert _output(_record(then="It prints 'invalid input'")) == []


def test_use_writes_the_swapped_then_into_the_criterion():
    record = _record()
    session = _session(record)
    (question,) = qp.open_questions(session)

    new, line, ask = _apply_conflict(session, record, question, "Use 'INVALID INPUT'", "")

    assert new.acceptance_criteria[0].then == "It prints 'INVALID INPUT'"
    assert ask is None and "AC-11" in line


def test_add_it_to_the_outputs_appends_the_value_and_clears_the_conflict():
    record = _record()
    session = _session(record)
    (question,) = qp.open_questions(session)

    new, _, _ = _apply_conflict(session, record, question, qp.ADD_TO_OUTPUTS, "")

    assert new.outputs == f"{LISTED}, 'Invalid input: age is required.'"
    assert _output(new) == []


def test_g23_4_the_plan_states_the_u3_cause():
    plan = (Path(__file__).resolve().parents[1] / PLAN).read_text(encoding="utf-8")

    assert "## U3: the cause" in plan
    assert "different When" in plan and "_outcome_conflicts" in plan
