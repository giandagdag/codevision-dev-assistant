"""Fix G36 Part C, the engine: Replace and Merge on a gap card when the criteria list is full."""

import json

import pytest

from agents.da_question_popup import (
    ADD_CRITERION,
    CONFLICT,
    FULL_LIST_LINE,
    MERGE_CRITERION,
    NEED_HELP,
    NOT_NEEDED,
    OWN_ANSWER,
    REPLACE_CRITERION,
)
from agents.da_rule_conflicts import LIMIT_CASE, record_fingerprint
from agents.da_understand_answers import (
    ONLY_SUCCESS,
    PICK_FIRST,
    PICK_TAKEN,
    card_questions,
    popup_back,
)
from agents.da_understand_rules import (
    FULL_LIST_MESSAGE,
    NEEDS_ONE_RESULT,
    NEEDS_THREE_PARTS,
    NEEDS_VISIBLE_RESULT,
    SAYS_THE_SAME,
)
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_understand import UnderstandError
from pydantic_classes.da_request_record_models import AutoReword, QuestionAnswer
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict
from tests.da_full_list import make_criteria, make_gap, press_next, request_with, session_of
from tests.test_da_g13_own_gap import PlainClient
from tests.test_da_understand_answers import GapsClient

pytestmark = pytest.mark.usefixtures("published_rulebook")
REASON = "this parcel is never sent"
FULL_OPTIONS = [REPLACE_CRITERION, MERGE_CRITERION, NOT_NEEDED, NEED_HELP]
JOINED = (
    "Given a parcel of type 3 or the apple parcel, when the label is printed, "
    "then the label shows code L3"
)


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _card(settings, request_id):
    session = session_of(settings, request_id)
    return card_questions(session)[session.popup_index]


def _labels(question):
    return [o.label for o in question.options]


def _refused(settings, request_id, message, option, text, pick):
    before = session_of(settings, request_id)
    with pytest.raises(UnderstandError) as error:
        press_next(settings, request_id, option, text, pick=pick)
    assert str(error.value) == message
    assert session_of(settings, request_id) == before  # nothing is saved


def _criterion(record, criterion_id):
    return next(c for c in record.acceptance_criteria if c.id == criterion_id)


def test_t2_the_second_card_is_full_after_the_first_takes_the_last_place(settings):
    request_id = request_with(settings, 19, gaps=2)
    first = _card(settings, request_id)
    assert ADD_CRITERION in _labels(first) and not first.full_list

    press_next(settings, request_id, ADD_CRITERION)

    second = _card(settings, request_id)
    assert _labels(second) == FULL_OPTIONS and second.full_list  # G36-2
    assert second.impact == FULL_LIST_LINE == "The list is full (20 of 20)."
    assert not any(o.recommended for o in second.options)
    assert second.detail == make_gap(1).suggested_criterion  # still shown on the card


@pytest.mark.parametrize(
    "option, text, line, event, kind",
    [
        (REPLACE_CRITERION, make_gap(0).suggested_criterion, "Replaced AC-2",
         "criterion_replaced", "failure"),
        (MERGE_CRITERION, JOINED, "Merged into AC-2", "criterion_merged", "success"),
    ],
)  # fmt: skip
def test_t3_the_picked_criterion_takes_the_new_text(settings, option, text, line, event, kind):
    request_id = request_with(settings, 20, gaps=1)

    done = press_next(settings, request_id, option, text, client=GapsClient(), pick="AC-2")

    criteria = done.record.acceptance_criteria
    assert [c.id for c in criteria] == [f"AC-{n}" for n in range(1, 21)]
    changed = _criterion(done.record, "AC-2")
    assert f"Given {changed.given}, when {changed.when}, then {changed.then}" == text
    assert changed.kind == kind
    assert [c for c in criteria if c.id != "AC-2"] == [
        c for c in make_criteria(20) if c.id != "AC-2"
    ]
    assert any(f"Gap 1: apple parcel → {line}: {text}" in m.text for m in done.messages)
    events = list_audit_events(settings.db_path, request_id)
    (found,) = [e for e in events if e.event_type == event]
    assert found.details == {"criterion": "AC-2", "gap": 1}


