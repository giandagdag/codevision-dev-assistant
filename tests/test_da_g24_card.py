"""Fix G24 V6: the conflicts and gaps of a revision are question-card questions (G24-4)."""

import json

import pytest

from agents import da_refine_lanes as lanes
from agents.da_disabled_reasons import REVISION_ANSWER_FIRST
from agents.da_llm_client import LLMReply
from agents.da_question_popup import (
    ADD_CRITERION,
    ASK_SENIOR,
    NEED_HELP,
    NOT_NEEDED,
    OWN_ANSWER,
    REVISION_PREFIX,
    USE_WORDING,
)
from agents.da_refine_actions import get_refine_bar
from agents.da_refine_questions import answer_revision_question, revision_questions
from callbacks.screen_callbacks.da_developer_assistant_page_callbacks import _with_revision_card
from callbacks.screen_callbacks.da_question_popup_callbacks import perform_popup
from db_table_functions.db_tbl_da_refine import RefineError
from layouts.da_question_popup_layout import QUESTION_NEXT_ID
from pydantic_classes.da_models import STATUS_ESCALATION, STATUS_REVISION
from tests.da_build_play import chat
from tests.da_refine_play import rev
from tests.test_da_rule_check_versions import RuleClient, _at_v2_checkpoint

pytestmark = pytest.mark.usefixtures("published_rulebook")

GAP = {
    "case": "empty file uploaded", "question": "What then?",
    "suggested_criterion": "Given an empty file, when it is read, then it is refused",
}  # fmt: skip


class BothClient(RuleClient):
    """One must-fix conflict on AC-2 and one gap that shares words with the changed AC-3."""

    def complete(self, prompt, system=None):
        found = [
            {
                "criterion": "AC-2",
                "rule": "CV-PY-003",
                "why": "Not plain",
                "fix": "Given x, when y, then z",
            }
        ]
        text = json.dumps({"conflicts": found, "uncovered": [GAP]})
        return LLMReply(text=text, provider="fake", model="fake")


class GapOnly(RuleClient):
    def complete(self, prompt, system=None):
        return LLMReply(text=json.dumps({"conflicts": [], "uncovered": [GAP]}),
                        provider="fake", model="fake")  # fmt: skip


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _blocked(settings, client):
    request_id = _at_v2_checkpoint(settings)
    lanes.confirm_revision(settings, request_id, rev(settings, request_id), client=client)
    return request_id


def test_g24_4_conflicts_and_gaps_become_questions_in_order(settings):
    request_id = _blocked(settings, BothClient())

    questions = revision_questions(lanes.get_refine_state(settings, request_id))

    assert [q.kind for q in questions] == ["conflict", "gap"]
    assert all(q.key.startswith(REVISION_PREFIX) for q in questions)
    first = [o.label for o in questions[0].options]
    assert first[0] == USE_WORDING and first[-2:] == [OWN_ANSWER, NEED_HELP]
    assert questions[0].options[0].recommended
    assert [o.label for o in questions[1].options][:2] == [ADD_CRITERION, NOT_NEEDED]


def test_g24_4_confirm_is_greyed_with_the_line_and_no_numbered_buttons(settings):
    request_id = _blocked(settings, BothClient())

    bar = get_refine_bar(settings, request_id)

    assert "confirm_v2" in bar.disabled_keys
    assert REVISION_ANSWER_FIRST in bar.note
    assert not [key for key, _ in bar.buttons if key.startswith("rc:")]
    assert "Change it myself" not in " ".join(label for _, label in bar.buttons) + bar.note


def test_g24_4_confirm_is_on_when_nothing_is_open(settings):
    request_id = _at_v2_checkpoint(settings)

    bar = get_refine_bar(settings, request_id)

    assert "confirm_v2" not in bar.disabled_keys and REVISION_ANSWER_FIRST not in bar.note


def test_g24_9_the_card_is_drawn_from_the_saved_state_so_it_survives_a_reload(settings):
    request_id = _blocked(settings, BothClient())

    page = _with_revision_card([], settings, request_id, STATUS_REVISION)  # a fresh draw, as F5

    text = json.dumps(page[-1].to_plotly_json(), default=str)
    assert "Question 1 of 2" in text
    assert "Change it myself" not in text


