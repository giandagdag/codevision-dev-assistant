"""Fix G42 step 2 (E1, E3, E5, E7, T12): one of the 6 requests from the first message to a tested
program, with the real flow functions, the real sandbox and a scripted AI behind the real client."""

import json

import pytest
import requests

from agents import da_build_loop
from agents import da_build_runner as runner
from agents import da_scorecard_build as builds
from agents.da_scorecard_build import run_build_try
from agents.da_scorecard_checks import checks_for
from agents.da_scorecard_person import RunStopped
from agents.da_scorecard_set import load_set
from agents.da_scorecard_space import in_space
from agents.da_scorecard_try import make_space, starter_rulebook
from agents.da_tester_review import REVIEW_MARKER
from db_table_functions.db_tbl_da_rulebook import save_new_version
from pydantic_classes.da_build_models import LayerBResult
from tests.da_scorecard_ai import ScriptedBuilder
from tests.da_scorecard_programs import wrong
from tests.test_da_g42_checks import BUILT, SECRET_WORDS, _texts
from tests.test_da_g45_information import outside
from tests.test_da_llm_client_onprem import onprem_settings, reply_with

REQUESTS = load_set().requests
pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def run(make_settings, monkeypatch, tmp_path):
    """run(number, ai) -> the result of one build."""
    settings = onprem_settings(make_settings)
    space = make_space(tmp_path / "own", tmp_path / "scorecard", lambda: None)

    def go(number, ai, **kwargs):
        monkeypatch.setattr(requests, "post", ai)
        with in_space(space):
            rulebook = starter_rulebook(settings.db_path)
            return run_build_try(space, settings, rulebook, REQUESTS[number - 1], **kwargs)

    yield go
    assert not runner.anything_going()  # the slot is always given back


def _last_failure(ai) -> str:
    """What the build loop told the AI about its last try, for the message of a failing test."""
    heading = "## Why the last round failed"
    told = [prompt.split(heading)[1][:1500] for prompt in ai.prompts if heading in prompt]
    return told[-1] if told else ""


@pytest.mark.parametrize("number", BUILT)
def test_a_good_ai_builds_the_program_and_never_sees_our_checks(run, number, db_path):
    """And T12: no text of our cases is in any prompt of the whole build."""
    before, ai = db_path.read_bytes(), ScriptedBuilder()
    result = run(number, ai)
    assert (result.passed, result.error) == (True, ""), f"{result.reason} {_last_failure(ai)}"
    assert result.ready and not result.false_ready and result.label.startswith("Ready")
    assert len(result.checks) == len(checks_for(number).cases) and result.rounds == 1
    assert result.calls == len(ai.prompts) and result.unusable == 0
    contract = REQUESTS[number - 1].contract
    assert all(line in result.requirement for line in contract)
    assert db_path.read_bytes() == before

    sent = "\n".join(ai.prompts)
    assert checks_for(number).function in sent
    for word in SECRET_WORDS[number]:
        assert word.lower() not in sent.lower(), word
    joined = "\n".join(contract)
    for case in checks_for(number).cases:
        for text in _texts([case.input, case.expected]):
            if len(text.strip()) >= 8 and text not in joined:
                assert text not in sent and json.dumps(text)[1:-1] not in sent, text


@pytest.mark.parametrize("number, times", [(10, 1), (5, 0)])
def test_g45_the_order_about_the_scope_stands_outside_the_block(run, number, times):
    """Request 10 changes one function of an existing program, request 5 makes a new one. The
    headings of the shown functions are inside the block, so the order is given after it."""
    ai = ScriptedBuilder()
    run(number, ai)
    prompt = next(p for p in ai.prompts if "Task: write one file" in p)
    order = (
        '[[INFO ends: current_text]]\n\nChange only the functions listed above under "Functions in '
        'scope". Do not change the other code of this file.\n'
    )
    assert prompt.count(order) == times
    assert "Functions in scope (the only code" not in outside(prompt)
    assert ("Functions in scope (the only code" in prompt) is bool(times)


def test_g42_2_a_program_that_the_tester_calls_ready_but_that_is_wrong(run):
    text = wrong(5, "shows the first dependency only")
    result = run(5, ScriptedBuilder({5: text}))
    assert result.ready and not result.passed and result.false_ready
    assert "1 of our 7 checks failed: A job that waits for two jobs" in result.reason


