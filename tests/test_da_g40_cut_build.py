"""Fix G40 Part D: a cut-off reply in Build, review, Enhance and Refine (T13, T14, G40-6).

The cut code replies here are complete and valid Python on purpose: only the mark says "cut".
"""

from dataclasses import replace

import pytest

from agents import da_build_agent as agent
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents import da_enhance_agent as enhance_agent
from agents import da_enhance_flow as enhance_flow
from agents import da_refine_agent as refine
from agents import da_refine_bug as bug
from agents import da_refine_describe as describe
from agents import da_refine_explain as explain
from agents import da_refine_lanes as lanes
from agents import da_safety_net_flow as net_flow
from agents import da_tester_flow as tflow
from agents.da_code_judge import JUDGE_MARKER
from agents.da_code_tests import CODE_TESTS_MARKER
from agents.da_cut_reply import CUT_NOTE
from agents.da_tester_review import REVIEW_MARKER
from db_table_functions.db_tbl_da_build import BuildError
from db_table_functions.db_tbl_da_refine import RefineError
from pydantic_classes.da_build_models import LABEL_UNABLE, LABEL_WITH_WARNINGS
from tests.da_build_play import (
    RecordingFactory,
    build_state,
    chat,
    event_types,
    ready_with_workspace,
    request_status,
    rounds_of,
    run_row,
)
from tests.da_refine_play import rev, written_request
from tests.test_da_enhance_understand import fresh  # noqa: F401 (a fixture)
from tests.test_da_safety_net_flow import Runner, at_s_writing, nets_of, state_of
from tests.test_da_tester_review import make_input

pytestmark = pytest.mark.usefixtures("published_rulebook")

BUILD_TEXT = (
    "The AI's answer was cut off at its length limit, twice. "
    "Raise DA_ONPREM_MAX_TOKENS_BUILD, or plan smaller files."
)
OTHER_TEXT = (
    "The AI's answer was cut off at its length limit, twice. Raise DA_ONPREM_MAX_TOKENS."
)


class Cutter:
    """Marks the next replies to the prompts with one marker as cut. JSON is really halved, code
    stays whole. Every other call is answered as always."""

    def __init__(self, monkeypatch):
        self.marker, self.left, self.prompts = "", 0, []
        original = agent.ScriptedBuildClient.complete

        def complete(client, prompt, system=None):
            reply = original(client, prompt, system)
            if self.marker not in prompt.splitlines():
                return reply
            self.prompts.append(prompt)
            if not self.left:
                return reply
            self.left -= 1
            is_json = reply.text.startswith("{")
            text = reply.text[: len(reply.text) // 2] if is_json else reply.text
            return replace(reply, text=text, cut=True)

        monkeypatch.setattr(agent.ScriptedBuildClient, "complete", complete)

    def cut(self, marker, times):
        self.marker, self.left, self.prompts = marker, times, []


@pytest.fixture
def cutter(monkeypatch):
    return Cutter(monkeypatch)


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _build(settings):
    request_id = ready_with_workspace(settings)[0]
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    return request_id, loop.run_build(settings, request_id, RecordingFactory())


# --- Build (T14) ---


@pytest.mark.parametrize(
    ("marker", "rounds_before"),
    [
        (agent.CONTRACT_MARKER, 0),
        (agent.TESTS_MARKER, 0),
        (agent.CODE_MARKER, 0),
        (CODE_TESTS_MARKER, 1),  # asked in round 2, after the first round's tests failed
        (REVIEW_MARKER, 2),
    ],
)
def test_t14_cut_twice_pauses_uses_no_round_and_resume_works(
    settings, cutter, marker, rounds_before
):
    cutter.cut(marker, 2)

    request_id, outcome = _build(settings)

    assert outcome == "interrupted" and len(cutter.prompts) == 2
    assert cutter.prompts[1] == cutter.prompts[0] + CUT_NOTE
    state = build_state(settings, request_id)
    assert state.step == "b_interrupted" and BUILD_TEXT in state.message
    assert BUILD_TEXT in chat(settings, request_id, "assistant")[-1]
    assert request_status(settings, request_id) in ("BUILDING", "TESTER_REVIEW")
    assert len(rounds_of(settings, request_id)) == rounds_before  # nothing cut became a round

    flow.try_again(settings, request_id, flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id, RecordingFactory()) == "done"

    run = run_row(settings, request_id)  # the same end as a build without a cut reply
    assert (run.rounds_used, run.label) == (3, LABEL_WITH_WARNINGS)


def test_t13_a_cut_code_reply_is_asked_again_and_the_whole_one_is_used(settings, cutter):
    cutter.cut(agent.CODE_MARKER, 1)

    request_id, outcome = _build(settings)

    assert outcome == "done" and len(cutter.prompts) == 4 + 1  # the four of a normal build
    assert run_row(settings, request_id).rounds_used == 3


def test_a_verdict_on_failing_code_tests_that_is_cut_twice_pauses(settings, cutter, monkeypatch):
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"code_test_wrong"}))
    cutter.cut(JUDGE_MARKER, 2)

    request_id, outcome = _build(settings)

    assert outcome == "interrupted" and len(cutter.prompts) == 2
    assert BUILD_TEXT in build_state(settings, request_id).message


# --- the Tester review ---


