"""G13 step 5: LOGIC conflicts (L3) and the loop breaker (L2)."""

import json

from agents import da_question_popup as qp
from agents import da_rule_check_agent as agent
from agents.da_rule_conflicts import record_fingerprint
from agents.da_understand_answers import _with_replaced
from agents.da_understand_rules import conflict_lines, gate_lines
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    RequestRecord,
    UnderstandSession,
)
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests.test_da_rule_check_agent import Scripted

RID = "CVDA-2026-0001"


def _record(then: str) -> RequestRecord:
    item = AcceptanceCriterion(
        id="AC-5", kind="failure", given="A loan of 10", when="It is rounded", then=then
    )
    return RequestRecord(request_id=RID, rulebook_version=1, acceptance_criteria=[item])


def _session(then: str, **changes) -> UnderstandSession:
    record = _record(then)
    session = UnderstandSession(request_id=RID, record=record, rule_check_state="ok")
    session.rule_check_for = record_fingerprint(record)
    for name, value in changes.items():
        setattr(session, name, value)
    return session


def test_logic_conflict_is_kept_named_without_a_rule_and_blocks(seed_rulebook):  # G13-4
    reply = json.dumps({"conflicts": [
        {"criterion": "AC-5", "rule": "LOGIC", "why": "10 rounded is not -3",
         "fix": "It returns 10"}
    ]})  # fmt: skip
    result = agent.run_rule_check(None, _record("It returns -3"), seed_rulebook, Scripted(reply))

    assert [c.rule for c in result.conflicts] == ["LOGIC"]
    (line,) = conflict_lines(result.conflicts)
    assert "AC-5 may expect the wrong result: 10 rounded is not -3." in line
    assert "Suggested: It returns 10" in line
    assert "rule" not in line.replace("result", "")
    session = _session("It returns -3", rule_conflicts=result.conflicts)
    assert gate_lines(session) == [line]  # blocks Confirm like any open conflict


def test_prompt_tells_the_ai_about_logic(seed_rulebook):
    prompt = agent.build_prompt(_record("x"), seed_rulebook)

    assert "LOGIC" in prompt and "Never cite a coding rule for a wrong result" in prompt


def test_a_suggestion_that_puts_back_a_replaced_value_has_no_recommended_option():  # G13-3
    back = RuleConflict("AC-5", "LOGIC", "Looks wrong.", "10")
    session = _session("-3", rule_conflicts=[back], replaced_results={"AC-5": ["10"]})
    (question,) = qp.open_questions(session)

    assert not any(o.recommended for o in question.options)
    assert [o.label for o in question.options] == [qp.ASK_SENIOR, qp.OWN_ANSWER, qp.NEED_HELP]
    assert question.text == (
        "Two checks disagree about AC-5: one suggests -3, the other 10. "
        "Please write the correct result."
    )


def test_a_new_suggestion_still_gets_the_recommended_option():
    other = RuleConflict("AC-5", "LOGIC", "Looks wrong.", "7")
    session = _session("-3", rule_conflicts=[other], replaced_results={"AC-5": ["10"]})
    (question,) = qp.open_questions(session)

    assert question.options[0].recommended


def test_numbers_compare_with_their_sign_in_the_history():
    back = RuleConflict("AC-5", "LOGIC", "x", "-3")
    session = _session("3", rule_conflicts=[back], replaced_results={"AC-5": ["3"]})
    (question,) = qp.open_questions(session)

    assert question.options[0].recommended  # -3 is not 3


def test_history_keeps_the_replaced_value_and_old_sessions_have_none():
    session = _session("10")
    assert session.replaced_results == {}
    history = _with_replaced(_record("10"), _record("-3"), session)

    assert history == {"AC-5": ["10"]}
    assert _with_replaced(_record("-3"), _record("-3"), session) == {}
