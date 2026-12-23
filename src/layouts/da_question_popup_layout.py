"""Fix G12 Q1: the question popup. One question at a time, recommended answer first.

Like a 5250 prompt panel that walks through its fields: "Question 2 of 4", Back and Next, and an
answer can be changed before the end. This file only draws; the callbacks come in step 14c.
All words are constants, so the label scan can read them.
"""

import dash_mantine_components as dmc
from dash import dcc, html

from agents.da_merge_criteria import criterion_text
from agents.da_question_popup import PICK_OPTIONS, Option, Question
from pydantic_classes.da_approach_text import cut_text
from pydantic_classes.da_request_record_models import QuestionAnswer
from styles import da_styles

QUESTION_MODAL_ID = "da-question-modal"
QUESTION_OPTIONS_ID = "da-question-options"
QUESTION_TEXT_ID = "da-question-text"
QUESTION_ERROR_ID = "da-question-error"
QUESTION_BACK_ID = "da-question-back"
QUESTION_NEXT_ID = "da-question-next"
QUESTION_REOPEN_ID = "da-question-reopen"
QUESTION_LATER_ID = "da-question-later"
QUESTION_KEY_ID = "da-question-key"
QUESTION_DRAFT_ID = "da-question-draft"  # C8: option and text typed but not yet sent
QUESTION_HINT_ID = "da-question-hint"  # G17 A3: "Pick an answer" while nothing is picked
# Fix G36 C2/C3: the part of the card for Replace and Merge
QUESTION_PICK_BOX_ID = "da-question-pick-box"  # the group around the parts below
QUESTION_PICK_ID = "da-question-pick"  # the dropdown of criteria
QUESTION_CRITERION_ID = "da-question-criterion"  # the new text, never the reason box
QUESTION_OLD_ID = "da-question-old"  # the text of the picked criterion as it is now
QUESTION_MERGE_ID = "da-question-merge"  # "Merging..." and what the merge call says
QUESTION_FULL_ID = "da-question-full"  # the criteria texts and the suggestion, for the browser
QUESTION_ASK_ID = "da-question-ask"  # a merge asked of the AI: its number, question and pick
QUESTION_REPLY_ID = "da-question-reply"  # the answer to that ask, with the same number
QUESTION_DONE_ID = "da-question-done"  # the last answer that reached the browser
COMPOSER_SLOT_ID ="da-composer-slot"  # G16: the composer, hidden while the card shows
HIDDEN = {"display": "none"}  # the composer slot while the card shows
CARD_SHOWN = da_styles.QUESTION_CARD
CARD_HIDDEN = da_styles.QUESTION_CARD_HIDDEN

TITLE_TEXT = "Question {number} of {total}"
ANSWER_LATER_LABEL = "Answer later"
BACK_LABEL = "Back"
NEXT_LABEL = "Next"
FINISH_LABEL = "Finish"
REASON_BOX_LABEL = "Your reason (at least 10 characters)"
OWN_BOX_LABEL = "Your own answer"
HELP_BOX_LABEL = "Note for the senior (optional)"
DETAIL_LABEL = "Suggested wording"
REOPEN_LABEL = "Answer the open questions ({count})"
PICK_HINT = "Pick an answer"
PICK_LABEL = "Criterion"
PICK_PLACEHOLDER = "Pick a criterion"
CRITERION_BOX_LABEL = "New text of this criterion"
OLD_TEXT_LABEL = "Text now: "
MERGING_TEXT = "Merging..."
NO_MERGE = {"n": 0}  # no merge asked yet
PICK_TEXT_MAX = 90  # a dropdown line: the ID and the start of the criterion
SEND_HINT = "Answer the {count} open questions first"
SEND_HINT_ONE = "Answer the open question first"


def reopen_label(count: int) -> str:
    return REOPEN_LABEL.format(count=count)


def send_hint(count: int) -> str:
    return SEND_HINT_ONE if count == 1 else SEND_HINT.format(count=count)


def _chosen(question: Question, answer: QuestionAnswer | None) -> Option | None:
    if answer is None:
        return None
    return next((o for o in question.options if o.label == answer.option), None)


def box_for(chosen: Option | None) -> tuple[str, bool]:
    """The text box under the options: its label, and whether it shows (an own answer, a reason
    or a help note needs it)."""
    if chosen is not None and chosen.help:
        return HELP_BOX_LABEL, True
    label = OWN_BOX_LABEL if chosen is not None and chosen.own else REASON_BOX_LABEL
    return label, chosen is not None and (chosen.own or chosen.needs_reason)


def _is_pick(answer: QuestionAnswer | None) -> bool:
    """G36: this answer is a Replace or Merge, so its text belongs to the criterion box."""
    return answer is not None and answer.option in PICK_OPTIONS


def _text_box(chosen: Option | None, answer: QuestionAnswer | None) -> dmc.Textarea:
    """One box for a reason, an own answer or a help note; hidden until an option that needs it."""
    label, show = box_for(chosen)
    return dmc.Textarea(
        id=QUESTION_TEXT_ID,
        label=label,
        value=answer.text if answer is not None and not _is_pick(answer) else "",
        autosize=True,
        minRows=2,
        mt="sm",
        style={} if show else {"display": "none"},
    )


