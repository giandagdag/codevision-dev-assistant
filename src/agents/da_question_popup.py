"""Fix G12 Q1/Q2: the open questions of one request, one list, one answer each. Plain code, no AI.

Like a 5250 prompt panel that walks through its fields one by one: this module builds the list of
questions (conflicts, gaps, open decisions), the options per kind (recommended first, own answer
last), and checks and keeps the answers on the session. The popup screen only draws it.
"""

import uuid
from dataclasses import dataclass, replace

from agents import da_understand_advice as advice
from agents.da_purpose import PURPOSE_CHOICES, PURPOSE_QUESTION, consumer_from_text
from agents.da_rule_conflicts import (
    LIMIT_CASE,
    LOGIC,
    OUTPUT_RULE,
    TWO_RESULTS_LINE,
    best_output_value,
    is_either_or,
    logic_pair,
    same_result,
)
from agents.da_understand_rules import (
    EXCEPTION_MIN_CHARS,
    FULL_LIST_MESSAGE,
    open_conflicts,
    open_gaps,
)
from da_logging import get_logger
from pydantic_classes.da_request_record_models import (
    LIST_LENGTH_LIMIT,
    AcceptanceCriterion,
    QuestionAnswer,
    UnderstandSession,
)

logger = get_logger(__name__)

RECOMMENDED_TAG = " (Recommended)"
USE_WORDING = "Use the suggested wording"
ASK_SENIOR = "Ask a senior for an exception"
ADD_CRITERION = "Add the suggested criterion"
ADD_TO_OUTPUTS = "Add it to the outputs"
ASK_INSTALL_PREFIX = "Ask to install "
USE_ALTERNATIVE_PREFIX = "Use an installed alternative: "
PACKAGE = "package"
NOT_NEEDED = "Not needed"
OWN_ANSWER = "My own answer"
# Fix G36 C2/C3: the two answers of a gap card when the criteria list is full
REPLACE_CRITERION = "Replace a criterion"
MERGE_CRITERION = "Merge with a criterion"
PICK_OPTIONS = (REPLACE_CRITERION, MERGE_CRITERION)
FULL_LIST_LINE = f"The list is full ({LIST_LENGTH_LIMIT} of {LIST_LENGTH_LIMIT})."
REASON_TOO_SHORT = f"Please type a reason of at least {EXCEPTION_MIN_CHARS} characters."
OWN_ANSWER_EMPTY = "Please type your own answer."
NO_OPTION = "Please choose one of the options."

CONFLICT, GAP, DECISION, ADVICE = "conflict", "gap", "decision", "advice"
HELP_CHOICE = "I need help deciding"
NEED_HELP = "I need help"  # G13 Q4: on every question
APPROACH_PREFIX = "approach:"  # G17 A1: the key prefix of a design-choice question
REVISION_PREFIX = "revision:"  # G24 V6: the key prefix of a conflict or gap of a revision


@dataclass(frozen=True)
class Option:
    label: str  # the plain label, also what is stored in the answer
    recommended: bool = False
    needs_reason: bool = False  # a reason box of 10+ characters
    own: bool = False  # a free text box
    help: bool = False  # G13 Q4: not an answer; an optional note, the question stays open
    detail: str = ""  # G17 A2: the full option text, drawn small under the label (empty = none)

    @property
    def shown(self) -> str:
        return self.label + (RECOMMENDED_TAG if self.recommended else "")


@dataclass(frozen=True)
class Question:
    key: str  # same key again for the same question, so an answer survives a re-check
    kind: str
    text: str  # the question in plain words, in full
    options: tuple[Option, ...]
    detail: str = ""  # the suggested wording or criterion, shown under the question
    case: str = ""  # gaps: the case, remembered once answered (Q6)
    impact: str = ""  # G17 A2: what the answer changes, drawn small under the question
    full_list: bool = False  # G36 C1: a gap card with no room left for a new criterion
    picks: tuple[AcceptanceCriterion, ...] = ()  # G36 C5: the criteria Replace and Merge may take


