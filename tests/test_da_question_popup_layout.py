"""G12 step 14b (Q-1 layout): the question popup draws one question at a time."""

from agents.da_admin_labels import raw_names_in
from agents.da_question_popup import GAP, OWN_ANSWER, Option, Question
from layouts import da_question_popup_layout as popup
from pydantic_classes.da_request_record_models import QuestionAnswer
from tests.test_da_admin_label_scan import CODE_NAMES, shown_text


def _questions() -> list[Question]:
    options = (
        Option("Add the suggested criterion", recommended=True),
        Option("Not needed", needs_reason=True),
        Option(OWN_ANSWER, own=True),
    )
    return [
        Question(f"gap:{n}", GAP, f"Case {n}: what happens?", options, "Given x, then y")
        for n in range(4)
    ]


def _find(node, wanted_id):
    if getattr(node, "id", None) == wanted_id:
        return node
    children = getattr(node, "children", None)
    for child in children if isinstance(children, list) else [children]:
        found = None if child is None or isinstance(child, str) else _find(child, wanted_id)
        if found is not None:
            return found
    return None


def test_q1_title_counts_and_recommended_first_own_last():
    modal = popup.question_modal(_questions(), 1, {})

    assert modal.children[0].children == "Question 2 of 4"  # G16 C1: the card's first line
    radios = _find(modal, popup.QUESTION_OPTIONS_ID).children.children
    assert [r.label for r in radios] == [
        "Add the suggested criterion (Recommended)", "Not needed", OWN_ANSWER,
    ]  # fmt: skip
    assert _find(modal, popup.QUESTION_BACK_ID).disabled is False
    assert _find(modal, popup.QUESTION_NEXT_ID).children == "Next"


def test_q1_first_has_no_back_and_last_says_finish():
    first = popup.question_modal(_questions(), 0, {})
    last = popup.question_modal(_questions(), 3, {})

    assert _find(first, popup.QUESTION_BACK_ID).disabled is True
    assert _find(last, popup.QUESTION_NEXT_ID).children == "Finish"


def test_q1_a_saved_answer_is_shown_again_so_it_can_be_changed():
    answers = {"gap:1": QuestionAnswer(key="gap:1", option="Not needed", text="covered elsewhere")}
    modal = popup.question_modal(_questions(), 1, answers)

    assert _find(modal, popup.QUESTION_OPTIONS_ID).value == "Not needed"
    box = _find(modal, popup.QUESTION_TEXT_ID)
    assert box.value == "covered elsewhere"
    assert box.style == {}


def test_q1_text_box_is_hidden_until_an_option_needs_it():
    assert _find(popup.question_modal(_questions(), 0, {}), popup.QUESTION_TEXT_ID).style == {
        "display": "none"
    }


def test_q4_hint_and_reopen_words():
    assert popup.send_hint(3) == "Answer the 3 open questions first"
    assert popup.send_hint(1) == "Answer the open question first"
    assert popup.reopen_label(3) == "Answer the open questions (3)"


def test_q1_words_show_no_raw_names():
    lines = [
        shown_text(popup.question_modal(_questions(), 0, {})),
        popup.REASON_BOX_LABEL,
        popup.OWN_BOX_LABEL,
        popup.send_hint(3),
        popup.reopen_label(3),
    ]

    assert all(lines)
    assert not [line for line in lines if raw_names_in(line, CODE_NAMES)]
