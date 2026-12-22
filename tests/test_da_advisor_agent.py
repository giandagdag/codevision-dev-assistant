"""Fix G10 step 5: the advisor AI call (A3)."""

import json

from agents import da_advisor_agent as agent
from agents.da_advisor_checks import HowMatch, how_matches
from agents.da_llm_client import LLMClientError, LLMReply
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord


class Scripted:
    model = "fake"

    def __init__(self, text=None, error=None):
        self.text, self.error, self.prompts = text, error, []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        return LLMReply(text=self.text, provider="fake", model=self.model)


def _record() -> RequestRecord:
    criterion = AcceptanceCriterion(
        id="AC-2", kind="success", given="A report exists", when="The tool runs",
        then="It writes the report as markdown",
    )  # fmt: skip
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, output_consumer="program",
        acceptance_criteria=[criterion],
    )  # fmt: skip


def _item(n=1, **values) -> dict:
    base = {"about": "AC-2", "asked": "markdown", "suggest": "JSON", "why": "w",
            "trade_off": "t", "rule": "ADV-1"}  # fmt: skip
    return base | {"asked": f"x{n}"} | values


def test_prompt_holds_request_rules_libraries_and_no_senior(seed_rulebook):
    record = _record()

    prompt = agent.build_prompt(record, seed_rulebook, how_matches(record))

    assert prompt.startswith(agent.MARKER)
    assert "{{" not in prompt
    assert "It writes the report as markdown" in prompt
    assert "- markdown (format) in AC-2" in prompt
    assert "program" in prompt
    assert "ADV-1" in prompt
    assert "any installed package or the standard library" in prompt  # G13 K2
    for capability in seed_rulebook.policy.capabilities:
        assert capability.named_senior not in prompt


def test_a_marker_typed_in_the_request_stays_text(seed_rulebook):
    record = _record().model_copy(update={"title": "{{libraries}} please"})

    prompt = agent.build_prompt(record, seed_rulebook, [])

    assert "{{libraries}} please" in prompt


def test_reads_advice_and_cuts_fields_and_count(seed_rulebook):
    items = [_item(n, why="w" * 500, trade_off="t" * 500, suggest="s" * 90) for n in range(4)]
    client = Scripted(json.dumps({"advice": items}))

    matches = [HowMatch("markdown", "format", "AC-2")]

    result = agent.run_advisor(None, _record(), seed_rulebook, matches, client)

    assert result.ran
    assert len(result.advice) == 2
    first = result.advice[0]
    assert (len(first.why), len(first.trade_off), len(first.suggest)) == (200, 200, 40)
    assert first.consumer == "program"


def test_a_forgiving_reader_takes_fenced_json(seed_rulebook):
    client = Scripted("Here you go:\n```json\n" + json.dumps({"advice": [_item()]}) + "\n```")

    result = agent.run_advisor(None, _record(), seed_rulebook, [], client)

    assert result.ran and len(result.advice) == 1


def test_empty_advice_is_a_pass_but_failure_is_not(seed_rulebook):
    passed = agent.run_advisor(None, _record(), seed_rulebook, [], Scripted('{"advice": []}'))
    failed = agent.run_advisor(
        None, _record(), seed_rulebook, [], Scripted(error=LLMClientError("down"))
    )
    unreadable = agent.run_advisor(None, _record(), seed_rulebook, [], Scripted("no json here"))

    assert passed.ran and passed.advice == []
    assert not failed.ran and not unreadable.ran


def test_items_without_about_asked_or_suggest_are_ignored(seed_rulebook):
    client = Scripted(json.dumps({"advice": [_item(about=""), _item(suggest=""), _item()]}))

    result = agent.run_advisor(None, _record(), seed_rulebook, [], client)

    assert len(result.advice) == 1


def test_unreadable_reply_goes_only_to_the_rejected_log(seed_rulebook, monkeypatch):
    logged = []
    monkeypatch.setattr(agent, "write_rejected_reply", lambda *a, **k: logged.append(k["step"]))

    agent.run_advisor(None, _record(), seed_rulebook, [], Scripted('{"other": 1}'))

    assert logged == ["advisor"]


def test_the_fake_script_gives_empty_advice(seed_rulebook, make_settings):
    result = agent.run_advisor(make_settings(), _record(), seed_rulebook, [])

    assert result.ran and result.advice == []
