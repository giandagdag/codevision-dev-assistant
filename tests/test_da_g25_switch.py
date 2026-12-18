"""Fix G25 A2: Switch works on a decision (DD-n), also when the plain swap finds nothing (G25-2)."""

import json
from datetime import UTC, datetime

from agents.da_advice_reword import new_wording
from agents.da_llm_client import LLMReply
from agents.da_understand_rules import with_wording
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import Decision, RequestRecord
from pydantic_classes.da_rule_conflict_models import RuleConflict


class NoWordingClient:
    """The fake script: a readable reply with an empty wording."""

    def complete(self, prompt, system=None):
        return LLMReply(text=json.dumps({"wording": ""}), provider="fake", model="fake")


def _record(choice: str) -> RequestRecord:
    decision = Decision(question="Limit?", choice=choice, decided_at=datetime.now(UTC))
    return RequestRecord(request_id="CVDA-2026-0025", rulebook_version=1, decisions=[decision])


ITEM = AdviceItem(about="DD-1", asked="hardcoded limit", suggest="configurable limit", rule="none")


def test_g25_2_a_decision_that_does_not_hold_the_asked_phrase_still_switches(make_settings):
    record = _record("Use a fixed 10 MB limit")

    wording = new_wording(make_settings(), record, ITEM, NoWordingClient())

    assert wording.startswith("configurable limit")
    assert "10 MB" in wording  # the detail is kept
    new, _ = with_wording(record, RuleConflict("DD-1", "", "", wording))  # what both paths do next
    assert new.decisions[0].choice == wording


def test_a_decision_that_holds_the_phrase_is_swapped_in_place(make_settings):
    wording = new_wording(make_settings(), _record("A hardcoded limit"), ITEM, NoWordingClient())

    assert wording == "A configurable limit"