def test_a_use_wording_answer_clears_the_conflict(settings):
    request_id = _blocked(settings, BothClient())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key

    answer_revision_question(
        settings, request_id, rev(settings, request_id), key, USE_WORDING, "", RuleClient(False)
    )

    left = revision_questions(lanes.get_refine_state(settings, request_id))
    assert [q.kind for q in left] == []  # the re-check found nothing more


def test_a_gap_not_needed_needs_a_reason_and_goes_to_out_of_scope(settings):
    request_id = _blocked(settings, GapOnly())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key

    with pytest.raises(RefineError):
        answer_revision_question(
            settings, request_id, rev(settings, request_id), key, NOT_NEEDED, "no"
        )
    answer_revision_question(
        settings, request_id, rev(settings, request_id), key, NOT_NEEDED,
        "An empty file is handled by the caller", RuleClient(False),
    )  # fmt: skip

    state = lanes.get_refine_state(settings, request_id)
    assert any("empty file uploaded" in line for line in state.pending_record.out_of_scope)


def test_an_own_answer_for_a_gap_in_given_when_then_adds_a_criterion(settings):
    request_id = _blocked(settings, GapOnly())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key
    mine = "Given a zero-byte file, when it is read, then it is refused with a message"

    answer_revision_question(
        settings, request_id, rev(settings, request_id), key, OWN_ANSWER, mine, RuleClient(False)
    )

    record = lanes.get_refine_state(settings, request_id).pending_record
    assert any("zero-byte" in c.given for c in record.acceptance_criteria)


def test_an_own_answer_cannot_be_empty_and_help_changes_nothing(settings):
    request_id = _blocked(settings, GapOnly())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key

    with pytest.raises(RefineError):
        answer_revision_question(
            settings, request_id, rev(settings, request_id), key, OWN_ANSWER, ""
        )
    answer_revision_question(settings, request_id, rev(settings, request_id), key, NEED_HELP, "")

    assert len(revision_questions(lanes.get_refine_state(settings, request_id))) == 1


def test_a_gone_question_says_so(settings):
    request_id = _blocked(settings, GapOnly())

    with pytest.raises(RefineError, match="not open any more"):
        answer_revision_question(
            settings,
            request_id,
            rev(settings, request_id),
            "revision:gap:other",
            NOT_NEEDED,
            "x" * 12,
        )


def test_g24_10_an_old_saved_checkpoint_is_read_into_the_card():
    from pydantic_classes.da_refine_models import RefineState
    from tests.da_old_shapes import old_checkpoint_refine_state

    state = RefineState.model_validate(old_checkpoint_refine_state("CVDA-2026-0001"))

    questions = revision_questions(state)

    assert [q.kind for q in questions] == ["conflict", "gap"]
    assert questions[0].key == "revision:conflict:AC-2:CV-PY-003"


def test_no_card_is_drawn_while_the_request_waits_for_a_senior(settings):
    request_id = _blocked(settings, BothClient())

    assert _with_revision_card([], settings, request_id, STATUS_ESCALATION) == []


def test_an_answer_from_an_old_screen_redraws_with_the_one_line_and_no_reload_text(settings):
    request_id = _blocked(settings, BothClient())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key
    old = rev(settings, request_id) - 1
    state = {"request_id": request_id, "refine_revision": old}

    done = perform_popup(
        settings, QUESTION_NEXT_ID, ASK_SENIOR, "Our team agreed this", state, 4, key
    )

    assert done == (5, "", "")
    said = " ".join(chat(settings, request_id, "assistant"))
    assert "out of date" in said.lower() and "reload" not in said.lower()


def test_i_need_help_says_there_is_none_and_leaves_the_question_open(settings):
    request_id = _blocked(settings, GapOnly())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key

    answer_revision_question(settings, request_id, rev(settings, request_id), key, NEED_HELP, "")

    assert "no extra help" in chat(settings, request_id, "assistant")[-1]


def test_the_card_next_button_routes_a_revision_key(settings):
    request_id = _blocked(settings, BothClient())
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key
    state = {"request_id": request_id, "refine_revision": rev(settings, request_id)}

    done = perform_popup(
        settings, QUESTION_NEXT_ID, ASK_SENIOR, "Our team agreed this exception", state, 4, key
    )

    assert done == (5, "", "")
