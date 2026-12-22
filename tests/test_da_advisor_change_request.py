"""Fix G10 step 10: a change request runs the advisor on the changed parts only (A9)."""

import json

import pytest

from agents import da_refine_lanes as lanes
from agents.da_advisor_agent import MARKER
from agents.da_llm_client import LLMReply
from agents.da_understand_advice import changed_matches
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord
from tests.da_refine_play import lane_reply, rev, written_request
from tests.da_stub_client import StubClient
from tests.test_da_refine_lanes import CHANGE_AND_ADD

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _record(*thens: str) -> RequestRecord:
    criteria = [
        AcceptanceCriterion(
            id=f"AC-{n}", kind="success", given="A sheet is loaded", when="They press go", then=t
        )
        for n, t in enumerate(thens, 1)
    ]
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, acceptance_criteria=criteria
    )


def test_only_changed_parts_are_looked_at():
    old = _record("Save as json", "Save as csv")
    new = _record("Save as json", "Save as xml")
    assert [(m.word, m.place) for m in changed_matches(old, new)] == [("xml", "AC-2")]


def test_nothing_changed_means_nothing_to_advise_on():
    old = _record("Save as json")
    assert changed_matches(old, old.model_copy()) == []


class _Client:
    """Answers the advisor with one advice item; the rule check finds nothing."""

    model = "fake"

    def __init__(self):
        self.advisor_calls = 0

    def complete(self, prompt, system=None):
        if MARKER not in prompt:
            return LLMReply(text=json.dumps({"conflicts": []}), provider="fake", model="fake")
        self.advisor_calls += 1
        item = {"about": "AC-1", "asked": "xml", "suggest": "json", "why": "Easier to read",
                "trade_off": "Less strict", "rule": "none"}  # fmt: skip
        return LLMReply(text=json.dumps({"advice": [item]}), provider="fake", model="fake")


def test_unchanged_request_text_gets_no_advisor_call(make_settings):
    settings = make_settings()
    request_id, _ = written_request(settings)
    lanes.suggest(
        settings, request_id, "Reject big files", rev(settings, request_id),
        StubClient(lane_reply("requirement")),
    )  # fmt: skip
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient(CHANGE_AND_ADD))
    client = _Client()
    state = lanes.confirm_revision(settings, request_id, rev(settings, request_id), client=client)
    assert client.advisor_calls == 0  # the changed text names no "how"
    assert state.check_advice == []
