"""G13 step 6: one question per fix (L4), severity decides blocking (L5), dropped conflicts (L6)."""

import json
import logging
from types import SimpleNamespace

from agents import da_question_popup as qp
from agents import da_rule_check_agent as agent
from agents.da_rule_conflicts import record_fingerprint
from agents.da_understand_rules import exception_prompt_lines, gate_lines, rule_note_lines
from layouts.da_developer_assistant_page import _summary_panel
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    RequestRecord,
    UnderstandSession,
)
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests.test_da_rule_check_agent import Scripted

RID = "CVDA-2026-0001"


def _record(then="It prints NO INPUT PROVIDED") -> RequestRecord:
    item = AcceptanceCriterion(
        id="AC-5", kind="failure", given="No input is given", when="The tool runs", then=then
    )
    return RequestRecord(request_id=RID, rulebook_version=1, acceptance_criteria=[item])


def _reply(*items) -> str:
    base = {"criterion": "AC-5", "why": "Not plain", "fix": "It prints a clear message"}
    return json.dumps({"conflicts": [base | item for item in items]})


def _run(seed_rulebook, *items, record=None):
    return agent.run_rule_check(
        None, record or _record(), seed_rulebook, Scripted(_reply(*items))
    ).conflicts


def _session(conflicts, record=None) -> UnderstandSession:
    record = record or _record()
    session = UnderstandSession(
        request_id=RID, record=record, rule_check_state="ok", rule_conflicts=conflicts
    )
    session.rule_check_for = record_fingerprint(record)
    return session


def test_same_fix_on_one_item_is_one_question_naming_every_rule(seed_rulebook):  # G13-5
    found = _run(seed_rulebook, {"rule": "CV-PY-001"}, {"rule": "CV-PY-005"})
    assert len(found) == 1
    assert found[0].rule == "CV-PY-001, CV-PY-005"
    assert not found[0].blocks  # CV-PY-001 is Should fix, CV-PY-005 FYI: only a note

    must = seed_rulebook.model_copy(deep=True)
    for rule in must.rules:
        if rule.rule_id in ("CV-PY-001", "CV-PY-005"):
            rule.severity = "must_fix"
    (merged,) = _run(must, {"rule": "CV-PY-001"}, {"rule": "CV-PY-005"})
    (question,) = qp.open_questions(_session([merged]))
    assert "CV-PY-001" in question.text and "CV-PY-005" in question.text


def test_a_different_fix_stays_a_separate_question(seed_rulebook):
    found = _run(seed_rulebook, {"rule": "CV-PY-001"}, {"rule": "CV-PY-005", "fix": "Say sorry"})

    assert len(found) == 2


def test_should_fix_and_fyi_are_notes_and_must_fix_blocks(seed_rulebook):  # G13-6
    (fyi,) = _run(seed_rulebook, {"rule": "CV-PY-005"})
    assert fyi.severity == "fyi" and not fyi.blocks
    session = _session([fyi])
    assert gate_lines(session) == [] and qp.open_questions(session) == []
    notes = rule_note_lines([fyi])
    assert len(notes) == 1 and "AC-5" in notes[0]

    must = seed_rulebook.model_copy(deep=True)
    for rule in must.rules:
        if rule.rule_id == "CV-PY-005":
            rule.severity = "must_fix"
    (blocking,) = _run(must, {"rule": "CV-PY-005"})
    assert gate_lines(_session([blocking]))


def test_notes_reach_the_summary_tab_and_the_prompts(seed_rulebook):
    record = _record().model_copy(update={"rule_notes": ["AC-5: Some rule: Not plain."]})
    assert "Rule notes (advice" in exception_prompt_lines(record)
    view = SimpleNamespace(
        record=record, visible_fields=[], changed_fields=[], progress_text="", answered_count=0,
        request=SimpleNamespace(follows_request_id=None), rule_check_note="", advice_cards=[],
    )  # fmt: skip

    assert "Rule notes" in str(_summary_panel(view))
    assert exception_prompt_lines(_record()) == ""


def test_other_kinds_still_block_whatever_the_severity():
    for rule in ("LOGIC", "CONSISTENCY:outcome", "LIB:requests", "ZONE:x", "CHARTER:x:1"):
        assert RuleConflict("AC-5", rule, "why", "fix").blocks


def test_old_conflict_without_severity_reads_as_blocking():
    assert RuleConflict("AC-5", "CV-PY-001", "why", "fix").blocks  # G13 old data: no severity


def test_a_conflict_saying_the_request_complies_is_dropped_and_only_counts_are_logged(
    seed_rulebook, caplog
):
    caplog.set_level(logging.WARNING)
    why = "AC-5 complies with the rule SECRETWORD"
    found = _run(seed_rulebook, {"rule": "CV-PY-001", "why": why})

    assert found == []
    assert "SECRETWORD" not in caplog.text and "says it complies" in caplog.text


def test_a_fix_that_only_repeats_the_criterion_is_dropped(seed_rulebook):  # G13-7
    record = _record("It raises ValueError with the message 'Name is required'")
    same = {"rule": "CV-PY-001", "fix": "It raises ValueError with the message 'Name is required'"}

    assert _run(seed_rulebook, same, record=record) == []


def test_a_fix_with_a_new_quote_or_error_type_is_kept(seed_rulebook):  # review round 1
    record = _record("It raises ValueError with the message 'Name is required'")
    quote = {"rule": "CV-PY-001", "fix": "It raises ValueError with the message 'Name is missing'"}
    error = {"rule": "CV-PY-001", "fix": "It raises TypeError with the message 'Name is required'"}

    assert len(_run(seed_rulebook, quote, record=record)) == 1
    assert len(_run(seed_rulebook, error, record=record)) == 1


def test_a_fix_with_a_new_number_is_kept_even_when_the_sign_is_the_only_change(seed_rulebook):
    record = _record("It returns 3 for the loan")
    found = _run(seed_rulebook, {"rule": "CV-PY-001", "fix": "It returns -3 for the loan"},
                 record=record)  # fmt: skip

    assert len(found) == 1