def open_questions(session: UnderstandSession) -> list[Question]:
    """Design advice first (the rule check waits for it), then conflicts, gaps and open decisions
    (the purpose question is a decision)."""
    questions = [
        _advice_question(g, advice.question_key(g[0]) in session.advice_failed)
        for g in advice.groups(session)
    ]
    questions += [_conflict_question(c, session) for c in open_conflicts(session)]
    questions += [_gap_question(g) for g in open_gaps(session)]
    questions += [_decision_question(session, d) for d in session.pending_decisions]
    return _finish(session, questions)


def _finish(session: UnderstandSession, questions: list[Question]) -> list[Question]:
    questions = [_with_fallback(session, q) for q in questions]
    return [replace(q, options=(*q.options, Option(NEED_HELP, help=True))) for q in questions]


def package_question(issue) -> Question:
    """G13 K3: a package that is not installed, asked after the build stopped on it. The installed
    alternative is offered only when the design-advice check named one (never made up here)."""
    options = [Option(f"{ASK_INSTALL_PREFIX}{issue.name} on the server", needs_reason=True)]
    if issue.alternative:
        options.insert(0, Option(f"{USE_ALTERNATIVE_PREFIX}{issue.alternative}", recommended=True))
    text = (
        f"The package {issue.name} is needed but not installed on the server. The build waits "
        "until you answer."
    )
    return Question(f"{PACKAGE}:{issue.name}", PACKAGE, text, tuple(options))


def _with_fallback(session: UnderstandSession, question: Question) -> Question:
    """G13 P7-4: a question is never drawn without answers to pick. If its kind gave none, offer
    My own answer (I need help is added after) and log one line: IDs and kind only, no AI text."""
    if question.options:
        return question
    code = f"DA-E-{uuid.uuid4().hex[:4].upper()}"
    logger.warning(
        "question with no options: request=%s kind=%s code=%s",
        session.request_id, question.kind, code,
    )  # fmt: skip
    return replace(question, options=(Option(OWN_ANSWER, own=True),))


def asked_help(session: UnderstandSession, question: Question) -> bool:
    """G13 Q4: the developer picked "I need help" here. That is not an answer."""
    answer = answer_for(session, question)
    return answer is not None and answer.option == NEED_HELP


def popup_questions(session: UnderstandSession) -> list[Question]:
    """What the popup asks: everything open at the correction step (conflicts, gaps) and at the
    decision step (decisions, and any conflict or gap still open). F1: one popup, one AI call."""
    if session.package_issues:  # K3: after the build stopped; nothing else is open then
        return _finish(session, [package_question(i) for i in session.package_issues])
    if session.step not in ("correction", "decision"):
        return []
    return open_questions(session)


def _advice_question(group, failed: bool = False) -> Question:
    """G13 Q3: design advice as a question: Switch (recommended) or Keep with a reason. A1: one
    question for the items of a group; its key is the first item's, as before. G25 A3: after a
    failed Switch the question has no Switch: Keep or My own answer."""
    item = group[0]
    options = (
        Option(f"{advice.KEEP_PREFIX}{item.asked}", needs_reason=True),
        Option(OWN_ANSWER, own=True),
    ) if failed else (
        Option(f"{advice.SWITCH_PREFIX}{item.suggest}", recommended=True),
        Option(f"{advice.KEEP_PREFIX}{item.asked}", needs_reason=True),
    )  # fmt: skip
    return Question(advice.question_key(item), ADVICE, advice.advice_line(item, group), options)


def recommended_label(question: Question) -> str:
    """G13 Q2: the label of the recommended option, or "" when the question has none."""
    return next((o.label for o in question.options if o.recommended), "")


def find_question(questions: list[Question], key: str, fallback: int) -> int:
    """G13 Q1: the position of the question the screen drew, found by its key and not by its place
    in the list. No key (an old screen) uses `fallback`; a key that is gone gives -1."""
    if not key:
        return min(fallback, len(questions) - 1)
    return next((i for i, q in enumerate(questions) if q.key == key), -1)


