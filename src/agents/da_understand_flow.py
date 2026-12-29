"""The Understand conversation (spec 3.2): the program that decides every step and status.

Like a 5250 interactive program whose state is kept in a work file between screens: each action
reads the session, checks it is still the revision the screen showed, calls the interpreter
with no database lock held (it can take seconds), and then saves everything in one
transaction: chat messages, the session, the request's status and the audit events (rule R6).
If anything fails, nothing is written.

The interpreter only suggests (rule R2). Questions, decisions, statuses and the confirmation
gate are all decided here.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from agents import da_understand_advice as advice
from agents import da_understand_rules as rules
from agents.da_advice_reword import new_wording
from agents.da_advisor_agent import AdvisorResult
from agents.da_current_user import acting_id
from agents.da_destructive import OPTIONS, pending_for
from agents.da_enhance_checks import (
    available_symbols,
    number_keep_items,
    parse_keep_lines,
    scope_problems,
)
from agents.da_enhance_flow import baseline_texts, maybe_offer_switch
from agents.da_escalation_flow import escalate as open_escalation
from agents.da_escalation_flow import request_triggers
from agents.da_escalation_triggers import (
    get_help,
    out_of_scope_understand,
    package_install,
    rule_exception,
)
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_purpose import (
    PURPOSE_CHOICES,
    PURPOSE_QUESTION,
    PURPOSE_REASON,
    needs_purpose_question,
    with_consumer,
)
from agents.da_question_popup import HELP_CHOICE, popup_questions
from agents.da_rule_check_agent import RuleCheckResult, run_rule_check
from agents.da_rule_conflicts import LIMIT_CASE, record_fingerprint, rulebook_text, same_case
from agents.da_safety_check import (
    DECISION_P5,
    DECISION_STOP,
    EVENT_CONTROL,
    EVENT_FAILED,
    EVENT_RELEASED,
    EVENT_STOP,
    WAITS_MESSAGE,
    SafetyVerdict,
    check_request,
    decide,
    decide_without_stop,
    senior_question,
    stop_line,
)
from agents.da_safety_gate import GateScan
from agents.da_safety_gate import scan as safety_scan
from agents.da_understand_agent import InterpretResult, get_understand_client, interpret
from agents.da_understand_assume import ASSUME_BASIS, AssumeError, ask_assumptions, criteria_for
from agents.da_understand_checks import (
    confirmation_gate_problems,
    developer_message_problem,
    is_never_assumed,
    refresh_scope_conflicts,
)
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from db_table_functions import db_tbl_da_requests
from db_table_functions.da_db import begin_write, open_db
from db_table_functions.db_tbl_da_audit import (
    ensure_audit_table,
    insert_audit_event,
    list_audit_events,
)
from db_table_functions.db_tbl_da_escalation import read_open_escalation, update_escalation
from db_table_functions.db_tbl_da_handoff import refuse_if_locked
from db_table_functions.db_tbl_da_requests import (
    get_rulebook_for_request,
    insert_request,
    read_request,
    update_request,
)
from db_table_functions.db_tbl_da_rulebook import RulebookError, ensure_rulebook_tables
from db_table_functions.db_tbl_da_understand import (
    STALE_MESSAGE,
    StaleRevisionError,
    UnderstandError,
    add_message,
    ensure_understand_tables,
    get_session,
    insert_confirmed_record,
    insert_session,
    list_messages,
    read_confirmed_record,
    read_messages,
    read_session,
    save_session,
)
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_escalation_models import ExceptionAsk
from pydantic_classes.da_models import (
    ALLOWED_MOVES,
    STATUS_CLARIFICATION,
    STATUS_CONFIRMED,
    STATUS_DECISION_REQUIRED,
    STATUS_ESCALATION,
    STATUS_READY,
    STATUS_STOPPED,
    Actor,
    Request,
    display_status,
)
from pydantic_classes.da_request_record_models import (
    QUESTION_COUNT,
    TEXT_LIMIT,
    AssumedCase,
    Assumption,
    Decision,
    InputMode,
    MustNotChange,
    PendingDecision,
    RequestRecord,
    Speaker,
    UnderstandSession,
    UnderstandView,
)
from pydantic_classes.da_rule_conflict_models import REQUEST_GAP_LIMIT, Gap, RuleConflict
from pydantic_classes.da_rulebook_models import DEFAULT_MAX_MATERIAL_DECISIONS

logger = get_logger(__name__)

NEW_REQUEST_TITLE = "New change request"
DECISION_BATCH_SIZE = 3  # B2 S7: open decisions are listed up to 3 per message

# The fixed question wording is app text; the interpreter only adds a hint (spec 3.2).
QUESTIONS: dict[int, str] = {
    1: "What needs to change, and why?",
    2: "What happens today? (you don't need to know the source files)",
    3: "What should happen after the change?",
    4: "What are the inputs, outputs, and important success or failure cases?",
}
OPENING_QUESTION = "The developer's first description of the change"
OPENING_LABEL = "The developer's opening statement:"
OPTIONAL_QUESTION = "Optional: constraints, exclusions, or references?"
CORRECTION_QUESTION = "What should change?"

HELP_OPTION = HELP_CHOICE
PROCEED_OPTION = "Proceed with this understanding"
CORRECT_OPTION = "Correct something"
# Two buttons. Typing in the open text box and pressing "Correct something" is the correction
# (Phase 6 fixes, section 2), so there is no Correct button.
CHECKPOINT_OPTIONS: tuple[str, ...] = (PROCEED_OPTION, HELP_OPTION)
CHECKPOINT_SEND_LABEL = CORRECT_OPTION
CHECKPOINT_PROMPT = "Type what should change, then press Correct something."
SKIP_TEXT = "Skip"

# The form (Phase 6 fixes, U1): the 4 mandatory questions in their wording, plus the optional box.
FORM_BOXES: tuple[tuple[int, str], ...] = tuple(QUESTIONS.items())
FORM_OPTIONAL_BOX = QUESTION_COUNT + 1
# Phase 9: the form of an enhance or fix request (spec section 6, step 2). Still 5 boxes. Box 1 is
# pre-filled by the today-draft; box 3 holds the must-NOT-change items, one per line.
ENHANCE_FORM_BOXES: tuple[tuple[int, str], ...] = (
    (1, "What does it do today?"),
    (2, "What should change?"),
    (3, "What must NOT change? (one item per line, or write Nothing special)"),
    (4, QUESTIONS[4]),
)
SCOPE_REQUIRED = "Tick at least one function that the change touches, then press Proceed."
FORM_QUESTION = (
    "The developer's opening statement and the answers to the 4 mandatory questions "
    "(and the optional notes)"
)
FORM_MESSAGE = (
    "Thanks. Please answer the 4 questions in the form below, then press Submit. "
    "The last box is optional."
)
FORM_STEP = "form"
BOX_EMPTY_MESSAGE = "Please answer this question."
CUSTOM_ANSWER_LIMIT = 300
CUSTOM_TOO_LONG = "Please keep your own answer under 300 characters, or choose a button."
DECISION_STEP = "decision"  # the interpreter script step used after a decision
DECISION_NOT_APPLIED = (
    "Your decision is saved. I couldn't update the summary from it; it will be picked up "
    "with your next answer."
)
QUESTION_4_HINT = (
    "Each case you name becomes an acceptance criterion, and every criterion gets tested."
)
HELP_PREFIX = "Help requested: "
SENIOR_PREFIX = "Needs a senior decision: "
CHECKPOINT_HELP_ITEM = HELP_PREFIX + "confirmation"

SENIOR_MESSAGE = "This change has many open decisions. Please get help from a senior."
# B2 S7c: the two buttons at the decision limit. (The checkpoint has its own "Proceed".)
NO_NEGATIVE_OPTION = "No negative scenario applies"  # B2 S8
EDIT_ASSUMPTION_PREFIX = "Edit assumption "  # B2 P34, then the number
OLDER_REQUEST_NOTE = "Rule check: not run (older request)"
FULL_LIST_GAPS = 2  # Fix G36 D1: gap questions in the one round with a full criteria list
GAPS_LEFT_OUT = "The criteria list is full, so I did not ask about: {cases}."  # Fix G36 D2
GAPS_OVER_LIMIT = (  # Fix G49 A5
    f"I asked {REQUEST_GAP_LIMIT} questions about missing cases, so I did not ask about: "
    "{cases}."
)
EXCEPTION_OFF_MESSAGE = "Exception requests are not routed to a senior at the moment."
EDIT_ASSUMPTION_NEEDS_TEXT = (
    "Type the new sentence in the box (one line, up to 300 characters), "
    "then press the Edit assumption button."
)
NO_NEGATIVE_LIMIT = 200
NO_NEGATIVE_NEEDS_REASON = (
    f"Type a one-line reason in the box (up to {NO_NEGATIVE_LIMIT} characters), "
    f"then press {NO_NEGATIVE_OPTION}."
)
NO_NEGATIVE_SUGGEST = (
    f"This change has no inputs, so a failure case may not apply. You can type why and press "
    f"{NO_NEGATIVE_OPTION}."
)
ASSUME_OPTION = "Proceed with these assumptions"
SEND_SENIOR_OPTION = "Send to my senior"
SENIOR_ONLY_MESSAGE = (
    "Some open decisions touch security, money or customer data. These are never assumed: "
    f"please choose {SEND_SENIOR_OPTION}."
)
OPTIONAL_MESSAGE = (
    f"{OPTIONAL_QUESTION}\nIf there is an existing feature to use as a reference, or something "
    "that must not change, tell me. Not sure? Press Skip."
)
CHECKPOINT_MESSAGE = (
    "Here is my understanding. Please check the summary, then choose how to continue."
)

# Which Summary fields the screen shows (W5). The AI still fills any field from any message; only
# the screen waits. The title is not listed: the header keeps updating as it does today.
ALWAYS_VISIBLE: tuple[str, ...] = ("assumptions", "decisions", "open_items")
REVEALED_BY_QUESTION: dict[int, tuple[str, ...]] = {
    1: ("objective", "reason"),
    2: ("current_behaviour",),
    3: ("expected_behaviour", "functional_flow", "in_scope"),
    4: ("inputs", "outputs", "acceptance_criteria", "out_of_scope"),
}
REVEALED_BY_OPTIONAL: tuple[str, ...] = ("constraints", "references")
# From the correction step on, the gate messages name fields, so every field must be visible.
SHOW_ALL_STEPS = ("correction", "checkpoint", "done")

# Which input the screen offers at each step.
_INPUT_MODES: dict[str, InputMode] = {
    "form": "form",
    "question": "text",
    "optional": "text",
    "correction": "text",
    "decision": "choices",
    "checkpoint": "choices",
    "senior": "waiting",
    "done": "done",
    "stopped": "stopped",
}


@dataclass
class _Turn:
    """One action's work inside its write transaction: what it reads and what it changes."""

    conn: sqlite3.Connection
    request: Request
    session: UnderstandSession
    now: datetime
    # What the screen showed before this action, to highlight what the action reveals (W5).
    visible_before: list[str]
    # False for a save that only parks the session (the decision's save 1): the real step, and
    # so the real reveal, comes with save 2.
    reveal: bool = True
    # How many AI clarifying questions this request may ask: the rulebook policy it is pinned to.
    max_decisions: int = DEFAULT_MAX_MATERIAL_DECISIONS

    def say(self, speaker: Speaker, text: str) -> None:
        add_message(self.conn, self.request.request_id, speaker, text, self.now)

    def audit(self, actor: Actor, event_type: str, details: dict | None = None) -> None:
        insert_audit_event(
            self.conn, self.request.request_id, actor, event_type, details, self.now
        )

    def move_to(self, status: str) -> None:
        """Move to a status through the 3.1 table, auditing every single move (rule R6).

        From DECISION_REQUIRED the only way on is back to CLARIFICATION_IN_PROGRESS, so a move
        to anywhere else goes through it first, as two audited moves.
        """
        if self.request.status == status:
            return
        path = [status]
        if status not in ALLOWED_MOVES[self.request.status]:
            path = [STATUS_CLARIFICATION, status]
        for next_status in path:
            old_status = self.request.status
            self.request = update_request(
                self.conn, self.request.request_id, now=self.now, status=next_status
            )
            self.audit("system", "status_changed", {"from": old_status, "to": next_status})


