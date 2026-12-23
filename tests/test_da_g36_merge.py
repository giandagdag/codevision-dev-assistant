"""Fix G36 C3, the merge call: what the AI may propose, and what happens when it cannot (T3a)."""

import json

import pytest

from agents import da_rejected_reply_log
from agents.da_llm_client import LLMClientError, LLMReply
from agents.da_merge_criteria import (
    FAILED_MESSAGE,
    MARKER,
    NO_MATCH_MESSAGE,
    PROMPT_FILE,
    MergeProposal,
    criterion_text,
    propose_merge,
)
from agents.da_rule_conflicts import values_in
from agents.da_understand_agent import FAKE_SCRIPT_FILE
from pydantic_classes.da_request_record_models import AcceptanceCriterion
from pydantic_classes.da_rule_conflict_models import Gap
from tests.da_full_list import make_criteria
from web.da_fake_onprem_server import reply_text

REQUEST = "CVDA-2026-0001"
CRITERIA = [
    *make_criteria(2),
    AcceptanceCriterion(
        id="AC-3", kind="failure", given="a weight above 30 kg", when="the label is printed",
        then="the label shows 'TOO HEAVY'",
    ),
]  # fmt: skip
GAP = Gap(
    "parcel longer than 120 cm",
    "What then?",
    "Given a parcel longer than 120 cm, when the label is printed, then the label shows 'REFUSED'",
)
GOOD = (
    "Given a weight above 30 kg or a parcel longer than 120 cm ('REFUSED' today), "
    "when the label is printed, then the label shows 'TOO HEAVY'"
)


class Replies:
    """A made-up AI that gives these replies in order and keeps the prompts it got."""

    model = "fake"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMReply(text=text, provider="fake", model="fake")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _good(text=GOOD, criterion="AC-3"):
    return {"criterion": criterion, "text": text}


def _ask(settings, client, pick="", gap=GAP):
    return propose_merge(settings, REQUEST, gap, CRITERIA, pick, client)


def test_t3a_a_good_answer_names_the_criterion_and_the_joined_text(settings):
    client = Replies(_good())

    assert _ask(settings, client) == MergeProposal("AC-3", GOOD)

    (prompt,) = client.prompts
    assert prompt.startswith(MARKER) and "{{" not in prompt
    assert GAP.suggested_criterion in prompt
    assert all(f"{c.id}: {criterion_text(c)}" in prompt for c in CRITERIA)


@pytest.mark.parametrize(
    "bad, reason",
    [
        (_good(GOOD.replace("30 kg", "a limit")), "lost these values: 30"),
        (_good(GOOD.replace("120", "12")), "lost these values: 120"),
        (_good(GOOD.replace("('REFUSED' today)", "")), "lost these values: REFUSED"),
        (_good(criterion="AC-9"), "Use one of these: AC-1, AC-2, AC-3."),
        (_good(GOOD.replace("'TOO HEAVY'", "'TOO HEAVY' or 'REFUSED'")), "two possible results"),
        (_good("Weights above 30 kg and 120 cm"), "Given ..., when ..., then ..."),
        (_good(criterion_text(CRITERIA[2])), "AC-3 already says this"),
        ({"criterion": 3, "text": None}, "Reply with one JSON object"),
        ("I would join these two.", "Reply with one JSON object"),
    ],
)
def test_t3a_a_bad_answer_is_refused_and_asked_once_more_with_the_reason(settings, bad, reason):
    client = Replies(bad, _good())

    assert _ask(settings, client) == MergeProposal("AC-3", GOOD)
    assert reason in client.prompts[1] and reason not in client.prompts[0].split("## Rules")[0]
    assert "step merge_criteria" in da_rejected_reply_log.LOG_FILE.read_text(encoding="utf-8")


@pytest.mark.parametrize("pick, criterion", [("", "AC-1"), ("AC-3", "AC-3")])
@pytest.mark.parametrize(
    "replies", [["no", "no"], [LLMClientError("no answer")], ["no", LLMClientError("no answer")]]
)
def test_t3a_two_refusals_or_a_failed_call_leave_the_old_text_to_edit(
    settings, replies, pick, criterion
):
    client = Replies(*replies)

    found = _ask(settings, client, pick)

    old = next(c for c in CRITERIA if c.id == criterion)
    assert found == MergeProposal(criterion, criterion_text(old), FAILED_MESSAGE)
    assert client.replies == []


def test_t3a_no_good_match_is_an_answer_not_a_refusal(settings):
    client = Replies({"no_match": True})

    assert _ask(settings, client) == MergeProposal("", "", NO_MATCH_MESSAGE)
    assert len(client.prompts) == 1


def test_t3b_a_picked_criterion_is_the_only_one_offered(settings):
    client = Replies(_good(), _good())  # the AI answers AC-3, he picked AC-2

    found = _ask(settings, client, "AC-2")

    assert "AC-2: " in client.prompts[0] and "AC-3: " not in client.prompts[0]
    assert found.criterion == "AC-2" and found.message == FAILED_MESSAGE


def test_a_think_block_and_a_code_fence_around_the_answer_are_read(settings):
    text = f"<think>AC-1 {{no}}</think>Here it is:\n```json\n{json.dumps(_good())}\n```"

    assert _ask(settings, Replies(text)) == MergeProposal("AC-3", GOOD)


def test_a_gap_without_a_suggestion_sends_its_case_and_question(settings):
    client = Replies(_good())

    found = _ask(settings, client, gap=Gap("parcel longer than 120 cm", "Is it refused?", ""))

    assert "parcel longer than 120 cm: Is it refused?" in client.prompts[0]
    assert found.message == ""


def test_text_that_looks_like_a_marker_is_not_filled_in(settings):
    client = Replies({"no_match": True})

    _ask(settings, client, gap=Gap("x", "y", "Given {{limit}}, when it is sent, then it stops now"))

    assert "Given {{limit}}, when it is sent" in client.prompts[0]


@pytest.mark.parametrize(
    "text, values",
    [
        ("from 5-10 kg at 1,000.50 or -3", {"5", "10", "1000.5", "-3"}),
        ("the applicant's age 18.0 gives 'A B' and \"c\"", {"18", "A B", "c"}),
        ("no values, label L3", set()),
    ],
)
def test_values_in_reads_numbers_as_numbers_and_quotes_as_written(text, values):
    assert values_in(text) == values


def test_the_fake_provider_and_the_pretend_server_give_the_scripted_answer(settings):
    script = json.loads(FAKE_SCRIPT_FILE.read_text(encoding="utf-8"))
    form = script["form"]["acceptance_criteria"]
    criteria = [AcceptanceCriterion(id=f"AC-{n}", **item) for n, item in enumerate(form, 1)]
    gap = Gap(
        "only empty sheets", "What then?",
        "Given a workbook with only empty sheets, when it is uploaded, then it is rejected",
    )  # fmt: skip

    found = propose_merge(settings, REQUEST, gap, criteria)

    wanted = script["merge_criteria"]
    assert found == MergeProposal(wanted["criterion"], wanted["text"])
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    assert json.loads(reply_text(prompt, "normal")) == wanted