def is_install_conflict(conflict) -> bool:
    """G13 K3: a library that is simply not installed (a blocked import is not this)."""
    return conflict.rule.startswith("LIB:") and "not installed" in conflict.why


def install_label(conflict) -> str:
    return f"{ASK_INSTALL_PREFIX}{conflict.rule.removeprefix('LIB:')} on the server"


def _conflict_question(conflict, session: UnderstandSession) -> Question:
    # K3/K4: a package that is not installed is asked of an Admin, not of a senior
    ask = Option(install_label(conflict), needs_reason=True) if is_install_conflict(conflict) \
        else Option(ASK_SENIOR, needs_reason=True)  # fmt: skip
    options = [ask, Option(OWN_ANSWER, own=True)]
    text = f"{conflict.criterion} conflicts with rule {conflict.rule}: {conflict.why}"
    if conflict.rule == LOGIC:
        text = f"{conflict.criterion} may expect the wrong result: {conflict.why}"
    if conflict.rule == OUTPUT_RULE:  # G23 U1: pick a listed output, add this one, or write it
        return _output_question(conflict, session)
    pair = logic_pair(session.record, conflict)
    if pair:  # G23 U2: one question names both criteria; each result is an answer
        return _pair_question(conflict, pair)
    current = next((c.then for c in session.record.acceptance_criteria
                    if c.id == conflict.criterion), "")  # fmt: skip
    back = any(same_result(conflict.fix, old)
               for old in session.replaced_results.get(conflict.criterion, []))  # fmt: skip
    if back:  # G13 L2: the check wants a value he replaced; two checks disagree, so he decides
        options = [Option(OWN_ANSWER, own=True)]  # I need help is added later
        text = (
            f"Two checks disagree about {conflict.criterion}: one suggests {current}, the other "
            f"{conflict.fix}. Please write the correct result."
        )
    elif conflict.fix.strip():  # a plain conflict may have advice only, nothing to paste
        open_ended = is_either_or(conflict.fix)  # P7-2: no Recommended on an either/or wording
        options.insert(0, Option(USE_WORDING, recommended=not open_ended))
        text += f" {TWO_RESULTS_LINE}" if open_ended else ""
    return Question(
        f"{CONFLICT}:{conflict.criterion}:{conflict.rule}", CONFLICT, text, tuple(options),
        conflict.fix,
    )  # fmt: skip


USE_OUTPUT_PREFIX = "Use '"


def use_output_label(value: str) -> str:
    return f"{USE_OUTPUT_PREFIX}{value}'"


def _output_question(conflict, session: UnderstandSession) -> Question:
    options = [Option(ADD_TO_OUTPUTS), Option(OWN_ANSWER, own=True)]
    best = best_output_value(session.record, conflict.criterion)
    if best and conflict.fix.strip():
        options.insert(0, Option(use_output_label(best), recommended=True))
    key = f"{CONFLICT}:{conflict.criterion}:{conflict.rule}"
    return Question(key, CONFLICT, conflict.why, tuple(options), conflict.fix)


def _pair_question(conflict, pair) -> Question:
    first, second = pair
    text = (
        f"{first.id} ({first.given[:50]}) and {second.id} ({second.given[:50]}) are the same kind "
        "of bad input but expect different results. Which is right?"
    )
    options = [Option(use_output_label(c.then)) for c in pair]
    if conflict.fix.strip() and not is_either_or(conflict.fix):  # the AI's wording is offered too
        options.append(Option(USE_WORDING))
    options.append(Option(OWN_ANSWER, own=True))
    key = f"{CONFLICT}:{conflict.criterion}:{conflict.rule}"
    return Question(key, CONFLICT, text, tuple(options), conflict.fix)


def pair_target(conflict, pair, option: str):
    """The criterion that takes the picked result (the other one), and that result; None when the
    option is not one of the two results."""
    for chosen, other in (pair, pair[::-1]):
        if option == use_output_label(chosen.then):
            return other.id, chosen.then
    return None


