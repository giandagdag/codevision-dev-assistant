"""G13 step 7: a pure-wording fix is applied without a question; Undo makes it a question (L7)."""

import json

import pytest

from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_rule_conflicts import is_pure_reword
from agents.da_understand_rules import UNDO_REWORD_PREFIX, apply_rewords
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_understand import get_session
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")

REWORD = "It prints one short sentence that tells the developer what to give"


def _record(then="It prints NO INPUT PROVIDED") -> RequestRecord:
    item = AcceptanceCriterion(
        id="AC-5", kind="failure", given="No input is given", when="The tool runs", then=then
    )
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, acceptance_criteria=[item]
    )


def test_wording_only_changes_are_pure_and_changed_facts_are_not():  # G13-8
    old = "It raises ValueError with 'Name is required' for 10 rows"
    assert is_pure_reword(old, "A ValueError is raised, saying 'Name is required', for 10 rows")
    assert not is_pure_reword(old, "It raises ValueError with 'Name is required' for -3 rows")
    assert not is_pure_reword(old, "It raises KeyError with 'Name is required' for 10 rows")
    assert not is_pure_reword(old, "It raises ValueError with 'Name needed' for 10 rows")
    assert not is_pure_reword("It writes the report", "It writes the report to out.csv")
    assert not is_pure_reword("It saves the file", "It saves the file as json")
    assert not is_pure_reword("It prints NO INPUT PROVIDED", "It prints no input provided")  # same


def test_apply_rewords_applies_only_blocking_rule_id_conflicts_with_kept_facts():
    pure = RuleConflict("AC-5", "CV-PY-003", "why", REWORD)
    changes_number = RuleConflict("AC-5", "CV-PY-003", "why", "It prints 7 lines")
    other_kind = RuleConflict("AC-5", "LIB:requests", "why", REWORD)
    note_only = RuleConflict("AC-5", "CV-PY-001", "why", REWORD, severity="fyi")

    record, asked, applied = apply_rewords(_record(), [pure])
    assert record.acceptance_criteria[0].then == REWORD and asked == []
    assert applied[0].old_then == "It prints NO INPUT PROVIDED"

    for stays in (changes_number, other_kind, note_only):
        record, asked, applied = apply_rewords(_record(), [stays])
        assert asked == [stays] and applied == []
        assert record.acceptance_criteria[0].then == "It prints NO INPUT PROVIDED"


class RuleClient:
    model = "fake"

    def __init__(self, criterion):
        self.criterion = criterion

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            return LLMReply(text='{"advice": []}', provider="fake", model="fake")
        found = [] if REWORD in prompt else [
            {"criterion": self.criterion, "rule": "CV-PY-003", "why": "Not plain", "fix": REWORD}
        ]  # fmt: skip
        return LLMReply(text=json.dumps({"conflicts": found}), provider="fake", model="fake")


def test_the_flow_rewords_says_so_and_undo_brings_the_old_text_back_as_a_question(make_settings):
    settings = make_settings()
    view = da_play.to_checkpoint(settings)
    criterion = view.record.acceptance_criteria[1].id
    old = view.record.acceptance_criteria[1].then

    after = flow.choose_option(
        settings, view.request.request_id, flow.PROCEED_OPTION, view.revision,
        client=RuleClient(criterion),
    )  # fmt: skip

    assert after.request.status != "CONFIRMED_FOR_DISCOVERY"  # he sees the new wording first
    assert after.record.acceptance_criteria[1].then == REWORD != old
    assert any(f"I reworded {criterion}" in m.text for m in after.messages)
    assert f"{UNDO_REWORD_PREFIX}{criterion}" in after.choices
    events = [e.event_type for e in list_audit_events(settings.db_path, after.request.request_id)]
    assert "auto_reword" in events


def test_undo_restores_the_old_text_and_the_conflict_is_open_again(make_settings):
    settings = make_settings()
    view = da_play.to_checkpoint(settings)
    request_id, criterion = view.request.request_id, view.record.acceptance_criteria[1].id
    old = view.record.acceptance_criteria[1].then
    client = RuleClient(criterion)
    after = flow.choose_option(
        settings, request_id, flow.PROCEED_OPTION, view.revision, client=client
    )
    option = f"{UNDO_REWORD_PREFIX}{criterion}"
    undone = flow.choose_option(settings, request_id, option, after.revision, client=client)

    assert undone.record.acceptance_criteria[1].then == old
    session = get_session(settings.db_path, request_id)
    assert [c.criterion for c in session.rule_conflicts] == [criterion]
    assert session.auto_rewords == []
    assert undone.open_questions == 1
