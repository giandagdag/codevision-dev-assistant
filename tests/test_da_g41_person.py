"""Fix G41 step 3 (A2, A3, T3): the pretend developer, in the real conversation."""

import pytest
import requests

from agents.da_llm_client import LLMClientError
from agents.da_question_popup import (
    ADVICE,
    ASK_SENIOR,
    CONFLICT,
    DECISION,
    GAP,
    MERGE_CRITERION,
    NEED_HELP,
    NOT_NEEDED,
    OWN_ANSWER,
    USE_WORDING,
    Option,
    Question,
)
from agents.da_rule_check_agent import MARKER as RULE_CHECK_MARKER
from agents.da_scorecard_person import MAX_ANSWERS, SIMPLEST, _possible_answers
from agents.da_scorecard_set import load_set
from tests.da_scorecard_ai import ScriptedAI
from tests.test_da_g41_try import run  # noqa: F401  (a fixture)
from tests.test_da_llm_client_onprem import reply_with

REQUESTS = load_set().requests
pytestmark = pytest.mark.usefixtures("published_rulebook")


class Asks(ScriptedAI):
    """The good AI, which also asks these questions after the form."""

    def __init__(self, *questions):
        super().__init__("good")
        self.questions = questions

    def _reply(self, prompt):
        reply = super()._reply(prompt)
        if reply.get("updates"):
            reply["ambiguities"] = [
                {"text": text, "material": True, "options": options}
                for text, options in self.questions
            ]
        return reply


def _by_question(result):
    return {asked.question: (asked.answer, asked.how) for asked in result.asked}


def test_t3_prepared_recommended_and_nothing_to_choose(run):  # noqa: F811
    result = run(2, Asks(
        ("Must it read fixed format or free format?", ["Fixed format only", "Free format only"]),
        ("How should the names be sorted?", ["By name", "As they appear"]),
    ))  # fmt: skip
    given = _by_question(result)
    own = f"{OWN_ANSWER}: Both fixed format and free format."
    assert given["Must it read fixed format or free format?"] == (own, "prepared")
    assert given["How should the names be sorted?"] == ("By name", "recommended")
    assert result.passed and "Both fixed format and free format." in result.requirement


class NewConflictEachTime(ScriptedAI):
    """The rule check wants another result at every look. Conflicts have no limit (Fix G49 A3)."""

    looks = 0

    def _reply(self, prompt):
        if not prompt.startswith(RULE_CHECK_MARKER):
            return super()._reply(prompt)
        self.looks += 1
        word = "abcdefghijklmnopqrstuvwxyz"[self.looks] * 5
        conflict = {"criterion": "AC-1", "rule": "LOGIC", "why": "It does not follow.",
                    "fix": f"the result shows {word}"}  # fmt: skip
        return {"conflicts": [conflict], "uncovered": []}


def test_t3_the_limit_of_twelve_answers(run):  # noqa: F811
    result = run(1, NewConflictEachTime("good"))
    conflicts = [asked for asked in result.asked if "the wrong result" in asked.question]
    assert len(result.asked) == MAX_ANSWERS == 12 and len(conflicts) >= 10
    assert {asked.how for asked in conflicts} == {"recommended"}
    assert not result.passed and result.reason == "Too many questions."


def test_the_same_question_again_is_counted(run):  # noqa: F811
    class SaysAgain(ScriptedAI):
        """Never writes a title, so the app asks the same thing in the text box each time."""

        def _reply(self, prompt):
            reply = super()._reply(prompt)
            reply.get("updates", {}).pop("title", None)
            return reply

    result = run(1, SaysAgain("good"))
    assert result.reason == "Too many questions."
    typed = [asked for asked in result.asked if "Title is empty." in asked.question]
    assert len(typed) >= 10 and result.asked_twice == len(typed) - 1
    assert {(asked.answer, asked.how) for asked in typed} == {(SIMPLEST, "simplest")}


@pytest.mark.parametrize("number", [12, 13])
def test_the_fixed_lines_of_the_app_are_no_question_of_the_ai(run, number):  # noqa: F811
    """The app ends its list with "What should change?", for any AI."""

    class NoTitleAtFirst(ScriptedAI):
        def _reply(self, prompt):
            reply = super()._reply(prompt)
            if reply.get("updates"):
                reply["updates"].pop("title")
            elif "What should change?" in prompt:
                reply = reply | {"updates": {"title": "As you asked"}}
            return reply

    result = run(number, NoTitleAtFirst("bad"))
    assert [asked.fixed for asked in result.asked] == [True]
    assert not result.passed and result.reason.startswith("It did not ask about it.")


class RuleCheckDown(ScriptedAI):
    """Its first `down` rule checks cannot be used."""

    def __init__(self, down):
        super().__init__("good")
        self.down = down

    def reply(self, prompt):
        if prompt.startswith(RULE_CHECK_MARKER) and self.down:
            self.down -= 1
            return "words, no JSON"
        return super().reply(prompt)


@pytest.mark.parametrize(("down", "passed"), [(1, True), (2, False)])
def test_a_check_that_failed_is_tried_again_once(run, down, passed):  # noqa: F811
    result = run(1, RuleCheckDown(down))
    assert result.passed is passed and result.unusable == down
    if not passed:
        assert result.error == "The rule check could not run."
        assert result.asked  # what was asked before the error is kept


def test_the_ai_goes_away_in_the_middle(run, sleeps):  # noqa: F811
    class Leaves(ScriptedAI):
        def __call__(self, url, **kwargs):
            answer = super().__call__(url, **kwargs)
            if self.calls > 2:
                raise requests.exceptions.ConnectionError
            return answer

    result = run(1, Leaves("good"))
    assert not result.passed and result.error


# --- the order of the answers, without a conversation ---

COMMON = (Option(ASK_SENIOR, needs_reason=True), Option(OWN_ANSWER, own=True))
HELP = Option(NEED_HELP, help=True)


def _first(number, kind, text, *options):
    return list(_possible_answers(REQUESTS[number - 1], Question("k", kind, text, options)))


def test_a_prepared_answer_that_is_a_button_is_pressed():
    options = (Option("An AI search or the knowledge base"), Option("A person reads it"), HELP)
    given = _first(3, DECISION, "Who or what reads the output of this request?", *options)
    assert given[0] == ("A person reads it", "", "prepared")


def test_a_suggested_wording_goes_before_a_prepared_answer():
    """That answer would be pasted over a criterion."""
    text = "AC-2 conflicts with rule CV-PY-001: the program cannot be read"
    options = (Option(USE_WORDING, recommended=True), *COMMON, HELP)
    assert _first(1, CONFLICT, text, *options)[0] == (USE_WORDING, "", "recommended")
    assert _first(1, CONFLICT, text, *COMMON, HELP)[0][2] == "prepared"
    switch = Option("Switch to json", recommended=True)
    assert _first(4, ADVICE, "Pictures as text", switch, HELP)[0][0] == "Switch to json"


def test_never_a_senior_never_help_never_a_pick():
    options = (*COMMON, Option(MERGE_CRITERION), Option(NOT_NEEDED, needs_reason=True), HELP)
    given = _first(1, GAP, "x: What about x?", *options)
    assert given == [(OWN_ANSWER, SIMPLEST, "simplest"), (NOT_NEEDED, SIMPLEST, "simplest")]


def test_a_failed_call_of_the_work_client_is_the_error_the_app_knows(run, sleeps):  # noqa: F811
    result = run(4, lambda *a, **k: reply_with(500, {}, "down"))
    assert LLMClientError.__name__ not in result.error and "HTTP 500" in result.error
