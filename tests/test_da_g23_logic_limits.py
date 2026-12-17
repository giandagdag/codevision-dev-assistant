"""Fix G23 Part 1b: U2 (LOGIC card names both criteria) and U4 (a limit needs a number)."""

import json

import pytest

from agents import da_question_popup as qp
from agents import da_rule_check_agent as agent
from agents.da_rule_conflicts import LIMIT_CASE, limit_gap, record_fingerprint
from agents.da_understand_answers import UnderstandError, _apply_conflict, _apply_gap
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    RequestRecord,
    UnderstandSession,
)
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests.test_da_rule_check_agent import Scripted


def _criterion(number, given, then):
    return AcceptanceCriterion(
        id=f"AC-{number}", kind="failure", given=given, when="the age is checked", then=then
    )


def _logic_session():
    record = RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1,
        acceptance_criteria=[
            _criterion(10, "the age is missing", "It prints 'INVALID INPUT'"),
            _criterion(11, "the age is None", "It prints 'Age is required.'"),
        ],
    )  # fmt: skip
    why = "AC-10 (missing) and AC-11 (None) are the same kind of bad input."
    session = UnderstandSession(request_id=record.request_id, record=record)
    session.rule_check_state = "ok"
    session.rule_check_for = record_fingerprint(record)
    session.rule_conflicts = [RuleConflict("AC-11", "LOGIC", why, "")]
    return record, session


def test_g23_3_one_question_names_both_criteria_and_offers_each_result():
    _, session = _logic_session()

    (question,) = qp.open_questions(session)

    for words in ("AC-10", "AC-11", "Which is right?"):
        assert words in question.text
    assert [o.label for o in question.options] == [
        "Use 'It prints 'INVALID INPUT''", "Use 'It prints 'Age is required.''",
        "My own answer", "I need help",
    ]  # fmt: skip
    assert not any(o.recommended for o in question.options)


def test_g23_3_picking_a_result_writes_it_into_the_other_criterion():
    record, session = _logic_session()
    (question,) = qp.open_questions(session)

    new, _, _ = _apply_conflict(session, record, question, question.options[0].label, "")

    assert [c.then for c in new.acceptance_criteria] == ["It prints 'INVALID INPUT'"] * 2


def test_g23_3_the_pair_card_offers_the_suggested_wording_when_the_ai_gave_one():
    record, session = _logic_session()
    fix = "It prints 'INVALID INPUT' for a missing age."
    session.rule_conflicts = [RuleConflict("AC-11", "LOGIC", "AC-10 is the same.", fix)]
    (question,) = qp.open_questions(session)

    assert qp.USE_WORDING in [o.label for o in question.options]
    new, _, _ = _apply_conflict(session, record, question, qp.USE_WORDING, "")

    assert new.acceptance_criteria[1].then == fix


def test_g23_3_a_missing_second_criterion_falls_back_to_one_criterion_words():
    record, session = _logic_session()
    session.rule_conflicts = [RuleConflict("AC-11", "LOGIC", "AC-99 is the same.", "")]

    (question,) = qp.open_questions(session)

    assert "may expect the wrong result" in question.text


def test_g23_3_the_prompt_asks_for_the_grouping_and_names_both_criteria():
    prompt = agent.PROMPT_FILE.read_text(encoding="utf-8")

    assert "Group the negative criteria by kind of bad input" in prompt
    assert '"rule": "LOGIC" and name both criteria' in prompt


def test_g23_3_the_fake_rule_check_returns_logic_and_confirm_is_blocked(seed_rulebook):
    record, _ = _logic_session()
    why = "AC-10 and AC-11 are the same kind of bad input."
    item = {"criterion": "AC-11", "rule": "LOGIC", "why": why, "fix": ""}
    reply = json.dumps({"conflicts": [item]})

    result = agent.run_rule_check(None, record, seed_rulebook, Scripted(reply))

    assert [(c.criterion, c.rule, c.blocks) for c in result.conflicts] == [("AC-11", "LOGIC", True)]


def _summary_record(text, **fields):
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, expected_behaviour=text, **fields
    )


def test_g23_5_a_limit_without_a_number_is_one_gap_with_the_matching_question():
    gap = limit_gap(_summary_record("Reject usernames that are too short."))

    assert gap.case == LIMIT_CASE
    assert gap.question == "What are the minimum and maximum lengths?"


@pytest.mark.parametrize(
    ("text", "question"),
    [("The minimum is checked.", "What is the minimum?"),
     ("Print at most what fits.", "What is the maximum?")],
)  # fmt: skip
def test_g23_5_the_question_follows_the_word_found(text, question):
    assert limit_gap(_summary_record(text)).question == question


def test_g23_5_a_number_in_the_sentence_or_a_limit_line_satisfies_it():
    assert limit_gap(_summary_record("Usernames need at least 7 characters.")) is None
    with_line = _summary_record("Usernames can be too short.", inputs="Limit: 7 to 20")
    assert limit_gap(with_line) is None


def test_g23_5_the_gap_reaches_the_rule_check_result(seed_rulebook):
    record = _summary_record("Reject usernames that are too short.")

    result = agent.run_rule_check(None, record, seed_rulebook, Scripted('{"conflicts": []}'))

    assert [g.case for g in result.gaps] == [LIMIT_CASE]


def test_g23_5_his_answer_writes_a_limit_line_into_the_inputs():
    record = _summary_record("Reject usernames that are too short.", inputs="A username")
    session = UnderstandSession(request_id=record.request_id, record=record)
    session.rule_check_state = "ok"
    session.rule_check_for = record_fingerprint(record)
    session.gaps = [limit_gap(record)]
    (question,) = qp.open_questions(session)

    new, _, _ = _apply_gap(session, record, question, qp.OWN_ANSWER, "min 3, max 20")

    assert new.inputs == "A username\nLimit: min 3, max 20"
    assert limit_gap(new) is None
    with pytest.raises(UnderstandError):
        _apply_gap(session, record, question, qp.OWN_ANSWER, "some length")