# --- the actions the screen calls ---


def create_understand_request(
    settings: Settings,
    first_message: str,
    developer_id: str | None = None,
    now: datetime | None = None,
) -> UnderstandView:
    """Start a request from the developer's first message and show the 4-box form.

    One save: the request (pinned to the active rulebook), the first message, the move to
    CLARIFICATION_IN_PROGRESS and the form. There is NO interpreter call here (Phase 6 fixes, U3):
    the one call before the first AI question happens when the form is submitted, so it sees the
    opening statement and all the answers together.
    """
    text = _accept_developer_text(first_message)
    now = now or datetime.now(UTC)
    developer_id = developer_id or acting_id(settings)
    with _write_transaction(settings.db_path) as conn:
        request = open_new_request(conn, developer_id, text, now)
    logger.info("Created Understand request %s", request.request_id)
    return get_understand_view(settings, request.request_id)


def open_new_request(
    conn,
    developer_id: str,
    first_message: str,
    now: datetime,
    title: str = NEW_REQUEST_TITLE,
    follows_request_id: str | None = None,
) -> Request:
    """The rows of a new request, inside the caller's write transaction: the request, its form
    session, the first message, the move to CLARIFICATION and the form message. A Handoff
    follow-up uses the same rows (and a title and a link), so its page opens like any new one."""
    request = insert_request(conn, title, developer_id, now, follows_request_id)
    record = RequestRecord(request_id=request.request_id, rulebook_version=request.rulebook_version)
    session = UnderstandSession(request_id=request.request_id, record=record, step=FORM_STEP)
    insert_session(conn, session, now)
    add_message(conn, request.request_id, "developer", first_message, now)
    insert_audit_event(
        conn,
        request.request_id,
        "developer",
        "request_created",
        {"rulebook_version": request.rulebook_version},
        now,
    )
    update_request(conn, request.request_id, now=now, status=STATUS_CLARIFICATION)
    insert_audit_event(
        conn,
        request.request_id,
        "system",
        "status_changed",
        {"from": request.status, "to": STATUS_CLARIFICATION},
        now,
    )
    add_message(conn, request.request_id, "assistant", FORM_MESSAGE, now)
    return request


class FormError(UnderstandError):
    """One or more boxes of the form failed their check. problems maps the box number (1 to 5) to
    the plain message shown under that box. Nothing was saved."""

    def __init__(self, problems: dict[int, str]):
        self.problems = problems
        super().__init__("\n".join(problems[number] for number in sorted(problems)))


def submit_form(
    settings: Settings,
    request_id: str,
    answers: list[str],
    base_revision: int,
    client: LLMClient | None = None,
    now: datetime | None = None,
) -> UnderstandView:
    """The 4-box form (Phase 6 fixes, U1 to U5, U8): boxes 1 to 4 are the mandatory questions,
    box 5 is the optional area and may stay empty.

    Every box is checked first; a failing box raises FormError and nothing is saved. Then ONE
    interpreter call (no lock held) sees the opening statement and all the answers together, and
    ONE write transaction saves the answers, the reply and the next step. If the interpreter
    fails, nothing is saved in the chat so the developer's text is not lost; the failure is
    still written to the audit trail.
    """
    now = now or datetime.now(UTC)
    session = _load_session(settings.db_path, request_id, base_revision)
    if session.step != FORM_STEP:
        raise UnderstandError(_wrong_step_message(session))
    answers = _check_form_boxes(answers)
    boxes = form_boxes(session.record.kind)
    # Phase 9: the must-NOT-change items are numbered by plain code before any AI call.
    keep_items = _numbered_keep_items(settings, session, answers) if boxes != FORM_BOXES else []
    text = _form_text(answers, boxes)
    # The interpreter sees the opening statement AND the answers together (U3).
    prompt_text = f"{OPENING_LABEL}\n{_opening_statement(settings, request_id)}\n\n{text}"
    # Fix G5 P2: the safety check runs before any criteria are written (no lock held here).
    safety, gate, verdict = _safety_result(
        settings, session, prompt_text, text, base_revision, now
    )
    if safety == DECISION_STOP:
        return get_understand_view(settings, request_id)
    result = _interpret(settings, session, FORM_STEP, FORM_QUESTION, prompt_text, client)
    if not result.ok:
        with _write_transaction(settings.db_path) as conn:
            insert_audit_event(
                conn,
                request_id,
                "system",
                "interpreter_failed",
                {"step": FORM_STEP, "provider": result.provider, "problems": result.problems},
                now,
            )
        raise UnderstandError(result.message)

    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", text)
        turn.audit("developer", "form_submitted", {"optional_used": bool(answers[-1])})
        _apply_result(turn, result, answered=tuple(number for number, _ in FORM_BOXES))
        if safety == DECISION_P5:
            _require_destructive_items(turn)
        if gate.asks:
            _require_senior_answer(turn, gate, verdict)
        if boxes != FORM_BOXES:
            _apply_enhance_boxes(turn, answers[0], keep_items)
        turn.session.optional_done = True
        _advance(turn)
    # Phase 9 (D-N): if the description names a program that already exists, offer to switch to
    # Enhance or fix. Plain code only; it never changes the form's result.
    maybe_offer_switch(settings, request_id, now=now)
    return get_understand_view(settings, request_id)


def _safety_result(
    settings: Settings,
    session: UnderstandSession,
    checked_text: str,
    form_text: str,
    base_revision: int,
    now: datetime,
) -> tuple[str, GateScan, SafetyVerdict]:
    """Run the word check and the AI check and return the decision (stop, needs_p5, needs_senior
    or go) with what both found. On a stop, save the chat line, the audit event and the STOPPED
    status first. A request Admin has released is never stopped again, but destructive work still
    goes through the P5 items, and a control or a leak still needs a senior (G40 B8).

    When the AI gave no answer and the words alone do not stop the request, the request waits
    (G40 B6): UnderstandError, and nothing is saved but one audit event."""
    request_id = session.request_id
    events = list_audit_events(settings.db_path, request_id)
    released = any(event.event_type == EVENT_RELEASED for event in events)
    gate = safety_scan(checked_text)
    verdict = check_request(settings, checked_text)
    decision = decide(gate, verdict)
    if verdict.ai_failed and (released or decision != DECISION_STOP):
        details = {"kind": gate.kind, "words": list(gate.words)}
        with _write_transaction(settings.db_path) as conn:
            insert_audit_event(conn, request_id, "system", EVENT_FAILED, details, now)
        raise UnderstandError(f"{WAITS_MESSAGE} {verdict.problem}".strip())
    if released and decision == DECISION_STOP:
        decision = decide_without_stop(gate, verdict)
    if decision != DECISION_STOP:
        return decision, gate, verdict
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        previous = {"previous_status": turn.request.status, "previous_step": turn.session.step}
        turn.say("developer", form_text)
        turn.say("assistant", stop_line(gate))
        # Only words and the AI's one-line reason are saved, never the request text again.
        turn.audit(
            "system",
            EVENT_STOP,
            {
                "kind": gate.kind,
                "words": list(gate.words),
                "ai_verdict": verdict.verdict,
                "ai_reason": verdict.reason,
                "ai_failed": verdict.ai_failed,
                **previous,
            },
        )
        turn.move_to(STATUS_STOPPED)
        turn.session.step = "stopped"
    return DECISION_STOP, gate, verdict


def _require_destructive_items(turn: _Turn) -> None:
    """P5: mark the record destructive (the review zone follows) and send every missing item to a
    senior as an open decision. Nothing is assumed."""
    session = turn.session
    session.record = session.record.model_copy(update={"destructive": True})
    added = _ask_a_senior(session, pending_for(session.record))
    turn.audit("system", "safety_destructive", {"missing": added})


def _require_senior_answer(turn: _Turn, gate: GateScan, verdict: SafetyVerdict) -> None:
    """G40 B5: the request weakens a control or sends data out, so a senior answers one question.
    The audit keeps the kinds, the matched words and the AI's reason, never the request text (B7).
    """
    question = PendingDecision(question=senior_question(gate.asks), options=OPTIONS)
    _ask_a_senior(turn.session, [question])
    details = {"kinds": list(gate.asks), "words": list(gate.words)}
    details |= {"ai_verdict": verdict.verdict, "ai_reason": verdict.reason}
    turn.audit("system", EVENT_CONTROL, details)