@pytest.mark.parametrize(
    "text, message",
    [
        ("", NEEDS_THREE_PARTS),
        ("It prints APPLE", NEEDS_THREE_PARTS),
        (f"Given {'x' * 301}, when it is sent, then a label is printed", NEEDS_THREE_PARTS),
        ("Given a box, when it is sent, then it shows 'A' or 'B'", NEEDS_ONE_RESULT),
        ("Given a box, when it is sent, then it works", NEEDS_VISIBLE_RESULT),
        (
            "Given a parcel of type 7, when the label is printed, then the label shows code L7",
            SAYS_THE_SAME.format(id="AC-7"),
        ),
        (
            "Given a parcel of type 3, when the label is printed, then the label shows code L3",
            SAYS_THE_SAME.format(id="AC-3"),
        ),
    ],
)
@pytest.mark.parametrize("option", [REPLACE_CRITERION, MERGE_CRITERION])
def test_c4_a_text_that_is_no_good_criterion_is_refused_on_its_card(
    settings, option, text, message
):
    request_id = request_with(settings, 20, gaps=2)

    _refused(settings, request_id, message, option, text, "AC-3")


def test_two_values_in_the_given_are_fine(settings):
    request_id = request_with(settings, 20, gaps=1)
    text = "Given code 'X' or 'Y', when it is sent, then the label shows 'Z'"

    done = press_next(
        settings, request_id, MERGE_CRITERION, text, client=GapsClient(), pick="AC-3"
    )

    assert _criterion(done.record, "AC-3").given == "code 'X' or 'Y'"


def test_t7_the_only_success_case_cannot_be_replaced_but_can_be_merged(settings):
    request_id = request_with(settings, 20, gaps=2)
    text = make_gap(0).suggested_criterion
    press_next(settings, request_id, REPLACE_CRITERION, text, pick="AC-2")

    other = make_gap(1).suggested_criterion
    message = ONLY_SUCCESS.format(id="AC-1")
    _refused(settings, request_id, message, REPLACE_CRITERION, other, "AC-1")

    done = press_next(
        settings, request_id, MERGE_CRITERION, other, client=GapsClient(), pick="AC-1"
    )
    assert _criterion(done.record, "AC-1").kind == "success"


def test_t7_a_criterion_is_picked_only_once(settings):
    request_id = request_with(settings, 19, gaps=3)
    press_next(settings, request_id, ADD_CRITERION)  # AC-20
    text = make_gap(1).suggested_criterion
    press_next(settings, request_id, REPLACE_CRITERION, text, pick="AC-3")

    ids = [c.id for c in _card(settings, request_id).picks]
    assert ids == [f"AC-{n}" for n in range(1, 20) if n != 3]
    text = make_gap(2).suggested_criterion
    for gone in ("AC-3", "AC-20", "AC-99"):
        message = PICK_TAKEN.format(id=gone)
        _refused(settings, request_id, message, REPLACE_CRITERION, text, gone)
    _refused(settings, request_id, PICK_FIRST, REPLACE_CRITERION, text, "")


def test_back_and_the_same_pick_on_an_earlier_card_opens_the_later_card(settings):
    request_id = request_with(settings, 20, gaps=3)
    texts = [make_gap(n).suggested_criterion for n in range(3)]
    press_next(settings, request_id, REPLACE_CRITERION, texts[0], pick="AC-3")
    press_next(settings, request_id, REPLACE_CRITERION, texts[1], pick="AC-5")
    for _ in range(2):
        popup_back(settings, request_id, session_of(settings, request_id).revision)
    # his saved pick is still free on his own card
    assert "AC-3" in [c.id for c in _card(settings, request_id).picks]
    press_next(settings, request_id, REPLACE_CRITERION, texts[0], pick="AC-5")

    session = session_of(settings, request_id)
    assert session.popup_index == 1
    assert "AC-5" not in [c.id for c in _card(settings, request_id).picks]


def test_a_saved_replace_still_counts_when_the_list_has_room_again(settings):
    answers = [
        QuestionAnswer(key="gap:apple parcel", option=NOT_NEEDED, text=REASON),
        QuestionAnswer(
            key="gap:bridge parcel", option=REPLACE_CRITERION,
            text=make_gap(1).suggested_criterion, criterion="AC-4",
        ),
    ]  # fmt: skip
    request_id = request_with(settings, 19, gaps=3, answers=answers, popup_index=2)

    done = press_next(settings, request_id, NOT_NEEDED, REASON, client=GapsClient())

    assert _criterion(done.record, "AC-4").then == "the label shows BRIDGE"
    assert len(done.record.acceptance_criteria) == 19


def test_t6_a_plain_words_answer_takes_the_last_place_and_finish_never_refuses(settings):
    request_id = request_with(settings, 19, gaps=2)
    press_next(settings, request_id, OWN_ANSWER, "it prints a warning")
    assert _labels(_card(settings, request_id)) == FULL_OPTIONS
    text = make_gap(1).suggested_criterion
    # at Finish the AI turns the plain words into the very text of the second card
    client = PlainClient(json.dumps({"criterion": text}))

    done = press_next(settings, request_id, REPLACE_CRITERION, text, client=client, pick="AC-4")

    assert len(done.record.acceptance_criteria) == 20
    assert _criterion(done.record, "AC-4") == make_criteria(20)[3]  # not replaced by a repeat
    said = [m.text for m in done.messages if m.text.startswith("Your answers:")][0]
    assert "Gap 2: bridge parcel → AC-20 already covers this" in said
    events = [e.event_type for e in list_audit_events(settings.db_path, request_id)]
    assert "criterion_replaced" not in events