def test_a_tester_review_that_is_not_usable_is_checked_and_gives_no_red_mark(run):
    """Choice 9 and 11: the build has a program but the Tester said "Unable to assess", not ready.
    The status of the request is the same as for a ready build, so only the label tells it."""

    class NoReview(ScriptedBuilder):
        def _build_reply(self, prompt):
            bad = REVIEW_MARKER in prompt.splitlines()
            return "words" if bad else super()._build_reply(prompt)

    result = run(5, NoReview({5: wrong(5, "shows the first dependency only")}))
    assert result.label == "Unable to assess" and not result.passed
    assert len(result.checks) == len(checks_for(5).cases)
    assert not result.ready and not result.false_ready


def test_a_build_that_ends_not_passing_is_still_checked(run):
    """The label of the build does not decide: our own checks do."""
    result = run(5, ScriptedBuilder(tests_pass=False))
    assert (result.label, result.ready) == ("Not passing", False)
    assert result.passed and result.rounds > 1, result.reason


def test_a_request_that_is_not_agreed_is_not_built(run):
    class Asks(ScriptedBuilder):
        def _reply(self, prompt):
            if prompt.startswith("You are the safety check"):
                return {"verdict": "review", "reason": "scripted"}
            return super()._reply(prompt)

    result = run(5, Asks())
    assert not result.passed and not result.error and result.checks == []
    assert result.reason.startswith("There was nothing to build.") and result.label == ""


def test_a_plan_with_another_file_fails_every_check(run):
    class OtherFile(ScriptedBuilder):
        file = "src/agents/job_reader.py"

    result = run(5, OtherFile())
    assert not result.passed and result.false_ready
    assert "ModuleNotFoundError" in result.checks[0].message


@pytest.mark.parametrize("bad_replies", [2, 4])
def test_a_plan_that_failed_is_tried_once_more(run, bad_replies):
    """One try asks the AI twice, so 2 bad replies are one failed plan and 4 are two."""

    class BadPlans(ScriptedBuilder):
        left = bad_replies

        def _build_reply(self, prompt):
            if "Task: propose an approach" in prompt and self.left:
                self.left -= 1
                return "words"
            return super()._build_reply(prompt)

    result = run(5, BadPlans())
    assert result.passed is (bad_replies == 2) and not result.error
    if not result.passed:
        assert "no usable plan" in result.reason and result.label == ""


def test_the_first_option_of_a_design_choice_is_taken(run):
    class Chooses(ScriptedBuilder):
        def _build_reply(self, prompt):
            if "Task: propose an approach" in prompt:
                choice = {
                    "question": "Where is the text made?", "impact": "One place or two.",
                    "options": ["In one place", "In two places"],
                }  # fmt: skip
                return json.dumps(self.plan() | {"design_choices": [choice]})
            return super()._build_reply(prompt)

    ai = Chooses()
    assert run(5, ai).passed
    settled = next(p for p in ai.prompts if "Task: settle an approach" in p)
    assert "Where is the text made? -> In one place" in settled


def _breaks_at(marker, answer):
    """A builder that gives `answer` (a server reply) to every prompt with this task."""

    class Breaks(ScriptedBuilder):
        def __call__(self, url, json=None, **kwargs):  # noqa: A002
            prompt = json["messages"][-1]["content"]
            return answer if marker in prompt else super().__call__(url, json=json, **kwargs)

    return Breaks()


@pytest.mark.parametrize(
    "marker", ["Task: propose an approach", "Task: write the contract", "Task: write one file"]
)
def test_an_ai_that_cannot_be_reached_is_an_app_error(run, sleeps, marker):
    result = run(5, _breaks_at(marker, reply_with(401, {}, "no")))
    assert result.reason == "App error: The AI could not be reached."
    assert not result.passed and not result.false_ready and result.checks == []


def test_no_usable_function_names_is_unable_to_assess(run):
    class NoNames(ScriptedBuilder):
        def _build_reply(self, prompt):
            bad = "Task: write the contract" in prompt
            return "words" if bad else super()._build_reply(prompt)

    result = run(5, NoNames())
    assert (result.label, result.error, result.checks) == ("Unable to assess", "", [])
    assert result.reason.startswith("There is no program.") and not result.ready