def _ask_a_senior(session: UnderstandSession, questions: list[PendingDecision]) -> int:
    """Add each question that is not waiting yet as an open item only a senior may answer. Returns
    how many were added."""
    asked = [pending.question for pending in session.aside_decisions]
    new = [pending for pending in questions if pending.question not in asked]
    if new:
        items = [SENIOR_PREFIX + pending.question for pending in new]
        session.record = session.record.model_copy(
            update={"open_items": [*session.record.open_items, *items]}
        )
        session.aside_decisions.extend(new)
        session.needs_senior = True
    return len(new)


def _opening_statement(settings: Settings, request_id: str) -> str:
    """The developer's first message on this request."""
    for message in list_messages(settings.db_path, request_id):
        if message.speaker == "developer":
            return message.text
    return ""


def _check_form_boxes(answers: list[str]) -> list[str]:
    """Trim the 5 boxes and check each one with the same checks as any message (R8, R9)."""
    if len(answers) != FORM_OPTIONAL_BOX:
        raise UnderstandError("The form has 5 boxes. Please reload the page.")
    cleaned = [(answer or "").strip() for answer in answers]
    problems: dict[int, str] = {}
    for number, text in enumerate(cleaned, start=1):
        if not text:
            if number != FORM_OPTIONAL_BOX:
                problems[number] = BOX_EMPTY_MESSAGE
            continue
        problem = developer_message_problem(text)
        if problem:
            problems[number] = problem
    if problems:
        raise FormError(problems)
    return cleaned


def form_boxes(kind: str) -> tuple[tuple[int, str], ...]:
    """The four titled boxes of the form for a request kind (the optional box is always last)."""
    return FORM_BOXES if kind == "new" else ENHANCE_FORM_BOXES


def _numbered_keep_items(
    settings: Settings, session: UnderstandSession, answers: list[str]
) -> list[MustNotChange]:
    """Check box 1 and box 3 of an enhance form and number its NC items (never reusing an ID).
    Raises FormError with the plain message under the box; nothing is saved."""
    record = session.record
    policy = get_rulebook_for_request(settings.db_path, record.request_id).rulebook.policy
    lines, problems = parse_keep_lines(answers[2], policy)
    if len(answers[0]) > TEXT_LIMIT:
        raise FormError({1: f"Please keep this under {TEXT_LIMIT} characters."})
    if problems:
        raise FormError({3: problems[0]})
    try:
        return number_keep_items(lines, record.must_not_change, [record])
    except ValidationError as error:
        raise FormError({3: "Please keep each item to one short line."}) from error


def _apply_enhance_boxes(turn: _Turn, today: str, keep_items: list[MustNotChange]) -> None:
    """Plain code sets what the AI may not: the today text and the NC items."""
    record = turn.session.record.model_copy(
        update={"today": today, "must_not_change": keep_items}
    )
    turn.session.record = record
    turn.session.last_changed_fields = [
        *turn.session.last_changed_fields, "today", "must_not_change"
    ]


def set_functions_in_scope(
    settings: Settings,
    request_id: str,
    chosen: list[str],
    base_revision: int,
    now: datetime | None = None,
) -> UnderstandView:
    """The checkpoint tick list (D-D). Plain code refuses symbols that are not in the chosen
    programs, and an empty list. Saved in the record; confirm uses it."""
    now = now or datetime.now(UTC)
    texts = baseline_texts(settings, request_id)
    available = [name for path, text in texts.items() for name in available_symbols(path, text)]
    problems = scope_problems(chosen, available)
    if problems:
        raise UnderstandError("\n".join(problems))
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if turn.session.record.kind == "new" or turn.session.step == "done":
            raise UnderstandError("The functions in scope cannot be set on this request.")
        turn.session.record = turn.session.record.model_copy(
            update={"functions_in_scope": list(dict.fromkeys(chosen))}
        )
        turn.session.last_changed_fields = ["functions_in_scope"]
        turn.audit("developer", "functions_in_scope_set", {"functions": chosen})
    return get_understand_view(settings, request_id)


def _form_text(answers: list[str], boxes: tuple[tuple[int, str], ...] = FORM_BOXES) -> str:
    """The answers as one readable message: each question's wording, then the developer's text."""
    sections = [f"{number}. {title}\n{answers[number - 1]}" for number, title in boxes]
    if answers[-1]:
        sections.append(f"{OPTIONAL_QUESTION}\n{answers[-1]}")
    return "\n\n".join(sections)


def submit_answer(
    settings: Settings,
    request_id: str,
    text: str,
    base_revision: int,
    client: LLMClient | None = None,
    now: datetime | None = None,
) -> UnderstandView:
    """The developer's answer to a question, the optional area, or a correction."""
    text = _accept_developer_text(text)
    now = now or datetime.now(UTC)
    # Refuse early, before the slow interpreter call. Checked again when saving.
    session = _load_session(settings.db_path, request_id, base_revision)
    if session.step == "decision":
        # "Other, type here" (W3): a typed answer is a decision like a button.
        return _submit_custom_decision(settings, session, text, base_revision, client, now)
    _require_text_step(session)
    step_name, question = _interpreter_step(session)
    result = _interpret(
        settings, _without_checkpoint_help(session), step_name, question, text, client
    )

    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", text)
        turn.audit("developer", "question_answered", {"step": step_name})
        if result.ok:
            if session.step == "checkpoint":
                # Typing at the checkpoint is "Correct something": the same as the old two
                # clicks. A failed AI call leaves the request at the checkpoint untouched.
                _start_correction(turn)
            answered = (session.current_question,) if session.step == "question" else ()
            _apply_result(turn, result, answered)
            if session.step == "optional":
                turn.session.optional_done = True
            _advance(turn)
        else:
            # The record does not change; both messages stay in the chat (Gian, 25 Oct 2026).
            turn.say("assistant", result.message)
            _audit_failure(turn, step_name, result)
            turn.session.last_changed_fields = []
    return get_understand_view(settings, request_id)


def choose_option(
    settings: Settings,
    request_id: str,
    option: str,
    base_revision: int,
    now: datetime | None = None,
    client: LLMClient | None = None,
) -> UnderstandView:
    """The developer picks a choice: a material decision, or one of the 3 checkpoint choices."""
    now = now or datetime.now(UTC)
    session = _load_session(settings.db_path, request_id, base_revision)
    if session.step == "decision":
        return _decide(settings, request_id, option, False, base_revision, now, client)
    if session.step == "senior" and option == ASSUME_OPTION:
        return _assume(settings, session, base_revision, now, client)
    if option.startswith(rules.ASK_EXCEPTION_PREFIX):  # the reason lives in the box
        raise UnderstandError(rules.EXCEPTION_NEEDS_REASON)
    if option.startswith(rules.NOT_NEEDED_PREFIX):
        raise UnderstandError(rules.NOT_NEEDED_NEEDS_REASON)
    if option in rules.undo_buttons(session):
        return _undo_reword(settings, session, option, base_revision, now)
    if session.step == "correction" and option in advice.keep_buttons(session):
        raise UnderstandError(advice.KEEP_NEEDS_REASON)  # the reason lives in the box
    if session.step == "correction" and option in advice.switch_buttons(session):
        return _switch_advice(settings, session, option, base_revision, now, client)
    if session.step == "correction" and option in advice.buttons(session):
        return _advice_button(settings, session, option, base_revision, now, client)
    if session.step == "correction" and option in rules.buttons(session):
        return _rule_button(settings, session, option, base_revision, now, client)
    # Fix G10 A8: Proceed asks the design advisor first (one call per round, no lock held), and
    # the rule check waits while advice is open. Fix G9 U2: then it reads the rules.
    checked, advised = None, None
    on_proceed = session.step == "checkpoint" and option == PROCEED_OPTION
    if on_proceed and not needs_purpose_question(with_consumer(session.record)):
        if not advice.is_fresh(session):
            advised = advice.check(settings, session, client)
    # A check that already read this exact text is not asked again (one AI call per round).
    fresh = session.rule_check_state == "ok" and session.rule_check_for == record_fingerprint(
        session.record
    )
    if on_proceed and not fresh and not advice.blocks(session, advised and advised[0]):
        checked = _check_rules(settings, session, client)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if advised is not None:
            _store_advice(turn, *advised)
        reworded = len(turn.session.auto_rewords)
        if checked is not None:
            _store_rule_check(turn, *checked)
        if len(turn.session.auto_rewords) > reworded:
            # G13 L7: stop at the checkpoint so he can read the new wording and Undo it
            _run_gate(turn)
        elif turn.session.step == "checkpoint":
            _choose_checkpoint(turn, option)
        elif turn.session.step == "senior":
            _choose_at_limit(turn, option)
        else:
            raise UnderstandError(_wrong_step_message(turn.session))
    return get_understand_view(settings, request_id)