@pytest.mark.parametrize(("attempts", "calls"), [(1, 2), (2, 2), (5, 2)])
def test_a_cut_review_is_never_more_than_two_calls(cutter, seed_rulebook, attempts, calls):
    from agents.da_tester_review_agent import review_code

    data = make_input(seed_rulebook)
    data = replace(
        data, policy=data.policy.model_copy(update={"tester_max_attempts": attempts})
    )
    cutter.cut(REVIEW_MARKER, 9)

    outcome = review_code(agent.ScriptedBuildClient("tester"), data, "CVDA-2026-0001")

    assert outcome.kind == "cut" and outcome.message == BUILD_TEXT
    assert len(cutter.prompts) == calls == outcome.attempts


def test_a_rerun_of_the_review_that_is_cut_twice_changes_nothing(settings, cutter, monkeypatch):
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"review_unusable"}))
    request_id, _ = _build(settings)
    assert tflow.get_tester_view(settings, request_id).label == LABEL_UNABLE
    before = flow.get_revision(settings, request_id)
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"review_empty"}))
    cutter.cut(REVIEW_MARKER, 2)

    with pytest.raises(BuildError) as error:
        tflow.rerun_review(settings, request_id, before)

    assert BUILD_TEXT in str(error.value) and "Nothing was changed" in str(error.value)
    assert flow.get_revision(settings, request_id) == before
    assert "tester_review_rerun" not in event_types(settings, request_id)


# --- Enhance ---


def test_a_cut_today_draft_leaves_the_box_empty_as_for_an_unusable_one(
    settings, cutter, fresh  # noqa: F811
):
    cutter.cut(enhance_agent.TODAY_MARKER, 2)

    view = enhance_flow.start_understand(settings, fresh.request_id, fresh.revision)

    assert len(cutter.prompts) == 2
    assert "write it yourself" in view.messages[-1].text


@pytest.mark.parametrize("marker", [enhance_agent.NET_MARKER, enhance_agent.FIX_MARKER])
def test_a_cut_safety_net_says_why_and_try_again_works(settings, cutter, tmp_path, marker):
    request_id = at_s_writing(settings)
    cutter.cut(marker, 2)

    view = net_flow.run_safety_net(
        settings, request_id, state_of(settings, request_id).revision, Runner(tmp_path)
    )

    assert view.step == "s_unable" and nets_of(settings, request_id) == []
    assert len(cutter.prompts) == 2
    assert OTHER_TEXT in chat(settings, request_id, "assistant")[-1]
    again = net_flow.run_safety_net(settings, request_id, view.revision, Runner(tmp_path))
    assert again.step == "s_review"


def test_a_correction_of_the_net_that_is_cut_says_why_and_costs_nothing(
    settings, cutter, tmp_path
):
    request_id = at_s_writing(settings)
    revision = state_of(settings, request_id).revision
    net_flow.run_safety_net(settings, request_id, revision, Runner(tmp_path))
    before = state_of(settings, request_id)
    cutter.cut(enhance_agent.CORRECT_MARKER, 2)

    with pytest.raises(net_flow.EnhanceError) as error:
        net_flow.correct_safety_net(
            settings, request_id, "Check the date too.", before.revision, Runner(tmp_path)
        )

    assert OTHER_TEXT in str(error.value)
    assert state_of(settings, request_id) == before


# --- Refine ---


def _suggest(settings, request_id, text):
    return lanes.suggest(settings, request_id, text, rev(settings, request_id))


def test_a_cut_lane_reply_gives_no_suggestion(settings, cutter):
    request_id, _ = written_request(settings)
    cutter.cut(refine.LANE_MARKER, 2)

    state = _suggest(settings, request_id, "The upload is wrong")

    assert state.lane_unusable and len(cutter.prompts) == 2
    assert chat(settings, request_id, "assistant")[-1] == lanes.NO_SUGGESTION_LINE


def test_cut_plain_texts_are_not_shown(settings, cutter):
    """The explanation and the draft are plain words: only the mark can tell that they were cut."""
    request_id, _ = written_request(settings)
    _suggest(settings, request_id, "The upload is wrong")
    said = chat(settings, request_id, "assistant")
    cutter.cut(refine.EXPLAIN_MARKER, 2)
    with pytest.raises(RefineError, match="Nothing was changed"):
        explain.explain_simply(settings, request_id, rev(settings, request_id))
    assert len(cutter.prompts) == 2 and chat(settings, request_id, "assistant") == said

    lanes.choose_lane(settings, request_id, "bug", rev(settings, request_id))
    cutter.cut(refine.DESCRIBE_MARKER, 2)
    with pytest.raises(RefineError, match="not changed"):
        describe.describe_for_box(settings, request_id, rev(settings, request_id))
    assert len(cutter.prompts) == 2


def test_a_cut_repro_test_is_not_used_and_the_chat_says_why(settings, cutter):
    request_id, _ = written_request(settings)
    _suggest(settings, request_id, "The upload is wrong")
    lanes.choose_lane(settings, request_id, "bug", rev(settings, request_id))
    cutter.cut(refine.REPRO_MARKER, 2)

    state = bug.start_repro(settings, request_id, rev(settings, request_id))

    assert state.step == "bug_start" and state.repro is None and len(cutter.prompts) == 2
    assert OTHER_TEXT in chat(settings, request_id, "assistant")[-1]


def test_a_cut_revision_proposes_nothing(settings, cutter):
    request_id, _ = written_request(settings)
    _suggest(settings, request_id, "Reject files over 5 MB")
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    cutter.cut(refine.REVISION_MARKER, 2)

    state = lanes.revise(settings, request_id, rev(settings, request_id))

    assert state.pending_record is None and len(cutter.prompts) == 2
    assert OTHER_TEXT in chat(settings, request_id, "assistant")[-1]
