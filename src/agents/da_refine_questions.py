"""Fix G24 V6: the conflicts and gaps of a revision as question-card questions. Plain code, no AI.

Like the Understand and Approach cards, this only builds what the card draws. The card is
stateless: it always shows the first open question, and an answer is applied at once through the
same code the old numbered buttons used (`perform_rule_button`), so nothing new is saved.
"""

from dataclasses import replace
from datetime import UTC, datetime

from agents import da_refine_rules as rules
from agents.da_question_popup import (
    ADD_CRITERION,
    ASK_SENIOR,
    CONFLICT,
    NEED_HELP,
    NOT_NEEDED,
    OWN_ANSWER,
    REVISION_PREFIX,
    USE_WORDING,
    Option,
    Question,
    _gap_question,
    answer_problem,
    find_question,
)
from agents.da_refine_lanes import _load_state
from agents.da_rule_conflicts import LOGIC, TWO_RESULTS_LINE, is_either_or
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_refine import RefineError
from pydantic_classes.da_refine_models import RefineState

NOT_FOUND = "That question is not open any more."
HELP_LINE = "There is no extra help for this question here. Pick an answer, or type your own."
# The action each answer stands for (the keys of `da_refine_rules.ACTIONS`).
ACTION_OF = {
    USE_WORDING: "use",
    ASK_SENIOR: "ask",
    ADD_CRITERION: "add",
    NOT_NEEDED: "no",
    OWN_ANSWER: "own",
}


def _conflict(conflict) -> Question:
    options = [Option(ASK_SENIOR, needs_reason=True), Option(OWN_ANSWER, own=True)]
    text = f"{conflict.criterion} conflicts with rule {conflict.rule}: {conflict.why}"
    if conflict.rule == LOGIC:
        text = f"{conflict.criterion} may expect the wrong result: {conflict.why}"
    if conflict.fix.strip():
        open_ended = is_either_or(conflict.fix)  # no Recommended on an either/or wording
        options.insert(0, Option(USE_WORDING, recommended=not open_ended))
        text += f" {TWO_RESULTS_LINE}" if open_ended else ""
    key = f"{REVISION_PREFIX}{CONFLICT}:{conflict.criterion}:{conflict.rule}"
    return Question(key, CONFLICT, text, tuple(options), conflict.fix)


def revision_questions(state: RefineState | None) -> list[Question]:
    """The open conflicts, then the open gaps (the same order the button numbers had)."""
    if state is None:
        return []
    conflicts, gaps = rules.open_items(state)
    found = [_conflict(c) for c in conflicts]
    found += [replace(q := _gap_question(g), key=REVISION_PREFIX + q.key) for g in gaps]
    return [replace(q, options=(*q.options, Option(NEED_HELP, help=True))) for q in found]


def answer_revision_question(
    settings, request_id: str, base_revision: int, key: str, option: str, text: str, client=None
) -> None:
    """Apply the answer to the question the screen drew (found by its key, not its place)."""
    with open_db(settings.db_path) as conn:
        state = _load_state(conn, request_id, base_revision)
    questions = revision_questions(state)
    index = find_question(questions, key, 0) if questions else -1
    if index < 0:
        raise RefineError(NOT_FOUND)
    problem = answer_problem(questions[index], option, text)
    if problem:
        raise RefineError(problem)
    if option == NEED_HELP:  # not an answer: the question stays open, and he is told so
        now = datetime.now(UTC)
        rules._say_only(settings, request_id, base_revision, NEED_HELP, HELP_LINE, now)
        return
    rules.perform_rule_button(
        settings, request_id, base_revision, f"{rules.KEY_PREFIX}{ACTION_OF[option]}:{index + 1}",
        text, client,
    )