def test_t8_the_old_result_and_the_undo_of_a_picked_criterion_are_gone(settings):
    old = AutoReword(
        criterion="AC-3", old_then="an older text",
        conflict=RuleConflict("AC-3", "R-1", "why", "a fix"),
    )  # fmt: skip
    request_id = request_with(
        settings, 20, gaps=1, auto_rewords=[old, old.model_copy(update={"criterion": "AC-4"})],
        replaced_results={"AC-3": ["an old result"], "AC-4": ["another old result"]},
    )  # fmt: skip

    text = make_gap(0).suggested_criterion
    press_next(settings, request_id, REPLACE_CRITERION, text, client=GapsClient(), pick="AC-3")

    session = session_of(settings, request_id)
    assert session.replaced_results == {"AC-4": ["another old result"]}
    assert [a.criterion for a in session.auto_rewords] == ["AC-4"]
    # a later conflict on this ID is a normal question, not "Two checks disagree"
    conflict = RuleConflict("AC-3", "R-1", "it breaks the rule", "the label shows code L3")
    later = session.model_copy(
        update={"step": "correction", "rule_conflicts": [conflict], "gaps": [],
                "rule_check_state": "ok", "rule_check_for": record_fingerprint(session.record)}
    )  # fmt: skip
    (question,) = [q for q in card_questions(later) if q.kind == CONFLICT]
    assert "conflicts with rule R-1" in question.text


def test_a_criterion_with_an_approved_exception_is_not_offered(settings):
    """Gian, #219: the approval is stored by ID, so it must not count for a new text."""
    request_id = request_with(settings, 20, gaps=2)
    session = session_of(settings, request_id)
    line = "RX-1: R-1 allowed for AC-6, approved by a senior, agreed"
    record = session.record.model_copy(update={"exceptions": [line]})
    session = session.model_copy(update={"record": record})

    ids = [c.id for c in card_questions(session)[0].picks]

    assert len(ids) == 19 and "AC-6" not in ids


def test_a_criterion_an_earlier_card_sends_to_a_senior_is_not_offered(settings):
    conflict = RuleConflict("AC-6", "R-1", "it breaks the rule", "")
    answer = QuestionAnswer(
        key="conflict:AC-6:R-1", option="Ask a senior for an exception", text=REASON
    )
    request_id = request_with(
        settings, 20, gaps=1, rule_conflicts=[conflict], answers=[answer], popup_index=1
    )

    assert "AC-6" not in [c.id for c in _card(settings, request_id).picks]


def test_no_replace_or_merge_when_nothing_can_be_picked(settings):
    request_id = request_with(settings, 20, gaps=1)
    session = session_of(settings, request_id)
    lines = [f"RX-{n}: R-1 allowed for AC-{n}, approved by a senior, ok" for n in range(1, 21)]
    record = session.record.model_copy(update={"exceptions": lines})

    (question,) = card_questions(session.model_copy(update={"record": record}))

    assert _labels(question) == [NOT_NEEDED, NEED_HELP]


def test_the_limit_gap_keeps_the_own_answer_on_a_full_list(settings):
    gap = Gap(LIMIT_CASE, "What is the maximum?", "")
    request_id = request_with(settings, 20, gaps=[gap, make_gap(1)])
    assert OWN_ANSWER in _labels(_card(settings, request_id))

    press_next(settings, request_id, OWN_ANSWER, "at most 30 parcels")

    assert session_of(settings, request_id).popup_index == 1


@pytest.mark.parametrize("option", [ADD_CRITERION, OWN_ANSWER])
def test_an_old_screen_that_still_sends_add_gets_the_real_reason(settings, option):
    request_id = request_with(settings, 20, gaps=2)

    _refused(settings, request_id, FULL_LIST_MESSAGE, option, "some words", "")


def test_an_answer_saved_before_g36_has_no_picked_criterion():
    old = {"key": "gap:x", "option": NOT_NEEDED, "text": REASON}

    assert QuestionAnswer.model_validate(old).criterion == ""


def test_help_leaves_the_criteria_as_they_are(settings):
    request_id = request_with(settings, 20, gaps=2)
    press_next(settings, request_id, NEED_HELP, "please help")

    second = _card(settings, request_id)

    assert [c.id for c in second.picks] == [f"AC-{n}" for n in range(1, 21)]
    assert second.full_list