def _pick_box(question: Question, answer: QuestionAnswer | None) -> html.Div:
    """Fix G36 C2/C3: the dropdown and the text box of Replace and Merge. Always drawn, so the
    callbacks find their parts, and hidden until one of the two is chosen."""
    texts = {c.id: criterion_text(c) for c in question.picks}
    lines = [
        {"value": c, "label": cut_text(f"{c}: {text}", PICK_TEXT_MAX)} for c, text in texts.items()
    ]
    picked = answer.criterion if _is_pick(answer) and answer.criterion in texts else None
    return html.Div(
        [
            dcc.Store(
                id=QUESTION_FULL_ID, data={"texts": texts, "suggested": question.detail.strip()}
            ),
            # An empty store takes back its old data when the card is drawn again, which would ask
            # the AI a second time. So these start with a number no ask can have.
            *[
                dcc.Store(id=store_id, data=NO_MERGE)
                for store_id in (QUESTION_ASK_ID, QUESTION_REPLY_ID, QUESTION_DONE_ID)
            ],
            dmc.Text("", id=QUESTION_MERGE_ID, size="sm", mt="sm"),
            dmc.Select(
                id=QUESTION_PICK_ID, label=PICK_LABEL, placeholder=PICK_PLACEHOLDER, data=lines,
                value=picked, allowDeselect=False, maxDropdownHeight=220, mt="sm",
            ),
            dmc.Text(
                f"{OLD_TEXT_LABEL}{texts[picked]}" if picked else "",
                id=QUESTION_OLD_ID, size="xs", c=da_styles.MUTED, mt=4,
            ),
            dmc.Textarea(
                id=QUESTION_CRITERION_ID, label=CRITERION_BOX_LABEL,
                value=answer.text if _is_pick(answer) else "", autosize=True, minRows=2, mt="xs",
            ),
        ],
        id=QUESTION_PICK_BOX_ID,
        style={} if _is_pick(answer) else HIDDEN,
    )  # fmt: skip


def question_modal(
    questions: list[Question],
    index: int,
    answers: dict[str, QuestionAnswer],
    opened: bool = True,
    error: str = "",
) -> dmc.Paper:
    """G16 C1: the card for question `index` (0-based) of `questions`. Recommended option is already
    first in `question.options`; "My own answer" is last."""
    question = questions[index]
    answer = answers.get(question.key)
    chosen = _chosen(question, answer)
    # G13 Q2: with no answer yet the recommended option is already selected, and Next or Finish
    # takes it as it stands.
    shown = chosen or next((o for o in question.options if o.recommended), None)
    last = index == len(questions) - 1
    body = [
        dcc.Store(id=QUESTION_KEY_ID, data=question.key),  # G13 Q1: answers go to this question
        dmc.Text(question.text, id="da-question-body", size="sm", fw=600, mb="xs"),
        dmc.Text(question.impact, size="xs", c=da_styles.MUTED, mb="xs")
        if question.impact.strip()
        else None,
        dmc.Text(f"{DETAIL_LABEL}: {question.detail}", size="sm", mb="xs")
        if question.detail.strip()
        else None,
        dmc.RadioGroup(
            id=QUESTION_OPTIONS_ID,
            value=shown.label if shown is not None else None,
            children=dmc.Stack(
                [
                    # the full text, only when it says more than the label (a short option has none)
                    dmc.Radio(
                        label=o.shown,
                        value=o.label,
                        description=o.detail if o.detail != o.label else None,
                    )
                    for o in question.options
                ],
                gap="xs",
            ),
        ),
        _text_box(chosen, answer),
        _pick_box(question, answer),
        dmc.Text(error, id=QUESTION_ERROR_ID, c="red", size="sm", mt="xs"),
        dmc.Text("", id=QUESTION_HINT_ID, size="xs", c=da_styles.MUTED),
        dmc.Group(
            [
                dmc.Button(ANSWER_LATER_LABEL, id=QUESTION_LATER_ID, variant="subtle"),
                dmc.Group(
                    [
                        dmc.Button(
                            BACK_LABEL, id=QUESTION_BACK_ID, variant="default", disabled=index == 0
                        ),
                        dmc.Button(FINISH_LABEL if last else NEXT_LABEL, id=QUESTION_NEXT_ID),
                    ]
                ),
            ],
            justify="space-between",
            mt="sm",
            style=da_styles.QUESTION_FOOTER,  # C4: stays visible while the card scrolls
        ),
    ]
    # `opened` means "shown" (Z3: name kept). The card is always drawn; display none hides it.
    return dmc.Paper(
        [
            dmc.Text(TITLE_TEXT.format(number=index + 1, total=len(questions)), fw=700, mb="xs"),
            *[part for part in body if part is not None],
        ],
        id=QUESTION_MODAL_ID,
        withBorder=True,
        radius="md",
        p="sm",
        style=CARD_SHOWN if opened else CARD_HIDDEN,
    )


def reopen_button(count: int) -> dmc.Button:
    """Shown under the chat while questions are open and the popup is closed (Q4)."""
    return dmc.Button(reopen_label(count), id=QUESTION_REOPEN_ID, variant="light")