def _gap_question(gap) -> Question:
    options = [Option(NOT_NEEDED, needs_reason=True), Option(OWN_ANSWER, own=True)]
    text = f"{gap.case}: {gap.question}"
    if gap.suggested_criterion.strip():
        open_ended = is_either_or(gap.suggested_criterion)  # P7-2
        options.insert(0, Option(ADD_CRITERION, recommended=not open_ended))
        text += f" {TWO_RESULTS_LINE}" if open_ended else ""
    return Question(
        f"{GAP}:{gap.case}", GAP, text, tuple(options), gap.suggested_criterion, gap.case
    )  # fmt: skip


def full_list_question(question: Question) -> Question:
    """Fix G36 C1: the gap card when the criteria list is full. Nothing can be added, so it offers
    Replace and Merge (when there is a criterion to pick) and nothing is recommended. The
    limit-value gap keeps My own answer: that one goes into the inputs."""
    kept = [
        o for o in question.options
        if o.label != ADD_CRITERION and (not o.own or question.case == LIMIT_CASE)
    ]  # fmt: skip
    extra = [Option(label) for label in PICK_OPTIONS] if question.picks else []
    return replace(
        question, options=(*extra, *kept), impact=FULL_LIST_LINE, full_list=True
    )


def _decision_question(session: UnderstandSession, decision) -> Question:
    choices = [
        c for c in decision.options if c != HELP_CHOICE
    ]  # help is its own button, not an answer
    best = _recommended_choice(session, decision.question, choices)
    if best in choices:
        choices.remove(best)
        choices.insert(0, best)
    options = [Option(c, recommended=(c == best)) for c in choices]
    if decision.question != PURPOSE_QUESTION:  # the purpose answer fills a fixed field
        options.append(Option(OWN_ANSWER, own=True))
    return Question(f"{DECISION}:{decision.question}", DECISION, decision.question, tuple(options))


def _recommended_choice(session: UnderstandSession, question: str, choices: list[str]) -> str:
    """The AI lists its recommended option first. The purpose question recommends from the text."""
    if question != PURPOSE_QUESTION:
        return choices[0] if choices else ""
    wanted = consumer_from_text(session.record)
    return next((label for label, value in PURPOSE_CHOICES.items() if value == wanted), "")


def answer_problem(question: Question, option: str, text: str) -> str:
    """ "" when the answer is complete, else a plain sentence saying what is missing."""
    chosen = next((o for o in question.options if o.label == option), None)
    if chosen is None:
        # an old screen can still send Add or My own answer: say the real reason (G36 B1)
        full = question.full_list and option in (ADD_CRITERION, OWN_ANSWER)
        return FULL_LIST_MESSAGE if full else NO_OPTION
    if chosen.needs_reason and len(text.strip()) < EXCEPTION_MIN_CHARS:
        return REASON_TOO_SHORT
    if chosen.own and not text.strip():
        return OWN_ANSWER_EMPTY
    return ""


def save_answer(
    session: UnderstandSession, question: Question, option: str, text: str, pick: str = ""
) -> str:
    """Keep one answer per question (a new answer replaces the old one). Returns the problem, or
    "" when saved. An answered gap is also remembered for later rule checks (Q6). `pick` is the ID
    of the criterion to replace or merge with (G36 C8)."""
    problem = answer_problem(question, option, text)
    if problem:
        return problem
    kept = [a for a in session.question_answers if a.key != question.key]
    picked = pick if option in PICK_OPTIONS else ""
    new = QuestionAnswer(key=question.key, option=option, text=text.strip(), criterion=picked)
    session.question_answers = [*kept, new]
    helped = option == NEED_HELP  # help leaves the question open, so the gap is not answered
    new_gap = question.kind == GAP and question.case and question.case not in session.answered_gaps
    if new_gap and not helped:
        session.answered_gaps = [*session.answered_gaps, question.case]
    return ""


def answer_for(session: UnderstandSession, question: Question) -> QuestionAnswer | None:
    return next((a for a in session.question_answers if a.key == question.key), None)


def unanswered(session: UnderstandSession) -> list[Question]:
    return [
        q for q in open_questions(session)
        if answer_for(session, q) is None or asked_help(session, q)
    ]  # fmt: skip