def skip_optional(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> UnderstandView:
    """Skip the optional area (constraints, exclusions, references) and go to the checkpoint."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if turn.session.step != "optional":
            raise UnderstandError(_wrong_step_message(turn.session))
        turn.say("developer", SKIP_TEXT)
        turn.audit("developer", "optional_skipped")
        turn.session.optional_done = True
        turn.session.last_changed_fields = []
        _advance(turn)
    return get_understand_view(settings, request_id)


def confirm_request(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> UnderstandView:
    """Confirm the record as version 1: the same as choosing "Proceed with this understanding"."""
    return choose_option(settings, request_id, PROCEED_OPTION, base_revision, now)


def get_understand_view(settings: Settings, request_id: str) -> UnderstandView:
    """Everything the screen needs to show one request.

    Read on one connection, in one read transaction, so the status, session and chat always
    match each other even if another window saves at the same moment.
    """
    with open_db(settings.db_path) as conn:
        ensure_understand_tables(conn)
        conn.execute("BEGIN")
        request = read_request(conn, request_id)
        session = read_session(conn, request_id)
        if request is None or session is None:
            raise UnderstandError(f"Request {request_id} does not exist.")
        messages = read_messages(conn, request_id)
        record = session.record
        if session.step == "done":
            record = read_confirmed_record(conn, request_id, request.version) or record
        older = session.step == "done" and not _rule_check_ran(conn, request_id)
        note = OLDER_REQUEST_NOTE if older else ""
        question = _dropped_case_question(conn, request_id)
        note = f"{note}\n{question}".strip() if question else note
    return UnderstandView(
        request=request,
        record=record,
        messages=messages,
        status_label=display_status(request.status),
        progress_text=_progress_text(request, session),
        answered_count=len(record.answered_questions),
        input_mode=_INPUT_MODES[session.step],
        prompt=_prompt_for(session),
        choices=_choices_for(session),
        can_skip=session.step == "optional",
        changed_fields=session.last_changed_fields,
        visible_fields=visible_fields(session),
        custom_choice_allowed=session.step == "decision",
        send_label=CHECKPOINT_SEND_LABEL if session.step == "checkpoint" else "Send",
        text_prompt=CHECKPOINT_PROMPT if session.step == "checkpoint" else "",
        revision=session.revision,
        demo_mode=settings.llm_provider == "fake",
        rule_check_note=note,
        open_questions=_open_question_count(session),
        popup_open=session.popup_open and _open_question_count(session) > 0,
    )


def _open_question_count(session: UnderstandSession) -> int:
    """G12 Q4 and F1: the popup asks at the correction and decision steps."""
    return len(popup_questions(session))


def _dropped_case_question(conn: sqlite3.Connection, request_id: str) -> str:
    """Fix G9 T3: a test case dropped for expecting text the requirement lacks becomes a question
    on the Summary tab ('' when none was dropped)."""
    try:
        rows = conn.execute(
            "SELECT details FROM da_audit_events WHERE request_id = ? "
            "AND event_type = 'test_case_dropped' ORDER BY event_id",
            (request_id,),
        ).fetchall()
    except sqlite3.OperationalError:  # no audit table yet
        return ""
    names = sorted({name for row in rows for name in json.loads(row[0]).get("cases", [])})
    if not names:
        return ""
    return (
        "Open question: the requirement does not say what these tests should expect, so they "
        f"were not written: {', '.join(names)}. Add the exact result to the requirement."
    )


def _rule_check_ran(conn: sqlite3.Connection, request_id: str) -> bool:
    """The audit trail holds a `rule_check` line once the check ran (Understand or v2+)."""
    try:
        found = conn.execute(
            "SELECT 1 FROM da_audit_events WHERE request_id = ? AND event_type = 'rule_check'",
            (request_id,),
        ).fetchone()
    except sqlite3.OperationalError:  # no audit table yet: nothing ever ran
        return False
    return found is not None


def list_my_requests(settings: Settings, developer_id: str | None = None) -> list[Request]:
    """The developer's requests, newest first, for "My recent requests"."""
    developer_id = developer_id or acting_id(settings)
    return db_tbl_da_requests.list_my_requests(settings.db_path, developer_id)


# --- the interpreter call (no database lock held) ---


def _interpret(
    settings: Settings,
    session: UnderstandSession,
    step_name: str,
    question: str,
    answer: str,
    client: LLMClient | None,
) -> InterpretResult:
    request_id = session.request_id
    developer_text = "\n".join(
        message.text
        for message in list_messages(settings.db_path, request_id)
        if message.speaker == "developer"
    )
    # The pinned version, never the active one, so the request keeps its house rules (R10).
    pinned = get_rulebook_for_request(settings.db_path, request_id)
    try:
        client = client or get_understand_client(settings, step_name)
        return interpret(
            client,
            question,
            answer,
            session.record,
            pinned.rulebook.charter,
            pinned.version_number,
            f"{developer_text}\n{answer}",
            # Told what is already decided or waiting, so only NEW questions come back (U5).
            decided=[decision.question for decision in session.record.decisions],
            queued=[pending.question for pending in session.pending_decisions],
            rules_text=rulebook_text(pinned.rulebook),
        )
    except (ConfigError, LLMClientError) as error:
        # Shown in the chat as a plain message: e.g. onprem "not configured yet".
        return InterpretResult(
            record=None,
            reply=None,
            provider=settings.llm_provider,
            model="",
            attempts=0,
            problems=[str(error)],
            message=str(error),
        )


def _interpreter_step(session: UnderstandSession) -> tuple[str, str]:
    """The script step name and the question text for the step the developer is answering."""
    if session.step == "question":
        number = session.current_question
        return f"question_{number}", QUESTIONS[number]
    if session.step == "optional":
        return "optional", OPTIONAL_QUESTION
    return "correction", CORRECTION_QUESTION


# --- applying a reply ---


def _apply_result(turn: _Turn, result: InterpretResult, answered: tuple[int, ...] = ()) -> None:
    """Use a checked reply: new record, assumptions, decisions to ask, and changed fields."""
    session = turn.session
    old = session.record
    record = refresh_scope_conflicts(result.record)
    if answered:
        answered_questions = sorted(set(old.answered_questions) | set(answered))
        record = record.model_copy(update={"answered_questions": answered_questions})

    turn.audit(
        "llm",
        "interpreter_reply",
        {"provider": result.provider, "model": result.model, "attempts": result.attempts},
    )
    for assumption in record.assumptions:
        if assumption not in old.assumptions:
            turn.audit("system", "assumption_added", assumption.model_dump())

    record = _queue_material_decisions(session, record, result, turn.max_decisions)
    session.record = record
    session.next_hint = result.reply.hint
    session.last_changed_fields = _changed_fields(old, record)
    if record.title and record.title != turn.request.title:
        turn.request = update_request(
            turn.conn, turn.request.request_id, now=turn.now, title=record.title
        )


def _queue_material_decisions(
    session: UnderstandSession, record: RequestRecord, result: InterpretResult, limit: int
) -> RequestRecord:
    """Queue material ambiguities to ask one at a time (rule R3). After `limit` on one request
    (the rulebook policy, default 8), the rest become open items and a senior is needed (3.5)."""
    already = {decision.question for decision in record.decisions}
    already |= {pending.question for pending in session.pending_decisions}
    open_items = list(record.open_items)
    for ambiguity in result.reply.ambiguities:
        if not ambiguity.material or ambiguity.text in already:
            continue
        already.add(ambiguity.text)
        if session.material_decisions_asked < limit:
            session.pending_decisions.append(
                PendingDecision(question=ambiguity.text, options=ambiguity.options)
            )
            session.material_decisions_asked += 1
        else:
            open_items.append(SENIOR_PREFIX + ambiguity.text)
            session.aside_decisions.append(
                PendingDecision(question=ambiguity.text, options=ambiguity.options)
            )
            session.needs_senior = True
    return record.model_copy(update={"open_items": open_items})


def _changed_fields(old: RequestRecord, new: RequestRecord) -> list[str]:
    return [name for name in RequestRecord.model_fields if getattr(old, name) != getattr(new, name)]


def _audit_failure(turn: _Turn, step_name: str, result: InterpretResult) -> None:
    turn.audit(
        "system",
        "interpreter_failed",
        {"step": step_name, "provider": result.provider, "problems": result.problems},
    )


# --- what comes next ---


def _advance(turn: _Turn) -> None:
    """Decide the next step after an action and say it in the chat.

    Order: waiting decisions, then the senior stop, then the next unanswered question, then
    the optional area, then the confirmation gate.
    """
    session = turn.session
    record = session.record
    unanswered = [n for n in range(1, QUESTION_COUNT + 1) if n not in record.answered_questions]
    if session.pending_decisions:
        _ask_decision(turn)
    elif session.needs_senior:
        # The only place that says it, and only when the step changes (W4).
        if session.step != "senior":
            turn.say("assistant", SENIOR_MESSAGE)
        session.step = "senior"
        turn.move_to(STATUS_DECISION_REQUIRED)
    elif unanswered:
        session.step = "question"
        session.current_question = unanswered[0]
        turn.move_to(STATUS_CLARIFICATION)
        turn.say("assistant", _question_message(session))
    elif not session.optional_done:
        session.step = "optional"
        session.next_hint = ""
        turn.move_to(STATUS_CLARIFICATION)
        turn.say("assistant", OPTIONAL_MESSAGE)
    else:
        _run_gate(turn)


def _ask_decision(turn: _Turn) -> None:
    session = turn.session
    pending = session.pending_decisions[0]
    session.step = "decision"
    # G12 F1: the decisions are asked in the popup, from the first question, with no old answers.
    session.question_answers, session.popup_index, session.popup_error = [], 0, ""
    session.popup_open = True
    turn.move_to(STATUS_DECISION_REQUIRED)
    if session.decisions_announced > 0:
        # B2 S7: the batch was already listed; only name the one he answers now.
        turn.say("assistant", f"Next decision: {pending.question}")
        return
    batch = session.pending_decisions[:DECISION_BATCH_SIZE]
    session.decisions_announced = len(batch)
    for item in batch:
        turn.audit("system", "decision_asked", {"question": item.question})
    if len(batch) == 1:
        text = f"One decision needed: {pending.question}\n"
    else:
        listed = "\n".join(f"{number}. {item.question}" for number, item in enumerate(batch, 1))
        text = f"{len(batch)} decisions needed. I will ask them one at a time:\n{listed}\n"
    turn.say(
        "assistant",
        text + "This changes what gets built, so I won't assume it. Please choose below.",
    )


def _check_rules(
    settings: Settings, session: UnderstandSession, client: LLMClient | None
) -> tuple[RuleCheckResult, str]:
    """One rule check of the record as it is now, and the fingerprint of the text it read. A gap on
    "I need help" stays in the result until it is answered, whatever the AI finds (Fix G49 A4)."""
    rulebook = get_rulebook_for_request(settings.db_path, session.request_id).rulebook
    result = run_rule_check(
        settings, session.record, rulebook, client, tuple(session.answered_gaps)
    )
    waiting = session.helped_gaps if result.ran else []
    new = [g for g in result.gaps if not same_case(g.case, [w.case for w in waiting])]
    return replace(result, gaps=[*waiting, *new]), record_fingerprint(session.record)


def _store_rule_check(turn: _Turn, result: RuleCheckResult, fingerprint: str) -> None:
    session = turn.session
    conflicts = result.conflicts
    if result.ran:
        record, conflicts, applied = rules.apply_rewords(session.record, conflicts)
        if applied:  # G13 L7: the check read the old wording, so it now counts as reading this one
            session.record = record
            session.auto_rewords = [*session.auto_rewords, *applied]
            session.last_changed_fields = ["acceptance_criteria"]
            fingerprint = record_fingerprint(record)
        for item in applied:
            new = item.conflict.fix.strip()
            turn.say(
                "assistant",
                f"I reworded {item.criterion} to follow {item.conflict.rule}: {new} "
                f"(press \"{rules.UNDO_REWORD_PREFIX}{item.criterion}\" to put the old text back)",
            )
            turn.audit(
                "system", "auto_reword", {"criterion": item.criterion, "rule": item.conflict.rule}
            )
    session.rule_conflicts = conflicts
    if result.ran:  # a failed check keeps the old notes
        notes = rules.rule_note_lines(rules.without_excepted(session.record, conflicts))
        session.record = session.record.model_copy(update={"rule_notes": notes})
    session.gaps = _gaps_to_ask(turn, result.gaps) if result.ran else []
    session.rule_check_state = "ok" if result.ran else "failed"
    session.rule_check_for = fingerprint
    # Counts only: never the AI's words (they stay in the rejected-reply log).
    turn.audit(
        "system",
        "rule_check",
        {"ran": result.ran, "conflicts": len(result.conflicts), "gaps": len(result.gaps)},
    )


def _gaps_to_ask(turn: _Turn, gaps: list[Gap]) -> list[Gap]:
    """Fix G49 Part A: at most REQUEST_GAP_LIMIT gap questions for one request. The limit question
    comes on top, and a gap that waits for the senior keeps its place. Fix G36 Part D: with a full
    criteria list, also one round of at most FULL_LIST_GAPS questions. The chat names the cases
    that are left out, and they do not block Confirm."""
    session = turn.session
    limit = [g for g in gaps if g.case == LIMIT_CASE]
    waiting = [g for g in gaps if g in session.helped_gaps]
    new = [g for g in gaps if g not in limit and g not in waiting]
    answered = sum(case != LIMIT_CASE for case in session.answered_gaps)
    places, line = REQUEST_GAP_LIMIT - answered, GAPS_OVER_LIMIT
    if rules.criteria_full(session.record):
        line = GAPS_LEFT_OUT
        places = 0 if session.full_gap_round_done else min(places, FULL_LIST_GAPS)
    else:
        session.full_gap_round_done = False  # D3: room again, so gaps are asked as normal
    places = max(places - len(waiting), 0)
    asked = [*limit, *waiting, *new[:places]]
    # A round with a full list has a check after it: that one names what is left (G36 D2).
    in_round = line == GAPS_LEFT_OUT and not session.full_gap_round_done and asked
    if not in_round:
        _name_left_out(turn, line, [g.case for g in new[places:]])
    return asked


def _name_left_out(turn: _Turn, line: str, cases: list[str]) -> None:
    """Fix G49 A5: one chat line for the cases that are not asked. A case is named only once."""
    named = turn.session.named_gaps
    cases = [case for case in cases if not same_case(case, named)]
    if cases:
        turn.say("assistant", line.format(cases=", ".join(cases)))
        turn.session.named_gaps = [*named, *cases]


def _store_advice(turn: _Turn, result: AdvisorResult, fingerprint: str) -> None:
    session = turn.session
    session.record = with_consumer(session.record)  # the text the advisor read
    session.advice_open = result.advice
    session.advice_state = "ok" if result.ran else "failed"
    session.advice_for = fingerprint
    seen = {(i.about, i.asked, i.suggest) for i in result.advice}
    before = {(i.about, i.asked, i.suggest) for i in session.record.advice_items}
    for item in result.advice:  # A7: each new piece of advice, once
        if (item.about, item.asked, item.suggest) not in before:
            _advice_audit(turn, "advice_given", item, "system")
    kept =[i for i in session.record.advice_items if (i.about, i.asked, i.suggest) not in seen]
    session.record = session.record.model_copy(update={"advice_items": [*kept, *result.advice]})
    # Counts only: never the AI's words (they stay in the rejected-reply log).
    turn.audit("system", "advice_check", {"ran": result.ran, "advice": len(result.advice)})


def _advice_button(
    settings: Settings,
    session: UnderstandSession,
    option: str,
    base_revision: int,
    now: datetime,
    client: LLMClient | None,
) -> UnderstandView:
    """After a failed advice check: try again, or skip (audited; advice never blocks for good)."""
    again = option == advice.TRY_AGAIN_ADVICE
    advised = advice.check(settings, session, client) if again else None
    with _turn(settings.db_path, session.request_id, base_revision, now) as turn:
        turn.say("developer", option)
        if advised is not None:
            _store_advice(turn, *advised)
        else:
            turn.session.advice_state = "ok"
            turn.session.advice_open = []
            turn.session.advice_for = advice.advice_fingerprint(turn.session.record)
            turn.audit("developer", "advice_skipped")
        _run_gate(turn)
    return get_understand_view(settings, session.request_id)


def _advice_audit(turn: _Turn, event: str, item: AdviceItem, actor: Actor = "developer") -> None:
    # Short labels only: never why, trade-off or the keep reason (A7). They stay on the record.
    details = {"about": item.about, "rule": item.rule, "asked": item.asked,
               "suggest": item.suggest, "output_consumer": item.consumer}  # fmt: skip
    turn.audit(actor, event, details)


def _switch_advice(
    settings: Settings,
    session: UnderstandSession,
    option: str,
    base_revision: int,
    now: datetime,
    client: LLMClient | None,
) -> UnderstandView:
    """Switch (A6): one AI call rewords the sentence, then the G9 rule check runs again. A failed
    call changes nothing and keeps the advice open."""
    item = advice.item_for(session, option, advice.SWITCH_PREFIX)
    wording = new_wording(settings, session.record, item, client) if item else ""
    record, field = session.record, ""
    if wording:
        conflict = RuleConflict(item.about, "", "", wording)
        record, field = rules.with_wording(session.record, conflict)
        note = advice.note_line(record, item, "switched")
        record = record.model_copy(update={"advice_notes": [*record.advice_notes, note]})
    checked = None
    if wording:
        checked = _check_rules(settings, session.model_copy(update={"record": record}), client)
    with _turn(settings.db_path, session.request_id, base_revision, now) as turn:
        turn.say("developer", option)
        if checked is None:
            shown = (item.suggest, item.about) if item else ("that wording", "the text")
            turn.say("assistant", advice.SWITCH_FAILED.format(suggest=shown[0], about=shown[1]))
        else:
            turn.session.record = record
            turn.session.last_changed_fields = [field]
            _advice_audit(turn, "advice_switched", item)
            _store_rule_check(turn, *checked)
            _run_gate(turn)
    return get_understand_view(settings, session.request_id)


def keep_advice(
    settings: Settings,
    request_id: str,
    option: str,
    reason: str,
    base_revision: int,
    now: datetime | None = None,
) -> UnderstandView:
    """Keep (A6): the developer keeps what they asked for, with a reason of 10+ characters."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        session = turn.session
        item = advice.item_for(session, option, advice.KEEP_PREFIX)
        if session.step != "correction" or item is None:
            raise UnderstandError(_not_a_choice_message(option, _choices_for(session)))
        text = " ".join((reason or "").split())
        if len(text) < advice.KEEP_MIN_CHARS:
            raise UnderstandError(advice.KEEP_NEEDS_REASON)
        text = _accept_developer_text(text)[:500]
        turn.say("developer", f"{option}: {text}")
        note = advice.note_line(session.record, item, "kept", text)
        notes = [*session.record.advice_notes, note]
        session.record = session.record.model_copy(update={"advice_notes": notes})
        session.advice_open = [i for i in session.advice_open if i is not item]
        session.last_changed_fields = []
        _advice_audit(turn, "advice_kept", item)
        _run_gate(turn)
    return get_understand_view(settings, request_id)


def is_keep_button(settings: Settings, request_id: str, option: str, revision: int) -> bool:
    """True when this option is a Keep button of the open advice (it needs the box text)."""
    session = _load_session(settings.db_path, request_id, revision)
    return session.step == "correction" and option in advice.keep_buttons(session)


def _undo_reword(
    settings: Settings, session: UnderstandSession, option: str, base_revision: int, now: datetime
) -> UnderstandView:
    """G13 L7: put the old text back; the conflict is a normal question again."""
    restored = rules.undo_reword(session, option)
    with _turn(settings.db_path, session.request_id, base_revision, now) as turn:
        turn.say("developer", option)
        if restored is not None:
            turn.session.record = restored.record
            turn.session.auto_rewords = restored.auto_rewords
            turn.session.rule_conflicts = restored.rule_conflicts
            turn.session.rule_check_state = restored.rule_check_state
            turn.session.rule_check_for = restored.rule_check_for
            turn.session.last_changed_fields = ["acceptance_criteria"]
            turn.audit("developer", "auto_reword_undone", {"criterion": option.rsplit(" ", 1)[-1]})
            turn.session.step = "correction"  # the gate below lists the conflict again
            _run_gate(turn)
    return get_understand_view(settings, session.request_id)


def _rule_button(
    settings: Settings,
    session: UnderstandSession,
    option: str,
    base_revision: int,
    now: datetime,
    client: LLMClient | None,
) -> UnderstandView:
    """A rule-conflict button at the correction step (U5): use the wording, change it yourself,
    or try the check again. Wording and Try again run the check again, then the gate."""
    request_id = session.request_id
    record, field, checked = session.record, "", None
    conflict = rules.conflict_for(session, option, rules.USE_WORDING_PREFIX)
    gap = rules.gap_for(session, option, rules.ADD_CRITERION_PREFIX)
    try:
        if conflict is not None:
            record, field = rules.with_wording(session.record, conflict)
        elif gap is not None:  # F1c: the suggested criterion becomes the next AC-n
            record, field = rules.with_gap_criterion(session.record, gap), "acceptance_criteria"
    except ValueError as error:
        raise UnderstandError(str(error)) from error
    if conflict is not None or gap is not None or option == rules.TRY_AGAIN_OPTION:
        after = session.model_copy(update={"record": record})
        if gap is not None:
            rules.remember_gap(after, gap.case)
        checked = _check_rules(settings, after, client)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", option)
        if conflict is not None:
            turn.session.record = record
            turn.session.last_changed_fields = [field]
            turn.audit("developer", "rule_wording_used", {"rule": conflict.rule})
        if gap is not None:
            rules.remember_gap(turn.session, gap.case)
            turn.session.record = record
            turn.session.last_changed_fields = [field]
            number = option.removeprefix(rules.ADD_CRITERION_PREFIX)  # not the AI's words
            turn.audit("developer", "gap_criterion_added", {"gap": number})
        if checked is None:  # Change it myself: the box is already open
            turn.say("assistant", rules.CHANGE_MYSELF_MESSAGE)
        else:
            _store_rule_check(turn, *checked)
            _run_gate(turn)
    return get_understand_view(settings, request_id)


def _ask_purpose(turn: _Turn) -> bool:
    """G10 P2: ask who reads the output, once, as an open decision. True when it was asked."""
    session = turn.session
    if not needs_purpose_question(session.record):
        return False
    if any(d.question == PURPOSE_QUESTION for d in session.pending_decisions):
        return False
    session.pending_decisions.append(
        PendingDecision(question=PURPOSE_QUESTION, options=list(PURPOSE_CHOICES))
    )
    _ask_decision(turn)
    turn.say("assistant", PURPOSE_REASON)  # why we ask; shown once because the question is
    return True


def _run_gate(turn: _Turn, announce: bool = True) -> bool:
    """Run the confirmation gate. Pass: the checkpoint. Fail: list every problem and ask what
    should change. Returns True if it passed.

    announce=False is for Proceed, which goes straight on to confirming, so the checkpoint
    message is not shown again.
    """
    session = turn.session
    session.record = with_consumer(session.record)  # G10 P3: plain code fills what is clear
    if _ask_purpose(turn):
        return False
    problems = confirmation_gate_problems(session.record, len(session.pending_decisions))
    problems += advice.gate_lines(session) + rules.gate_lines(session)
    if problems:
        session.step = "correction"
        # G12 Q1: a new round of questions starts at the first one, with no old answers.
        session.question_answers, session.popup_index, session.popup_error = [], 0, ""
        session.popup_open = bool(popup_questions(session))
        turn.move_to(STATUS_CLARIFICATION)
        listed = "\n".join(f"- {problem}" for problem in problems)
        suggest = f"\n{NO_NEGATIVE_SUGGEST}" if _no_negative_offered(session.record, True) else ""
        turn.say(
            "assistant",
            f"Before you can confirm, these items need attention:\n{listed}{suggest}\n"
            f"{CORRECTION_QUESTION}",
        )
        return False
    session.step = "checkpoint"
    if turn.request.status != STATUS_READY:
        turn.move_to(STATUS_READY)
        turn.audit("system", "ready_for_confirmation")
    if announce:
        turn.say("assistant", CHECKPOINT_MESSAGE)
    return True


def _question_message(session: UnderstandSession) -> str:
    number = session.current_question
    text = f"Question {number} of {QUESTION_COUNT}: {QUESTIONS[number]}"
    if number == QUESTION_COUNT:
        text += f"\n{QUESTION_4_HINT}"
    if session.next_hint:
        text += f"\n{session.next_hint}"
    # A hint is only for the question that comes straight after it.
    session.next_hint = ""
    return text


# --- choices ---


def _submit_custom_decision(
    settings: Settings,
    session: UnderstandSession,
    text: str,
    base_revision: int,
    client: LLMClient | None,
    now: datetime | None,
) -> UnderstandView:
    """A typed answer at a decision step: the checks of any message, then at most 300 characters."""
    text = _accept_developer_text(text)
    if len(text) > CUSTOM_ANSWER_LIMIT:
        raise UnderstandError(CUSTOM_TOO_LONG)
    now = now or datetime.now(UTC)
    # Typing the exact words of a button is the same as pressing it.
    custom = text not in _decision_choices(session.pending_decisions[0])
    return _decide(settings, session.request_id, text, custom, base_revision, now, client)


def _decide(
    settings: Settings,
    request_id: str,
    choice: str,
    custom: bool,
    base_revision: int,
    now: datetime,
    client: LLMClient | None,
) -> UnderstandView:
    """Record a decision, then let the interpreter update the Summary from it (D-C).

    Same pattern as creating a request: save 1 records the decision, the interpreter is called
    with no lock held, save 2 applies the reply and moves on. If the interpreter fails the
    decision stays saved.
    """
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if turn.session.step != "decision":
            raise UnderstandError(_wrong_step_message(turn.session))
        question = turn.session.pending_decisions[0].question
        decided = _record_decision(turn, choice, custom)
        shown_before = turn.visible_before
    if not decided:
        # "I need help deciding": nothing was decided, so the interpreter is not asked.
        return get_understand_view(settings, request_id)

    session = _load_session(settings.db_path, request_id, base_revision + 1)
    result = _interpret(settings, session, DECISION_STEP, question, choice, client)
    with _turn(settings.db_path, request_id, session.revision, now) as turn:
        turn.visible_before = shown_before
        carried = list(turn.session.last_changed_fields)
        if result.ok:
            _apply_result(turn, result)
            merged = carried + [f for f in turn.session.last_changed_fields if f not in carried]
            turn.session.last_changed_fields = merged
        else:
            turn.say("assistant", DECISION_NOT_APPLIED)
            _audit_failure(turn, DECISION_STEP, result)
        _advance(turn)
    return get_understand_view(settings, request_id)


def _record_decision(turn: _Turn, choice: str, custom: bool) -> bool:
    """Save the choice. False means help was requested instead (nothing decided)."""
    session = turn.session
    pending = session.pending_decisions[0]
    # The purpose question fills a fixed field, so only its buttons count (no typed answer).
    fixed_answers = pending.question == PURPOSE_QUESTION
    if choice not in _decision_choices(pending) and (not custom or fixed_answers):
        raise UnderstandError(_not_a_choice_message(choice, _decision_choices(pending)))
    turn.say("developer", choice)
    help_item = HELP_PREFIX + pending.question

    if choice == HELP_OPTION:
        # The request waits at DECISION_REQUIRED; the developer can come back and choose.
        if help_item not in session.record.open_items:
            _set_open_items(session, [*session.record.open_items, help_item])
            turn.audit("developer", "help_requested", {"question": pending.question})
        session.last_changed_fields = ["open_items"]
        turn.say(
            "assistant",
            "Help requested. This request will wait here. You can come back and choose at any "
            "time. (A senior escalation inbox comes in a later phase.)",
        )
        _help_to_senior(turn, "decision")
        return False

    decision = Decision(question=pending.question, choice=choice, decided_at=turn.now)
    old = session.record
    open_items = [item for item in old.open_items if item != help_item]
    session.record = RequestRecord.model_validate(
        old.model_dump() | {"decisions": [*old.decisions, decision], "open_items": open_items}
    )
    if pending.question == PURPOSE_QUESTION:  # G10 P2: the answer fills the field
        session.record = session.record.model_copy(
            update={"output_consumer": PURPOSE_CHOICES[choice]}
        )
    session.pending_decisions.pop(0)
    session.decisions_announced = max(0, session.decisions_announced - 1)
    session.last_changed_fields = _changed_fields(old, session.record)
    turn.audit(
        "developer",
        "decision_recorded",
        {"question": pending.question, "choice": choice, "custom": custom},
    )
    turn.move_to(STATUS_CLARIFICATION)
    if not session.pending_decisions:
        # A valid resting step in case the app stops before save 2; save 2 sets the real one.
        session.step = "correction"
        turn.reveal = False
    return True


def _choose_checkpoint(turn: _Turn, option: str) -> None:
    session = turn.session
    if option not in CHECKPOINT_OPTIONS:
        raise UnderstandError(_not_a_choice_message(option, list(CHECKPOINT_OPTIONS)))
    # Phase 9: an enhance or fix request needs at least one function in scope before it is saved.
    if (
        option == PROCEED_OPTION
        and session.record.kind != "new"
        and not session.record.functions_in_scope
    ):
        raise UnderstandError(SCOPE_REQUIRED)
    turn.say("developer", option)

    if option == HELP_OPTION:
        if session.checkpoint_help:
            raise UnderstandError(
                f"Help has already been requested. Choose Proceed or type what should change "
                f"and press {CORRECT_OPTION} when you are ready."
            )
        session.checkpoint_help = True
        _set_open_items(session, [*session.record.open_items, CHECKPOINT_HELP_ITEM])
        session.last_changed_fields = ["open_items"]
        turn.move_to(STATUS_DECISION_REQUIRED)
        turn.audit("developer", "help_requested", {"question": "confirmation"})
        turn.say(
            "assistant",
            f"Help requested. This request will wait here. When you are ready, choose Proceed "
            f"or type what should change and press {CORRECT_OPTION}.",
        )
        _help_to_senior(turn, "checkpoint")
        return

    _clear_checkpoint_help(turn)
    # Proceed: the gate runs again, then record v1 is saved. From DECISION_REQUIRED this is
    # one action with every move audited, no second click (review S1).
    if _run_gate(turn, announce=False):
        _confirm(turn)


def _senior_items(session: UnderstandSession) -> list[str]:
    return [i for i in session.record.open_items if i.startswith(SENIOR_PREFIX)]


def _assumable(items: list[str]) -> list[str]:
    """The open decisions the app may assume: none that touch the never-assume list (B2 S7e)."""
    return [i for i in items if not is_never_assumed(i)]


def _choose_at_limit(turn: _Turn, option: str) -> None:
    """At the decision limit: assume the safe open decisions, or send the request to a senior."""
    session = turn.session
    if option not in _limit_choices(session):
        raise UnderstandError(_not_a_choice_message(option, _limit_choices(session)))
    turn.say("developer", option)
    _help_to_senior(turn, "senior")


def _assume(
    settings: Settings,
    session: UnderstandSession,
    base_revision: int,
    now: datetime,
    client: LLMClient | None,
) -> UnderstandView:
    """Proceed with these assumptions: one AI call (no lock held) writes an assumption for each
    open decision that may be assumed. A failed call changes nothing."""
    if ASSUME_OPTION not in _limit_choices(session):
        raise UnderstandError(_not_a_choice_message(ASSUME_OPTION, _limit_choices(session)))
    items = _assumable(_senior_items(session))
    questions = [item.removeprefix(SENIOR_PREFIX) for item in items]
    try:
        client = client or get_understand_client(settings, "assumptions")
        cases = ask_assumptions(client, questions, session.record)
    except (ConfigError, AssumeError) as error:
        raise UnderstandError(str(error)) from error
    request_id = session.request_id
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", ASSUME_OPTION)
        _apply_assumptions(turn, items, cases)
    return get_understand_view(settings, request_id)


def _apply_assumptions(turn: _Turn, items: list[str], cases: list[AssumedCase]) -> None:
    session = turn.session
    record = session.record
    added = [Assumption(text=case.text, basis=ASSUME_BASIS) for case in cases]
    session.record = record.model_copy(
        update={
            "assumptions": [*record.assumptions, *added],
            "open_items": [i for i in record.open_items if i not in items],
        }
    )
    session.assumed_cases = [*session.assumed_cases, *cases]
    session.aside_decisions = [
        d for d in session.aside_decisions if SENIOR_PREFIX + d.question not in items
    ]
    session.last_changed_fields = ["assumptions", "open_items"]
    for assumption in added:
        turn.audit("system", "assumption_added", assumption.model_dump())
    turn.audit("developer", "assumptions_proceeded", {"decisions": len(items)})
    if _senior_items(session):  # a never-assume decision is left: the gate keeps blocking
        turn.say("assistant", SENIOR_ONLY_MESSAGE)
        return
    session.needs_senior = False
    _advance(turn)


def _limit_choices(session: UnderstandSession) -> list[str]:
    if _assumable(_senior_items(session)):
        return [ASSUME_OPTION, SEND_SENIOR_OPTION]
    return [SEND_SENIOR_OPTION]


def _help_to_senior(turn: _Turn, step: str) -> None:
    """Escalation trigger 5 at the Understand Help choices (spec section 7). With the switch on,
    a row opens and the request moves to ESCALATION_REQUIRED, open item `Escalated in Understand:
    <step>`. With it off, the old behaviour stays: the request waits where it is, and the shared
    helper tells the developer to ask his senior directly (D-I)."""
    request_id = turn.request.request_id
    decision = get_help(request_triggers(turn.conn, request_id), "Understand", step)
    open_item = f"Escalated in Understand: {step}"
    if open_escalation(turn.conn, request_id, decision, turn.now, open_item).opened:
        turn.audit("developer", "escalated", {"step": step, "open_item": open_item})
        turn.move_to(STATUS_ESCALATION)
        turn.say("assistant", "A senior developer will pick this up.")


def _clear_checkpoint_help(turn: _Turn) -> None:
    """Choosing later clears the help item, the same way a decision does (review M2)."""
    session = turn.session
    if session.checkpoint_help:
        session.checkpoint_help = False
        _set_open_items(
            session, [i for i in session.record.open_items if i != CHECKPOINT_HELP_ITEM]
        )
        session.last_changed_fields = ["open_items"]
        turn.move_to(STATUS_CLARIFICATION)


def _without_checkpoint_help(session: UnderstandSession) -> UnderstandSession:
    """Typing a correction clears a waiting "help requested" item (as choosing Proceed does), so
    the interpreter's record must not hold it, or applying the reply would bring it back."""
    if session.step != "checkpoint" or not session.checkpoint_help:
        return session
    items = [i for i in session.record.open_items if i != CHECKPOINT_HELP_ITEM]
    record = session.record.model_copy(update={"open_items": items})
    return session.model_copy(update={"record": record})


def _start_correction(turn: _Turn) -> None:
    """The developer typed a correction at the checkpoint (Send = Correct something)."""
    _clear_checkpoint_help(turn)
    turn.move_to(STATUS_CLARIFICATION)
    turn.audit("developer", "correction_requested")


def _confirm(turn: _Turn) -> None:
    """Save record v1 and move to CONFIRMED_FOR_DISCOVERY, in the action's one transaction."""
    session = turn.session
    # B2 S7d: the Proceed assumptions that are still on the record become success criteria now.
    extra = criteria_for(session.record, session.assumed_cases)
    if extra:
        criteria = [*session.record.acceptance_criteria, *extra]
        session.record = session.record.model_copy(update={"acceptance_criteria": criteria})
        turn.audit("system", "assumption_criteria_added", {"ids": [c.id for c in extra]})
    session.assumed_cases = []
    record = session.record
    insert_confirmed_record(turn.conn, record, turn.request.developer_id, turn.now)
    turn.move_to(STATUS_CONFIRMED)
    turn.request = update_request(
        turn.conn, turn.request.request_id, now=turn.now, version=record.version
    )
    turn.audit("developer", "confirmed", {"version": record.version})
    session.step = "done"
    session.last_changed_fields = []
    turn.say("assistant", _confirmed_message(turn.request, record))
    _scope_conflict_to_senior(turn, record)


def _scope_conflict_to_senior(turn: _Turn, record: RequestRecord) -> None:
    """Escalation trigger 2a (spec section 7): the confirmed record still carries a
    `Scope conflict:` open item. Plain code decides this, never the AI (D-H). Same transaction."""
    triggers = request_triggers(turn.conn, turn.request.request_id)
    decision = out_of_scope_understand(triggers, record.open_items)
    if open_escalation(turn.conn, turn.request.request_id, decision, turn.now).opened:
        turn.move_to(STATUS_ESCALATION)


def _confirmed_message(request: Request, record: RequestRecord) -> str:
    lines = [
        f"Request {request.request_id} is saved as version {record.version}. "
        f"Status: {display_status(request.status)}.",
        f"Title: {record.title}",
    ]
    lines.append(f"Acceptance criteria: {len(record.acceptance_criteria)}")
    if record.decisions:
        lines.append("Decisions:")
        lines += [f"- {d.question} {d.choice}" for d in record.decisions]
    if record.references:
        lines.append("References:")
        lines += [f"- {reference}" for reference in record.references]
    return "\n".join(lines)


def _decision_choices(pending: PendingDecision) -> list[str]:
    # "I need help deciding" is always added by the app (rule R3), and only once.
    return [option for option in pending.options if option != HELP_OPTION] + [HELP_OPTION]


def _set_open_items(session: UnderstandSession, open_items: list[str]) -> None:
    session.record = session.record.model_copy(update={"open_items": open_items})


# --- shared helpers ---


@contextmanager
def _write_transaction(db_path: Path) -> Iterator[sqlite3.Connection]:
    with open_db(db_path) as conn:
        # Set up tables before taking the lock: setting up a table ends any open transaction.
        ensure_rulebook_tables(conn)
        ensure_audit_table(conn)
        ensure_understand_tables(conn)
        begin_write(conn)
        yield conn


@contextmanager
def _turn(db_path: Path, request_id: str, base_revision: int, now: datetime) -> Iterator[_Turn]:
    """Open one action's transaction, check the revision, and save the session at the end."""
    # Read before the write lock opens (P18): the limit of AI questions in the pinned rulebook.
    max_decisions = _decision_limit(db_path, request_id)
    with _write_transaction(db_path) as conn:
        request = read_request(conn, request_id)
        refuse_if_locked(conn, request_id)
        session = read_session(conn, request_id)
        if request is None or session is None:
            raise UnderstandError(f"Request {request_id} does not exist.")
        if session.revision != base_revision:
            raise StaleRevisionError(STALE_MESSAGE)
        turn = _Turn(
            conn=conn,
            request=request,
            session=session,
            now=now,
            visible_before=visible_fields(session),
            max_decisions=max_decisions + session.extra_decision_rounds,
        )
        yield turn
        _highlight_revealed(turn)
        save_session(conn, turn.session, base_revision, now)


def _decision_limit(db_path: Path, request_id: str) -> int:
    """How many AI clarifying questions the request's pinned rulebook allows (default 8)."""
    try:
        policy = get_rulebook_for_request(db_path, request_id).rulebook.policy
    except RulebookError:
        return DEFAULT_MAX_MATERIAL_DECISIONS
    return policy.max_material_decisions


def visible_fields(session: UnderstandSession) -> list[str]:
    """Which Summary fields the screen shows now (W5). Plain code, testable without Dash."""
    shown = set(ALWAYS_VISIBLE)
    if session.step in SHOW_ALL_STEPS:
        shown |= {name for names in REVEALED_BY_QUESTION.values() for name in names}
        shown |= set(REVEALED_BY_OPTIONAL)
    else:
        for number in session.record.answered_questions:
            shown |= set(REVEALED_BY_QUESTION.get(number, ()))
        if session.optional_done:
            shown |= set(REVEALED_BY_OPTIONAL)
    order = [
        *ALWAYS_VISIBLE,
        *(name for names in REVEALED_BY_QUESTION.values() for name in names),
        *REVEALED_BY_OPTIONAL,
    ]
    return [name for name in order if name in shown]


def _highlight_revealed(turn: _Turn) -> None:
    """A field that became visible in this action is highlighted like a changed one, even if its
    value was filled earlier (W5). A field with nothing in it is not."""
    session = turn.session
    if not turn.reveal:
        return
    for name in visible_fields(session):
        if name in turn.visible_before or name in session.last_changed_fields:
            continue
        if getattr(session.record, name):
            session.last_changed_fields = [*session.last_changed_fields, name]


def _load_session(db_path: Path, request_id: str, base_revision: int) -> UnderstandSession:
    session = get_session(db_path, request_id)
    if session is None:
        raise UnderstandError(f"Request {request_id} does not exist.")
    if session.revision != base_revision:
        raise StaleRevisionError(STALE_MESSAGE)
    return session


def _accept_developer_text(text: str) -> str:
    """Refuse an empty, too long, or secret-looking message before it is saved or sent (R8, R9)."""
    problem = developer_message_problem(text)
    if problem:
        raise UnderstandError(problem)
    return text.strip()


def _require_text_step(session: UnderstandSession) -> None:
    if _INPUT_MODES[session.step] != "text" and session.step != "checkpoint":
        raise UnderstandError(_wrong_step_message(session))


def _wrong_step_message(session: UnderstandSession) -> str:
    messages = {
        "form": "Please fill in the form and press Submit first.",
        "question": "Please answer the question first.",
        "optional": "Please type your constraints, exclusions, or references, or press Skip.",
        "correction": "Please type what should change first.",
        "decision": "A decision is waiting. Please choose an option or type your own answer.",
        "checkpoint": (
            f"Please choose {PROCEED_OPTION} or {HELP_OPTION}, or type what should change "
            f"and press {CORRECT_OPTION}."
        ),
        "senior": SENIOR_MESSAGE,
        "done": "This request is already confirmed. It cannot be changed in this phase.",
    }
    return messages[session.step]


def _not_a_choice_message(option: str, choices: list[str]) -> str:
    return f"'{option}' is not one of the choices. Choose one of: {', '.join(choices)}."


def _prompt_for(session: UnderstandSession) -> str:
    if session.step == "question":
        number = session.current_question
        return f"Question {number} of {QUESTION_COUNT}: {QUESTIONS[number]}"
    if session.step == "optional":
        return OPTIONAL_QUESTION
    if session.step == "correction":
        return CORRECTION_QUESTION
    if session.step == "decision":
        return session.pending_decisions[0].question
    if session.step == "checkpoint":
        return CHECKPOINT_MESSAGE
    if session.step == "senior":
        return SENIOR_MESSAGE
    return ""


def _no_negative_offered(record: RequestRecord, only_no_inputs: bool = False) -> bool:
    """True while the gate misses a negative scenario and no reason was given (B2 S8)."""
    if record.no_negative_reason.strip():
        return False
    if any(c.kind == "failure" for c in record.acceptance_criteria):
        return False
    return not (only_no_inputs and record.inputs.strip())


def set_no_negative_reason(
    settings: Settings,
    request_id: str,
    reason: str,
    base_revision: int,
    now: datetime | None = None,
) -> UnderstandView:
    """The developer says why no negative scenario applies; the gate runs again."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        session = turn.session
        if session.step != "correction" or not _no_negative_offered(session.record):
            raise UnderstandError(_wrong_step_message(session))
        text = (reason or "").strip()
        if not text:
            raise UnderstandError(NO_NEGATIVE_NEEDS_REASON)
        text = _accept_developer_text(text)
        if len(text) > NO_NEGATIVE_LIMIT:
            raise UnderstandError(NO_NEGATIVE_NEEDS_REASON)
        turn.say("developer", f"{NO_NEGATIVE_OPTION}: {text}")
        session.record = session.record.model_copy(update={"no_negative_reason": text})
        session.last_changed_fields = ["no_negative_reason"]
        turn.audit("developer", "no_negative_reason_set", {"reason": text})
        _run_gate(turn)
    return get_understand_view(settings, request_id)


def ask_for_exception(
    settings: Settings,
    request_id: str,
    option: str,
    reason: str,
    base_revision: int,
    now: datetime | None = None,
) -> UnderstandView:
    """Fix G9 U6: ask the capability's senior to allow one conflict (the box holds the reason).
    One Inbox item; the request waits at Understand. A second ask joins the open item."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        session = turn.session
        if session.step != "correction":
            raise UnderstandError(_wrong_step_message(session))
        conflict = rules.conflict_for(session, option, rules.ASK_EXCEPTION_PREFIX)
        if conflict is None:
            raise UnderstandError(_not_a_choice_message(option, _choices_for(session)))
        text = " ".join((reason or "").split())
        if len(text) < rules.EXCEPTION_MIN_CHARS:
            raise UnderstandError(rules.EXCEPTION_NEEDS_REASON)
        text = _accept_developer_text(text)[:500]
        turn.say("developer", f"{option}: {text}")
        open_exception(turn, conflict, text)
    return get_understand_view(settings, request_id)


def open_exception(turn: _Turn, conflict: RuleConflict, text: str) -> None:
    """Open (or join) the one Inbox item asking a senior to allow this conflict. The caller has
    checked the reason and said the developer's line in the chat."""
    line = f"{conflict.criterion} may break {conflict.rule}: {text}"
    decision = rule_exception(request_triggers(turn.conn, turn.request.request_id), line)
    result = open_escalation(turn.conn, turn.request.request_id, decision, turn.now, line)
    if result.opened or result.reason_added:
        row = read_open_escalation(turn.conn, turn.request.request_id)
        ask = ExceptionAsk(criterion=conflict.criterion, rule=conflict.rule, reason=text)
        asks = [*row.exception_asks, ask]
        update_escalation(
            turn.conn, row.model_copy(update={"exception_asks": asks}), row.revision, turn.now
        )
        details = {"rule": conflict.rule, "for": conflict.criterion}
        turn.audit("developer", "rule_exception_asked", details)
    if result.opened:
        turn.move_to(STATUS_ESCALATION)
        turn.say("assistant", "A senior developer will look at your exception request.")
    elif decision.switched_off:
        turn.say("assistant", EXCEPTION_OFF_MESSAGE)


def open_install(turn: _Turn, conflict: RuleConflict, text: str) -> None:
    """G13 K4: one Inbox item to the Admin users: the package, the place that needs it, why. The
    request waits (the escalation locks it). Nobody to ask: nothing is sent, the chat says so."""
    name = conflict.rule.removeprefix("LIB:")
    line = f"Please install {name} on the server. Needed by {conflict.criterion}: {text}"
    result = open_escalation(
        turn.conn, turn.request.request_id, package_install(line), turn.now, line
    )
    if result.opened or result.reason_added:
        row = read_open_escalation(turn.conn, turn.request.request_id)
        ask = ExceptionAsk(criterion=conflict.criterion, rule=conflict.rule, reason=text)
        asks = [*row.package_asks, ask]
        update_escalation(
            turn.conn, row.model_copy(update={"package_asks": asks}), row.revision, turn.now
        )
        details = {"package": name, "for": conflict.criterion}
        turn.audit("developer", "package_install_asked", details)
    if result.opened:
        turn.move_to(STATUS_ESCALATION)
        turn.say("assistant", "An Admin will look at your request to install the package.")


def open_help(turn: _Turn, question_text: str, note: str) -> None:
    """G13 Q4: "I need help" on a popup question. Opens (or joins) the one Inbox item of this
    request, so all help asks and exceptions from one popup travel together."""
    line = f"Help with: {question_text}" + (f" (note: {note})" if note else "")
    decision = get_help(request_triggers(turn.conn, turn.request.request_id), "Understand", line)
    result = open_escalation(turn.conn, turn.request.request_id, decision, turn.now, line)
    if result.opened or result.reason_added:
        turn.audit("developer", "help_requested", {"question": question_text})
    if result.opened:
        turn.move_to(STATUS_ESCALATION)
        turn.say("assistant", "A senior developer will pick this up.")


def gap_not_needed(
    settings: Settings,
    request_id: str,
    option: str,
    reason: str,
    base_revision: int,
    now: datetime | None = None,
) -> UnderstandView:
    """Fix G9 F1c: the developer says a gap is not needed (the box holds the reason). It is
    recorded as an out-of-scope line (a decision when that list is full), so the check never asks
    about it again."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        session = turn.session
        if session.step != "correction":
            raise UnderstandError(_wrong_step_message(session))
        gap = rules.gap_for(session, option, rules.NOT_NEEDED_PREFIX)
        if gap is None:
            raise UnderstandError(_not_a_choice_message(option, _choices_for(session)))
        text = " ".join((reason or "").split())
        if len(text) < rules.EXCEPTION_MIN_CHARS:
            raise UnderstandError(rules.NOT_NEEDED_NEEDS_REASON)
        text = _accept_developer_text(text)
        turn.say("developer", f"{option}: {text}")
        session.record, field = rules.with_not_needed(session.record, gap, text, now)
        rules.remember_gap(session, gap.case)
        session.gaps = [g for g in session.gaps if g != gap]
        if not session.gaps and rules.criteria_full(session.record):  # G36 D2: the round is over
            session.full_gap_round_done = True
        session.last_changed_fields = [field]
        number = option.removeprefix(rules.NOT_NEEDED_PREFIX)
        turn.audit("developer", "gap_not_needed", {"gap": number, "reason": text})
        _run_gate(turn)
    return get_understand_view(settings, request_id)


def _proceed_assumption_slots(session: UnderstandSession) -> list[int]:
    """Positions in `record.assumptions` of the Proceed assumptions. They sit in the same order as
    `assumed_cases`, so slot n of one is slot n of the other (P34)."""
    marked = [i for i, a in enumerate(session.record.assumptions) if a.basis == ASSUME_BASIS]
    return marked if len(marked) == len(session.assumed_cases) else []


def edit_assumption(
    settings: Settings,
    request_id: str,
    option: str,
    text: str,
    base_revision: int,
    now: datetime | None = None,
) -> UnderstandView:
    """B2 P34: at the checkpoint the developer rewrites one Proceed assumption (the box holds the
    new sentence). The matching test case follows: its "then" becomes the new sentence."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        session = turn.session
        slots = _proceed_assumption_slots(session)
        if session.step != "checkpoint" or not option.startswith(EDIT_ASSUMPTION_PREFIX):
            raise UnderstandError(_wrong_step_message(session))
        number = option.removeprefix(EDIT_ASSUMPTION_PREFIX)
        if not number.isdigit() or not 1 <= int(number) <= len(slots):
            raise UnderstandError(_not_a_choice_message(option, _choices_for(session)))
        if not (text or "").strip():
            raise UnderstandError(EDIT_ASSUMPTION_NEEDS_TEXT)
        new_text = _accept_developer_text(text)
        n = int(number) - 1
        try:
            case = session.assumed_cases[n].model_copy(update={"text": new_text, "then": new_text})
            assumption = session.record.assumptions[slots[n]].model_copy(update={"text": new_text})
            AssumedCase.model_validate(case.model_dump())
            Assumption.model_validate(assumption.model_dump())
        except ValidationError as error:
            raise UnderstandError(EDIT_ASSUMPTION_NEEDS_TEXT) from error
        old = session.record.assumptions[slots[n]].text
        assumptions = list(session.record.assumptions)
        assumptions[slots[n]] = assumption
        session.record = session.record.model_copy(update={"assumptions": assumptions})
        session.assumed_cases = [*session.assumed_cases[:n], case, *session.assumed_cases[n + 1 :]]
        session.last_changed_fields = ["assumptions"]
        turn.say("developer", f"{option}: {new_text}")
        turn.audit("developer", "assumption_edited", {"from": old, "to": new_text})
    return get_understand_view(settings, request_id)


def _choices_for(session: UnderstandSession) -> list[str]:
    if session.step in ("correction", "checkpoint"):
        undo = rules.undo_buttons(session)
    else:
        undo = []
    if session.step == "correction":
        no_negative = [NO_NEGATIVE_OPTION] if _no_negative_offered(session.record) else []
        return [*advice.buttons(session), *rules.retry_buttons(session), *no_negative, *undo]
    if session.step == "decision":
        return _decision_choices(session.pending_decisions[0])
    if session.step == "checkpoint":
        edits = [
            f"{EDIT_ASSUMPTION_PREFIX}{n}"
            for n in range(1, len(_proceed_assumption_slots(session)) + 1)
        ]
        return [*CHECKPOINT_OPTIONS, *edits, *undo]
    if session.step == "senior":
        return _limit_choices(session)
    return []


def _progress_text(request: Request, session: UnderstandSession) -> str:
    if session.step == "stopped":
        return "Stopped by the safety check"
    if session.step == "done":
        return f"Confirmed and saved as version {request.version}"
    if request.status == STATUS_READY:
        return "Ready for confirmation"
    open_count = len(session.record.open_items) + len(session.pending_decisions)
    if open_count:
        noun = "open item" if open_count == 1 else "open items"
        return f"Clarification required: {open_count} {noun}"
    answered = len(session.record.answered_questions)
    return f"{answered} of {QUESTION_COUNT} mandatory questions answered"
