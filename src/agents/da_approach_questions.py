"""Fix G17 A1/A2/A4: the design choices of Approach as question-card questions. Plain code, no AI.

Like the Understand card, this only builds what the card draws: one `Question` per pending design
choice (the short label of each option with its full text under it, then "I need help deciding",
then "My own answer"), and the answers picked so far (drafts) in the card's own shape. The drafts
are saved by `da_approach_flow` (no AI call on Next or Back; the one settle call comes at Finish).
"""

from agents.da_question_popup import APPROACH_PREFIX, HELP_CHOICE, OWN_ANSWER, Option, Question
from pydantic_classes.da_approach_models import ApproachState, DesignChoice
from pydantic_classes.da_request_record_models import QuestionAnswer


def question_key(choice: DesignChoice) -> str:
    return APPROACH_PREFIX + choice.question


def _question(choice: DesignChoice) -> Question:
    # The uncut text of a cut field is kept in `full_text`; the card has room, so it shows it all.
    options = [
        Option(label, detail=choice.full_text.get(f"option_{number}", full))
        for number, (label, full) in enumerate(
            zip(choice.button_labels(), choice.options, strict=True), start=1
        )
    ]
    options += [Option(HELP_CHOICE), Option(OWN_ANSWER, own=True)]
    return Question(
        question_key(choice),
        "decision",
        choice.full_text.get("question", choice.question),
        tuple(options),
        impact=choice.full_text.get("impact", choice.impact),
    )


def approach_questions(state: ApproachState | None) -> list[Question]:
    """The card's questions: the pending design choices, in order (none when not at `choices`)."""
    if state is None or state.step != "choices":
        return []
    return [_question(choice) for choice in state.pending_choices]


def card_answers(state: ApproachState) -> dict[str, QuestionAnswer]:
    """The drafts as the card wants them (key -> answer); a draft of a gone question is left out."""
    keys = {question_key(c) for c in state.pending_choices}
    return {
        APPROACH_PREFIX + d.question: QuestionAnswer(
            key=APPROACH_PREFIX + d.question, option=d.option, text=d.text
        )
        for d in state.draft_answers
        if APPROACH_PREFIX + d.question in keys
    }


def card_index(state: ApproachState) -> int:
    """Which question the card shows: where the developer was, kept inside the list."""
    return max(0, min(state.draft_index, len(state.pending_choices) - 1))
