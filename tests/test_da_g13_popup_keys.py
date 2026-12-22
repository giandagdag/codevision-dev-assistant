"""G13 step 8: each question comes from one object held by its key (Q1), and the recommended
answer counts without a click (Q2). Callback level, no browser."""

import json

import pytest

from agents import da_question_popup as qp
from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_rule_conflicts import SUMMARY, record_fingerprint
from agents.da_understand_answers import popup_next
from callbacks.screen_callbacks import da_question_popup_callbacks as cb
from db_table_functions.db_tbl_da_understand import UnderstandError
from layouts import da_question_popup_layout as popup
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    RequestRecord,
    UnderstandSession,
)
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")

RID = "CVDA-2026-0001"
FIX = "It prints the text 'NO INPUT PROVIDED' as one plain sentence"


def _find(node, wanted_id):
    if getattr(node, "id", None) == wanted_id:
        return node
    children = getattr(node, "children", None)
    for child in children if isinstance(children, list) else [children]:
        found = None if child is None or isinstance(child, str) else _find(child, wanted_id)
        if found is not None:
            return found
    return None


def _two_conflicts() -> UnderstandSession:
    item = AcceptanceCriterion(
        id="AC-5", kind="failure", given="No input is given", when="The tool runs", then="It stops"
    )
    record = RequestRecord(request_id=RID, rulebook_version=1, acceptance_criteria=[item])
    conflicts = [
        RuleConflict(SUMMARY, "CV-PY-003", "Summary reason", "Summary wording 'S'"),
        RuleConflict("AC-5", "CV-PY-003", "Criterion reason", "Criterion wording 'C'"),
    ]
    session = UnderstandSession(
        request_id=RID, record=record, rule_check_state="ok", rule_conflicts=conflicts,
        step="correction",
    )  # fmt: skip
    session.rule_check_for = record_fingerprint(record)
    return session


def test_each_question_shows_its_own_why_and_suggestion():  # G13-9
    session = _two_conflicts()
    questions = qp.popup_questions(session)

    own = [("Summary reason", "Summary wording 'S'"), ("Criterion reason", "Criterion wording 'C'")]
    for index, (reason, wording) in enumerate(own):
        other_reason, other_wording = own[1 - index]
        modal = popup.question_modal(questions, index, {})
        text = _find(modal, "da-question-body").children
        shown = str(modal.children)
        assert reason in text and other_reason not in text
        assert wording in shown and other_wording not in shown  # the suggested wording line
        assert _find(modal, popup.QUESTION_KEY_ID).data == questions[index].key


def test_the_recommended_option_is_already_selected_until_an_answer_exists():  # Q2
    questions = qp.popup_questions(_two_conflicts())

    fresh = popup.question_modal(questions, 0, {})
    assert _find(fresh, popup.QUESTION_OPTIONS_ID).value == qp.USE_WORDING

    from pydantic_classes.da_request_record_models import QuestionAnswer

    own = {questions[0].key: QuestionAnswer(key=questions[0].key, option=qp.OWN_ANSWER, text="x")}
    assert _find(popup.question_modal(questions, 0, own), popup.QUESTION_OPTIONS_ID).value == (
        qp.OWN_ANSWER
    )


def test_find_question_uses_the_key_and_not_the_place():  # Q1
    questions = qp.popup_questions(_two_conflicts())
    key = questions[1].key

    assert qp.find_question(questions, key, 0) == 1  # the screen drew question 2
    assert qp.find_question(questions, "", 0) == 0  # an old screen: by place
    assert qp.find_question(questions, "conflict:AC-9:gone", 0) == -1


class _Client:
    model = "fake"

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            return LLMReply(text='{"advice": []}', provider="fake", model="fake")
        found = [] if FIX in prompt else [
            {"criterion": "AC-2", "rule": "CV-PY-003", "why": "Not plain", "fix": FIX}
        ]  # fmt: skip
        return LLMReply(text=json.dumps({"conflicts": found}), provider="fake", model="fake")


def _open_popup(settings):
    view = da_play.to_checkpoint(settings)
    return flow.choose_option(
        settings, view.request.request_id, flow.PROCEED_OPTION, view.revision, client=_Client()
    )


def test_next_without_an_option_takes_the_recommended_one(make_settings):  # G13-10 (callback level)
    settings = make_settings()
    after = _open_popup(settings)
    assert after.open_questions == 1

    done = popup_next(settings, after.request.request_id, "", "", after.revision, client=_Client())

    assert any("Your answers" in m.text for m in done.messages)
    assert FIX in " ".join(c.then for c in done.record.acceptance_criteria)


def test_a_key_that_is_gone_is_refused_and_nothing_is_saved(make_settings):
    settings = make_settings()
    after = _open_popup(settings)

    with pytest.raises(UnderstandError):
        popup_next(settings, after.request.request_id, "", "", after.revision, key="gap:gone")
    message = cb._perform_popup(
        settings, cb.QUESTION_NEXT_ID, "", "",
        {"request_id": after.request.request_id, "revision": after.revision}, 0, "gap:gone",
    )  # fmt: skip
    assert message[0] is cb.no_update and message[2]  # the sentence shows inside the popup
