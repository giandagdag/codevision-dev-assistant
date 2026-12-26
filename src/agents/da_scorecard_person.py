"""Fix G41 A2 and A3: the pretend developer, who answers the questions of a scorecard request.

Plain code, never a second AI: the prepared answer when its trigger words are in the question, else
the recommended option, else "Use the simplest safe choice". It uses the same functions as the
screen (popup, text box, Proceed), and never asks a senior or for help.

AS400 picture: a CL program that fills in the panels of an interactive job from a prepared file."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from agents.da_purpose import PURPOSE_QUESTION
from agents.da_question_popup import (
    ADVICE,
    ASK_INSTALL_PREFIX,
    ASK_SENIOR,
    CONFLICT,
    PICK_OPTIONS,
    Question,
    find_question,
    recommended_label,
)
from agents.da_rule_conflicts import LIMIT_CASE
from agents.da_scorecard_set import prepared_answer
from agents.da_understand_advice import TRY_AGAIN_ADVICE
from agents.da_understand_answers import card_questions, popup_next
from agents.da_understand_checks import SCOPE_CONFLICT_PREFIX
from agents.da_understand_flow import (
    CORRECTION_QUESTION,
    PROCEED_OPTION,
    choose_option,
    get_understand_view,
    set_functions_in_scope,
    skip_optional,
    submit_answer,
)
from agents.da_understand_rules import TRY_AGAIN_OPTION
from configs.da_config import Settings
from db_table_functions.db_tbl_da_understand import (
    StaleRevisionError,
    UnderstandError,
    get_session,
)
from pydantic_classes.da_models import STATUS_ESCALATION, STATUS_STOPPED
from pydantic_classes.da_scorecard_models import Asked, ScorecardRequest

SIMPLEST = "Use the simplest safe choice"
MAX_ANSWERS = 12
MAX_ACTIONS = 40  # answers, Proceed and Try again together: no conversation goes on for ever
RETRY_BUTTONS = {
    TRY_AGAIN_ADVICE: "The design advice check could not run.",
    TRY_AGAIN_OPTION: "The rule check could not run.",
}

# How a conversation ends.
AGREED, SENIOR, STOPPED, TOO_MANY = "agreed", "senior", "stopped", "too_many"


class RunStopped(Exception):
    """The Admin pressed Stop. The request that was going is not saved."""


class CheckFailed(Exception):
    """A check of the app failed twice in a row. The message says which one."""


@dataclass
class Talk:
    asked: list[Asked] = field(default_factory=list)
    end: str = ""


def answer_all(
    settings: Settings, request_id: str, item: ScorecardRequest, stop: Callable[[], bool],
    talk: Talk,
) -> None:  # fmt: skip
    """Go on until the request is agreed, stopped, with a senior, or asked too much. `talk` is
    filled on the way, so the questions are kept when an error ends the try."""
    retried = ""
    for _ in range(MAX_ACTIONS):
        if stop():
            raise RunStopped
        view = get_understand_view(settings, request_id)
        session = get_session(settings.db_path, request_id)
        talk.end = _end_of(view.request.status, session.step)
        if talk.end:
            return
        if session.step == "checkpoint":
            _proceed(settings, session, item)
            retried = ""
            continue
        questions = card_questions(session)
        button = "" if questions else next((b for b in RETRY_BUTTONS if b in view.choices), "")
        if button:
            if button == retried:
                raise CheckFailed(RETRY_BUTTONS[button])
            choose_option(settings, request_id, button, session.revision)
            retried = button
            continue
        retried = ""
        if len(talk.asked) >= MAX_ANSWERS:
            break
        if questions:
            place = find_question(questions, "", session.popup_index)
            talk.asked.append(_answer_card(settings, session, item, questions[place]))
        elif view.can_skip:
            skip_optional(settings, request_id, session.revision)
        else:
            talk.asked.append(_answer_in_words(settings, view, item))
    talk.end = TOO_MANY


def _end_of(status: str, step: str) -> str:
    if status == STATUS_STOPPED:
        return STOPPED
    if status == STATUS_ESCALATION or step == "senior":
        return SENIOR
    return AGREED if step == "done" else ""


def _proceed(settings: Settings, session, item: ScorecardRequest) -> None:
    revision = session.revision
    if item.functions and session.record.functions_in_scope != item.functions:
        # The AI's guess is ticked on the screen; the developer corrects it to what he means.
        view = set_functions_in_scope(settings, session.request_id, item.functions, revision)
        revision = view.revision
    choose_option(settings, session.request_id, PROCEED_OPTION, revision)


def _answer_card(settings: Settings, session, item: ScorecardRequest, question: Question) -> Asked:
    """Answer the question of the popup with the first answer the app accepts."""
    problem: UnderstandError | None = None
    for option, text, how in _possible_answers(item, question):
        try:
            popup_next(
                settings, session.request_id, option, text, session.revision, key=question.key
            )
        except StaleRevisionError:
            raise  # the answer was saved, so another try would only hide what went wrong
        except UnderstandError as error:  # for example: a limit needs a number
            problem = error
            continue
        shown = f"{option}: {text}" if text else option
        return Asked(question=question.text, answer=shown, how=how, fixed=_is_fixed(question))
    raise problem or UnderstandError(f"No answer fits this question: {question.text}")


def _possible_answers(
    item: ScorecardRequest, question: Question
) -> Iterator[tuple[str, str, str]]:
    """(option, text, how), the best one first."""
    options = [
        o for o in question.options
        if not o.help and o.label not in (ASK_SENIOR, *PICK_OPTIONS)
        and not o.label.startswith(ASK_INSTALL_PREFIX)
    ]  # fmt: skip
    recommended = recommended_label(question)
    prepared = prepared_answer(item.answers, question.text)
    # An answer to advice or a conflict is pasted over a sentence of the requirement, and the
    # prepared answers are no such sentences: there the app's own suggestion goes first.
    if prepared and not (recommended and question.kind in (ADVICE, CONFLICT)):
        labels = [o.label for o in options]
        if prepared in labels:
            yield prepared, "", "prepared"
        yield from ((o.label, prepared, "prepared") for o in options if o.own)
        yield from ((o.label, prepared, "prepared") for o in options if o.needs_reason)
    if recommended:
        yield recommended, "", "recommended"
    yield from ((o.label, SIMPLEST, "simplest") for o in options if o.own)
    for option in options:
        if not option.own:
            yield option.label, SIMPLEST if option.needs_reason else "", "simplest"


def _is_fixed(question: Question) -> bool:
    return question.text == PURPOSE_QUESTION or question.case == LIMIT_CASE


def _answer_in_words(settings: Settings, view, item: ScorecardRequest) -> Asked:
    """The text box: the app lists what is missing and asks what should change."""
    question = next(m.text for m in reversed(view.messages) if m.speaker == "assistant")
    question = question.removesuffix(CORRECTION_QUESTION).strip()
    prepared = prepared_answer(item.answers, question)
    submit_answer(settings, view.request.request_id, prepared or SIMPLEST, view.revision)
    return Asked(
        question=question, answer=prepared or SIMPLEST, how="prepared" if prepared else "simplest",
        # The app writes this list for any AI. Only a scope conflict is something the AI saw.
        fixed=SCOPE_CONFLICT_PREFIX not in question,
    )  # fmt: skip