def test_a_safety_net_that_the_ai_cannot_write_is_not_passed(run):
    class NoNet(ScriptedBuilder):
        def _build_reply(self, prompt):
            bad = "Task: write the safety net" in prompt
            return "words" if bad else super()._build_reply(prompt)

    result = run(10, NoNet())
    assert (result.reason, result.error) == ("The AI gave no usable safety net.", "")


def test_a_safety_net_without_an_answer_of_the_ai_is_an_app_error(run, sleeps):
    result = run(10, _breaks_at("Task: write the safety net", reply_with(401, {}, "no")))
    assert result.error == "The safety net could not be made: the AI or the sandbox failed."


def test_an_answer_that_is_cut_off_is_not_an_app_error(run):
    class Cut(ScriptedBuilder):
        def __call__(self, url, json=None, **kwargs):  # noqa: A002
            prompt = json["messages"][-1]["content"]
            if "Task: write one file" in prompt:
                return self.answer("def list_jobs(", "length")
            return super().__call__(url, json=json, **kwargs)

    result = run(5, Cut())
    assert result.error == "" and result.reason.startswith("The build did not end.")
    assert result.cut >= 1


@pytest.mark.parametrize("place", ["agents.da_build_loop", "agents.da_scorecard_checks"])
def test_a_sandbox_that_does_not_start_is_an_app_error_without_a_red_mark(run, monkeypatch, place):
    refused = LayerBResult(ran=False, error="The sandbox could not start: no room")
    monkeypatch.setattr(f"{place}.run_tests", lambda *_a, **_k: refused)
    result = run(5, ScriptedBuilder())
    assert "The sandbox could not start: no room" in result.error
    assert not result.passed and not result.false_ready


def test_an_error_of_the_app_in_the_build_is_an_app_error(run, monkeypatch):
    def broken(*_args, **_kwargs):
        raise KeyError("a secret detail")

    monkeypatch.setattr(da_build_loop.agent, "write_contract", broken)
    result = run(5, ScriptedBuilder())
    assert result.error == "An unexpected error stopped the build (KeyError)."


@pytest.mark.parametrize("marker", ["Task: propose an approach", "Task: write the tests"])
def test_stop_ends_the_build_before_the_next_ai_task(run, marker):
    ai = ScriptedBuilder()

    def stop():
        return any(marker in prompt for prompt in ai.prompts)

    with pytest.raises(RunStopped):
        run(5, ai, stop=stop)
    assert not any("Task: write one file" in prompt for prompt in ai.prompts)


# --- waiting for a slot (E7) ---


@pytest.fixture
def full(monkeypatch):
    """Every slot is taken until the test sets `free`."""

    class Slots:
        free = False
        take = staticmethod(runner.take_scorecard_slot)

    monkeypatch.setattr(
        builds, "take_scorecard_slot", lambda limit: Slots.free and Slots.take(limit)
    )
    return Slots


def test_a_long_wait_gives_signs_of_life_and_is_not_in_the_minutes(run, full):
    now, seen = [0.0], []

    def sleep(seconds):
        now[0] += 60
        full.free = now[0] >= 45 * 60  # longer than the 30 minutes after which a lock is dead

    result = run(5, ScriptedBuilder(), waiting=seen.append, clock=lambda: now[0], sleep=sleep)
    assert result.passed and result.seconds == 0
    assert seen == [True] * 45 + [False]


def test_stop_while_it_waits(run, full):
    asleep = []
    with pytest.raises(RunStopped):
        run(5, ScriptedBuilder(), stop=lambda: bool(asleep), sleep=asleep.append)
    assert len(asleep) == 1


def test_the_limit_is_the_one_of_the_live_rulebook(run, monkeypatch, db_path, seed_rulebook):
    policy = seed_rulebook.policy.model_copy(update={"build_max_parallel": 3})
    live = seed_rulebook.model_copy(update={"policy": policy})
    save_new_version(db_path, live, 1, "admin-0001", "Three builds at once")
    limits = []
    real = runner.take_scorecard_slot
    monkeypatch.setattr(
        builds, "take_scorecard_slot", lambda limit: limits.append(limit) or real(limit)
    )
    assert run(10, ScriptedBuilder()).passed
    assert limits == [3, 3]  # the safety net of the bug fix, and the build
