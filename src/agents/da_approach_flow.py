"""The Approach actions the screen calls (spec section 1). Thin, like da_discover_flow.

Each action reads with no lock held, makes its one AI call, and only then opens ONE write
transaction that saves versions, state, status moves, audit events and chat lines together
(rule G2). So nothing is ever half-saved. Approach keeps its own revision number for the
stale-window check.

The one exception is Accept approach, which saves twice on purpose: the first save accepts the
approach and parks the request at the saved step `tests_pending`; the Tester is then called with
no lock held; the second save writes the test plan. If the Tester fails, the approach stays
accepted and the button "Write the test plan" retries it.

The Generator and the Tester only suggest. The steps, statuses and the gate are decided here.
Like a change form that goes through two sign-offs, in a fixed order, with every move journaled.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from agents.da_agent_state import agent_lines, read_agent_files
from agents.da_agent_tests import agent_test_guide
from agents.da_approach_agent import (
    ApproachContext,
    ApproachResult,
    generate_approach,
    get_approach_client,
)
from agents.da_approach_checks import (
    CHANGE,
    NO_CRITERION_MESSAGE,
    PROPOSE,
    SETTLE,
    case_text_problem,
    change_text_problem,
    compute_gate,
    compute_warnings,
    custom_answer_problem,
    decision_clashes,
    decision_conflicts,
    folder_for_tests,
    gate_problem_lines,
    limit_reason_problem,
    scope_problem_paths,
)
from agents.da_approach_cut import trimmed_audit
from agents.da_approach_placement import resolved_placements, where_line
from agents.da_approach_questions import approach_questions, card_answers, question_key
from agents.da_approach_reasons import REJECTED_FOOTER, kept_problems
from agents.da_discover_flow import INDEX_NOW_AVAILABLE_LINE, search_again_offered
from agents.da_enhance_agents import background_facts
from agents.da_error_text import how_errors_are_reported
from agents.da_escalation_flow import escalate as open_escalation
from agents.da_escalation_flow import request_triggers
from agents.da_escalation_triggers import get_help, out_of_scope_approach
from agents.da_guidance import USED_APPROACH, take_guidance
from agents.da_index_builds import current_build
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_question_popup import APPROACH_PREFIX, OWN_ANSWER, answer_problem
from agents.da_refine_hooks import approach_lane_plan_of, finish_revision, revision_plan_of
from agents.da_tester_agent import (
    CASE_STEP,
    PLAN_STEP,
    draft_test_case,
    get_tester_client,
    write_test_plan,
)
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from db_table_functions.da_db import begin_write, open_db
from db_table_functions.db_tbl_da_approach import (
    ApproachError,
    confirmed_discovery_round,
    confirmed_round_record_version,
    ensure_approach_tables,
    first_call_failed,
    first_call_problems,
    highest_test_number,
    insert_approach_version,
    insert_test_plan,
    read_approach_revision,
    read_approach_state,
    read_latest_approach,
    read_latest_plan,
    save_approach_state,
)
from db_table_functions.db_tbl_da_audit import (
    discover_skip_covers,
    ensure_audit_table,
    insert_audit_event,
)
from db_table_functions.db_tbl_da_build import (
    ensure_build_tables,
    read_build_state,
    read_frozen_files,
)
from db_table_functions.db_tbl_da_discovery import count_rounds, read_latest_result
from db_table_functions.db_tbl_da_enhance import ensure_enhance_tables, read_accepted_net
from db_table_functions.db_tbl_da_handoff import refuse_if_locked
from db_table_functions.db_tbl_da_requests import (
    get_rulebook_for_request,
    read_request,
    update_request,
)
from db_table_functions.db_tbl_da_rulebook import ensure_rulebook_tables, get_active_version
from db_table_functions.db_tbl_da_understand import (
    STALE_MESSAGE,
    StaleRevisionError,
    add_message,
    read_confirmed_record,
    read_messages,
)
from db_table_functions.db_tbl_da_workspace import ensure_workspace_tables
from pydantic_classes.da_approach_models import (
    MAX_CHANGES,
    MAX_DEVELOPER_CASES,
    ApproachDecision,
    ApproachState,
    ApproachStep,
    ApproachVersion,
    ApproachView,
    Clash,
    DraftAnswer,
    TestCase,
    TestPlanVersion,
)
from pydantic_classes.da_discovery_models import DiscoveryResult
from pydantic_classes.da_enhance_models import SafetyNetRow
from pydantic_classes.da_models import (
    STATUS_APPROACH_PROPOSED,
    STATUS_DISCOVERY_CONFIRMED,
    STATUS_ESCALATION,
    STATUS_READY_TO_BUILD,
    Actor,
    Request,
    display_status,
)
from pydantic_classes.da_request_record_models import RequestRecord, Speaker
from pydantic_classes.da_rulebook_models import ArchRules, RulebookVersion

logger = get_logger(__name__)

APPROACH_DIVIDER = "🧭 Approach"

# Button labels (the screen shows these; the keys below say which action each stands for).
PROCEED_OPTION = "Proceed to Approach"
TRY_AGAIN_OPTION = "Try again"
SEARCH_AGAIN_OPTION = "Search again"
SEARCH_AGAIN_KEY = "search_again"
ACCEPT_APPROACH_OPTION = "Accept approach"
CHANGE_OPTION = "Change something"
HELP_BUTTON = "Get help"
WRITE_PLAN_OPTION = "Write the test plan"
ACCEPT_PLAN_OPTION = "Accept test plan"
ADD_CASE_OPTION = "Add a test case"
CHANGE_APPROACH_OPTION = "Change the approach"
# At the test plan step it is a secondary button that goes back (Phase 6 fixes, F5).
GO_BACK_OPTION = "Go back and change the approach"
KEEP_CASE_OPTION = "Keep this case"
DISCARD_CASE_OPTION = "Discard it"
HELP_DECIDING_OPTION = "I need help deciding"

# Button keys.
START_KEY = "start"
CHOOSE_KEY = "choose"
DECIDE_HELP_KEY = "decide_help"
ACCEPT_KEY = "accept"
CHANGE_KEY = "change"
HELP_KEY = "help"
WRITE_PLAN_KEY = "write_plan"
ACCEPT_PLAN_KEY = "accept_plan"
CHANGE_APPROACH_KEY = "change_approach"
KEEP_KEY = "keep"
DISCARD_KEY = "discard"
# Fix G28 C1: the clash card at the review step, and its confirm.
CHANGE_DECISION_KEY = "change_decision"
CHANGE_DECISION_OPTION = "Change the decision"
CHANGE_CRITERION_KEY = "change_criterion"
CHANGE_CRITERION_OPTION = "Change the criterion"
GO_UNDERSTAND_KEY = "go_understand"
GO_UNDERSTAND_OPTION = "Go back to Understand"
CRITERION_CANCEL_KEY = "criterion_cancel"
CRITERION_CANCEL_OPTION = "Cancel"

HELP_PREFIX = "Help requested: "
ESCALATED_PREFIX = "Escalated in Approach: "
TEXT_PROMPTS: dict[str, str] = {
    "choices": "Other, type here",
    "change": "What should change? (up to 1,000 characters)",
    "limit_reason": "Why are this many files needed? (10 to 300 characters)",
    "case_text": "Type your test case in plain words (up to 500 characters)",
}
# The text box is open at these steps and the Send button carries the action's name (Phase 6
# fixes, section 2): typing and pressing Send means "Change something" or "Add a test case".
TYPING_PROMPTS: dict[str, str] = {
    "review": "Type what should change, then press Change something.",
    "tests": "Type a test case in plain words, then press Add a test case.",
}
SEND_LABELS: dict[str, str] = {"review": "Change something", "tests": "Add a test case"}
ANSWERS_HEAD = "Your answers:"
CARD_RETRY_LINE = "Your answers are kept in the card, so press Finish to try again."
CARD_QUESTION_GONE = "This question is not open any more. The page will show what is open now."
START_FAILED_NOTE = "The plan could not be made. Press Try again"
START_LEGACY_NOTE = "Press Proceed to Approach to plan how it will be built"
CASE_CAP_MESSAGE = (
    f"You already added {MAX_DEVELOPER_CASES} test cases of your own. That is the limit."
)
CAP_MESSAGE = (
    f"You have used all {MAX_CHANGES} changes, so you can only accept the approach or get help."
)
NOT_REACHABLE = "The AI could not be reached or gave an answer the app could not use."


@dataclass
class _Snap:
    """What one action read before its AI call. Nothing here is written back directly."""

    request: Request
    record: RequestRecord
    discovery: DiscoveryResult | None
    state: ApproachState | None
    approach: ApproachVersion | None
    plan: TestPlanVersion | None
    developer_text: str
    # Phase 9: the accepted safety net of this record version (None for a new-program request).
    net: SafetyNetRow | None = None


@dataclass
class _Turn:
    """One action's work inside its write transaction."""

    conn: sqlite3.Connection
    request: Request
    state: ApproachState
    now: datetime

    def say(self, speaker: Speaker, text: str) -> None:
        add_message(self.conn, self.request.request_id, speaker, text, self.now)

    def audit(self, actor: Actor, event_type: str, details: dict | None = None) -> None:
        insert_audit_event(
            self.conn, self.request.request_id, actor, event_type, details, self.now
        )

    def move_to(self, status: str) -> None:
        """One status move through the spec table, audited in the same transaction."""
        if self.request.status == status:
            return
        old = self.request.status
        self.request = update_request(
            self.conn, self.request.request_id, now=self.now, status=status
        )
        self.audit("system", "status_changed", {"from": old, "to": status})


# --- the actions the screen calls ---


def start_approach(
    settings: Settings,
    request_id: str,
    base_revision: int,
    generator: LLMClient | None = None,
    now: datetime | None = None,
) -> ApproachView:
    """Proceed to Approach (or Try again): the first Generator call, from DISCOVERY_CONFIRMED."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    if snap.request.status != STATUS_DISCOVERY_CONFIRMED or snap.state is not None:
        raise ApproachError(_wrong_step_message(snap))
    if snap.discovery is None:
        raise ApproachError("Discover has no saved round, so the approach cannot start.")
    if snap.record.kind != "new" and snap.net is None:
        # Phase 9: the safety net is accepted before the plan is made (spec section 8).
        raise ApproachError("Accept the safety net first. Approach starts after it.")
    pinned = get_rulebook_for_request(settings.db_path, request_id)
    context = _context(pinned, snap)
    result = _generate(settings, PROPOSE, context, generator)
    if not result.ok:
        with _write_transaction(settings.db_path) as conn:
            if read_approach_revision(conn, request_id) != base_revision:
                # Another window already acted (for example a double click on Try again).
                raise StaleRevisionError(STALE_MESSAGE)
            _say(conn, request_id, "system", APPROACH_DIVIDER, now)
            _say(conn, request_id, "assistant", _failure_text(result, "make a plan"), now)
            insert_audit_event(
                conn, request_id, "system", "approach_failed",
                {"provider": result.provider, "problems": kept_problems(result.problems)}, now,
            )
        return get_approach_view(settings, request_id)

    version = _new_version(snap, pinned, result, PROPOSE, 1, [])
    state = ApproachState(
        request_id=request_id,
        step="choices" if result.reply.design_choices else "review",
        pending_choices=result.reply.design_choices,
    )
    with _write_transaction(settings.db_path) as conn:
        request = _require_open_request(conn, request_id)
        turn = _Turn(conn, request, state, now)
        turn.state = save_approach_state(conn, state, base_revision, now)
        insert_approach_version(conn, version, now)
        turn.move_to(STATUS_APPROACH_PROPOSED)
        turn.audit("llm", "approach_proposed", _version_details(version))
        turn.say("system", APPROACH_DIVIDER)
        turn.say("assistant", _proposal_text(version, snap.record))
        if state.pending_choices:
            turn.say("assistant", _ask_text(state.pending_choices[0]))
    logger.info("Approach proposed for %s", request_id)
    return get_approach_view(settings, request_id)


def choose_design_option(
    settings: Settings,
    request_id: str,
    option: str,
    base_revision: int,
    generator: LLMClient | None = None,
    now: datetime | None = None,
) -> ApproachView:
    """The developer presses a design-choice button (or "I need help deciding")."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "choices")
    pending = snap.state.pending_choices[0]
    if option == HELP_DECIDING_OPTION:
        _ask_for_help(settings, snap, pending.question, base_revision, now)
    elif (detail := _detail_for(pending, option)) is not None:
        _answer_choice(settings, snap, detail, False, base_revision, generator, now)
    else:
        raise ApproachError(
            f"'{option}' is not one of the choices. Choose one of: "
            f"{', '.join([*pending.button_labels(), HELP_DECIDING_OPTION])}."
        )
    return get_approach_view(settings, request_id)


def save_card_draft(
    settings: Settings,
    request_id: str,
    key: str,
    option: str,
    text: str,
    base_revision: int,
    now: datetime | None = None,
) -> None:
    """G17 A4: Next in the question card. Keeps the pick as a draft and moves to the next question.
    No AI call: the answers are applied together at Finish. A bad own answer is refused before
    anything is saved, so the card stays on its question."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        state = turn.state
        questions = approach_questions(state)
        index = next((i for i, q in enumerate(questions) if q.key == key), -1)
        if index < 0:
            raise ApproachError(CARD_QUESTION_GONE)
        problem = answer_problem(questions[index], option, text)
        if problem:
            raise ApproachError(problem)
        own = next(o for o in questions[index].options if o.label == option).own
        if own and (problem := custom_answer_problem(text)):
            raise ApproachError(problem)
        asked = questions[index].key.removeprefix(APPROACH_PREFIX)
        kept = [d for d in state.draft_answers if d.question != asked]
        typed = text.strip() if own else ""
        state.draft_answers = [*kept, DraftAnswer(question=asked, option=option, text=typed)]
        answered = {d.question for d in state.draft_answers}
        missing = [
            i for i, q in enumerate(questions)
            if q.key.removeprefix(APPROACH_PREFIX) not in answered
        ]  # fmt: skip
        # the last question goes back to one still without an answer, so Finish never skips one
        state.draft_index = missing[0] if index == len(questions) - 1 and missing else min(
            index + 1, len(questions) - 1
        )


def card_next(
    settings: Settings,
    request_id: str,
    key: str,
    option: str,
    text: str,
    base_revision: int,
    generator: LLMClient | None = None,
    now: datetime | None = None,
) -> None:
    """G17 A4: Next or Finish in the card. Next only keeps the draft (no AI call). Finish, on the
    last question once every question has an answer, applies all the answers (A5, A6)."""
    save_card_draft(settings, request_id, key, option, text, base_revision, now)
    state = get_card_state(settings, request_id)
    questions = approach_questions(state)
    if questions and questions[-1].key == key and len(card_answers(state)) == len(questions):
        apply_card_answers(settings, request_id, generator, now)


def apply_card_answers(
    settings: Settings,
    request_id: str,
    generator: LLMClient | None = None,
    now: datetime | None = None,
) -> None:
    """G17 A4 to A6: the drafts, in order, through the same code as the old buttons, so the one
    settle call still comes after the last answer. One "Your answers:" chat message, posted with
    the last applied answer. Processing stops at the first "I need help deciding": answers
    before it are applied, answers after it stay as drafts for when the help is resolved."""
    now = now or datetime.now(UTC)
    state = get_card_state(settings, request_id)
    drafts = card_answers(state)
    todo = []  # (the pending choice, the full answer text, typed on its own?)
    for choice in state.pending_choices:
        draft = drafts[question_key(choice)]
        if draft.option == HELP_DECIDING_OPTION:
            break
        own = draft.option == OWN_ANSWER
        full = draft.text if own else _detail_for(choice, draft.option)
        if full is None:  # the option is not on this question any more
            raise ApproachError(CARD_QUESTION_GONE)
        todo.append((choice, full, own))
    mark = " (my own answer)"
    lines = [ANSWERS_HEAD] + [
        f"{choice.question}: {full}{mark if own else ''}" for choice, full, own in todo
    ]
    for number, (_, full, own) in enumerate(todo, start=1):
        snap = _snapshot(settings, request_id, get_card_state(settings, request_id).revision)
        last = number == len(todo)
        _answer_choice(
            settings, snap, full, own, snap.state.revision, generator, now,
            card_summary="\n".join(lines) if last else "",
        )  # fmt: skip
    if len(todo) < len(state.pending_choices):  # the next one is a help answer
        after = get_card_state(settings, request_id)
        snap = _snapshot(settings, request_id, after.revision)
        _ask_for_help(settings, snap, after.pending_choices[0].question, after.revision, now)


def get_card_state(settings: Settings, request_id: str) -> ApproachState | None:
    """G17 A1: the working state the question card is drawn from (None before Approach starts)."""
    with open_db(settings.db_path) as conn:
        ensure_approach_tables(conn)
        return read_approach_state(conn, request_id)


def card_back(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> None:
    """G17 A4: Back in the question card (a server write like Next, no AI call)."""
    now = now or datetime.now(UTC)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if turn.state.step != "choices":
            raise ApproachError(CARD_QUESTION_GONE)
        turn.state.draft_index = max(turn.state.draft_index - 1, 0)


def submit_text(
    settings: Settings,
    request_id: str,
    text: str,
    base_revision: int,
    generator: LLMClient | None = None,
    tester: LLMClient | None = None,
    now: datetime | None = None,
) -> ApproachView:
    """Typed text. What it means depends on the step (rule G1): a custom design answer, a
    change, the reason for more files than the limit, or a test case. At the review and tests
    steps the text box is always open and Send is the action (Phase 6 fixes, section 2)."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    step = snap.state.step if snap.state else "start"
    if step == "choices":
        pending = snap.state.pending_choices[0]
        problem = custom_answer_problem(text)
        if problem:
            raise ApproachError(problem)
        typed = text.strip()
        if typed == HELP_DECIDING_OPTION:
            _ask_for_help(settings, snap, pending.question, base_revision, now)
        else:
            detail = _detail_for(pending, typed)
            _answer_choice(
                settings, snap, typed if detail is None else detail, detail is None,
                base_revision, generator, now,
            )
    elif step == "review":
        # Typing + Send is "Change something" (Phase 6 fixes). At most 3 changes (rule G9).
        if snap.state.change_count >= MAX_CHANGES:
            raise ApproachError(CAP_MESSAGE)
        _change(settings, snap, text, base_revision, generator, now)
    elif step == "tests":
        # Typing + Send is "Add a test case". At most 5 developer cases.
        _draft_case(settings, snap, text, base_revision, tester, now)
    elif step == "change":
        _change(settings, snap, text, base_revision, generator, now)
    elif step == "limit_reason":
        problem = limit_reason_problem(text)
        if problem:
            raise ApproachError(problem)
        _accept(settings, snap, text.strip(), base_revision, tester, now)
    elif step == "case_text":
        _draft_case(settings, snap, text, base_revision, tester, now)
    else:
        raise ApproachError(_wrong_step_message(snap))
    return get_approach_view(settings, request_id)


def accept_approach(
    settings: Settings,
    request_id: str,
    base_revision: int,
    tester: LLMClient | None = None,
    now: datetime | None = None,
) -> ApproachView:
    """Accept approach. More code files than the limit asks for a reason first (decision D-C)."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "review")
    limit = _policy(settings, request_id).max_files
    files = len(snap.approach.plan.files)
    if files > limit:
        with _turn(settings.db_path, request_id, base_revision, now) as turn:
            turn.say("developer", ACCEPT_APPROACH_OPTION)
            turn.state.step = "limit_reason"
            turn.say(
                "assistant",
                f"This plan has {files} code files; the limit is {limit}. Splitting the request "
                "is safer. To accept it anyway, type the reason (10 to 300 characters). Or "
                "choose Change something or Get help.",
            )
        return get_approach_view(settings, request_id)
    _accept(settings, snap, "", base_revision, tester, now, label=ACCEPT_APPROACH_OPTION)
    return get_approach_view(settings, request_id)


def choose_placement(
    settings: Settings,
    request_id: str,
    path: str,
    component: str,
    base_revision: int,
    now: datetime | None = None,
) -> ApproachView:
    """Upgrade I B1: the developer picks the component for one planned file ("" goes back to the
    planner's pick). Only at the review step, only a planned file, only a component of the rules
    the request is pinned to."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "review")
    if path not in {item.path for item in snap.approach.plan.files}:
        raise ApproachError("That file is not in the plan.")
    rules = _pinned_rules(settings, request_id)
    if component and component not in {c.name for c in rules.components}:
        raise ApproachError("That component is not in the architecture rules.")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if component:
            turn.state.placements[path] = component
        else:
            turn.state.placements.pop(path, None)
        turn.audit("developer", "placement_chosen", {"path": path, "component": component})
    return get_approach_view(settings, request_id)


def _pinned_rules(settings: Settings, request_id: str) -> ArchRules:
    return get_rulebook_for_request(settings.db_path, request_id).rulebook.charter.arch_rules


def _agent_lines(settings: Settings, approach: ApproachVersion | None, policy) -> list[str]:
    """G30 W1: the agent of each workflow and step file in the plan, from the workspace copy."""
    if approach is None or not policy.agent_standard_on:
        return []
    from agents.da_build_loop import resolve_reference_dir  # noqa: PLC0415 (avoids an import loop)

    reference = resolve_reference_dir(settings)
    if reference is None:
        return []
    paths = [item.path for item in approach.plan.files]
    return agent_lines(paths, read_agent_files(reference, policy), policy)


def _placement_view(
    settings: Settings,
    request_id: str,
    approach: ApproachVersion | None,
    state: ApproachState | None,
    record: RequestRecord,
) -> dict:
    """The "Where this goes" fields of the view, read from the pinned rulebook."""
    pinned = get_rulebook_for_request(settings.db_path, request_id).rulebook
    rules = pinned.charter.arch_rules
    active = get_active_version(settings.db_path)
    active_rules = active.rulebook.charter.arch_rules if active else ArchRules()
    line = where_line(rules, active_rules)
    lines = _agent_lines(settings, approach, pinned.policy)
    if approach is None or not rules.components:
        return {"where_line": line, "agent_lines": lines}
    placements = resolved_placements(
        approach, state.placements if state else {}, rules, pinned.policy, record.kind == "new"
    )
    return {
        "where_line": line,
        "agent_lines": lines,
        "arch_components": [c.name for c in rules.components],
        "placements": placements,
    }


def request_change(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """Change something at the too-many-files step, where typed text means "the reason", so the
    button opens the change box. Everywhere else typing + Send is the change. At most 3 changes
    per request (rule G9)."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "limit_reason")
    if snap.state.change_count >= MAX_CHANGES:
        raise ApproachError(CAP_MESSAGE)
    _open_change_box(settings, request_id, base_revision, now, CHANGE_OPTION, False)
    return get_approach_view(settings, request_id)


def request_change_decision(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """G28 C1, "Change the decision" on the clash card: opens the change box at the review step,
    the same box typing + Send reaches. It counts toward the 3 changes like any change."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "review")
    if snap.state.change_count >= MAX_CHANGES:
        raise ApproachError(CAP_MESSAGE)
    _open_change_box(settings, request_id, base_revision, now, CHANGE_DECISION_OPTION, False)
    return get_approach_view(settings, request_id)


def ask_criterion_change(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """G28 C1, "Change the criterion": nothing changes yet. The chat says what going back to
    Understand does, and the step waits for "Go back to Understand" or "Cancel"."""
    now = now or datetime.now(UTC)
    _require_step(_snapshot(settings, request_id, base_revision), "review")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        clash, allowed = _clash_offer(turn.conn, turn.request, turn.state.step)
        if clash is None or not allowed:
            raise ApproachError(
                "Change the criterion is only possible before the first build, "
                "when a design decision clashes with a criterion."
            )
        turn.say("developer", CHANGE_CRITERION_OPTION)
        turn.state.step = "criterion_confirm"
        turn.say(
            "assistant",
            f"This takes the request back to Understand so you can change {clash.criterion_id}. "
            f"Your design answers are kept, except {clash.decision_label}. "
            "The build plan will be made again.",
        )
    return get_approach_view(settings, request_id)


def cancel_criterion_question(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """Cancel on the "Go back to Understand?" question: back to the review step, nothing saved."""
    now = now or datetime.now(UTC)
    _require_step(_snapshot(settings, request_id, base_revision), "criterion_confirm")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", CRITERION_CANCEL_OPTION)
        turn.state.step = "review"
        turn.say("assistant", "Nothing changed. Back to your approach.")
    return get_approach_view(settings, request_id)


def _clash_offer(
    conn: sqlite3.Connection, request: Request, step: str
) -> tuple[Clash | None, bool]:
    """G28 C1: the clash the card names, and whether it may offer "Change the criterion":
    only for a clash with an Approach decision (an Understand decision cannot be asked again
    here, #192 item 4), at Approach or Ready to build, and before any build row exists."""
    if step not in ("review", "criterion_confirm"):
        return None, False
    record = read_confirmed_record(conn, request.request_id, request.version)
    clashes = decision_clashes(record, read_latest_approach(conn, request.request_id))
    if not clashes:
        return None, False
    clash = next((c for c in clashes if c.from_approach), clashes[0])
    before_build = read_build_state(conn, request.request_id) is None
    open_status = request.status in (STATUS_APPROACH_PROPOSED, STATUS_READY_TO_BUILD)
    return clash, clash.from_approach and open_status and before_build


def request_plan_change(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """Go back and change the approach (from the tests step, rule G4). It does not count toward
    the 3."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "tests")
    _open_change_box(settings, request_id, base_revision, now, GO_BACK_OPTION, True)
    return get_approach_view(settings, request_id)


def request_help(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """Get help: ESCALATION_REQUIRED with an open item (rule G6). The inbox comes in Phase 10."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    # tests_pending is included so a Tester that stays down is not a dead end (P24).
    _require_step(snap, "review", "limit_reason", "tests_pending", "tests")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        step = turn.state.step
        open_item = f"{ESCALATED_PREFIX}{step}"
        turn.say("developer", HELP_BUTTON)
        decision = get_help(request_triggers(turn.conn, request_id), "Approach", step)
        if not open_escalation(turn.conn, request_id, decision, now, open_item).switched_off:
            turn.state.open_item = open_item
            turn.state.step = "escalated"
            turn.audit("developer", "escalated", {"step": step, "open_item": open_item})
            turn.move_to(STATUS_ESCALATION)
            turn.say(
                "assistant",
                "A senior developer will pick this up. (The escalations inbox comes in Phase 10.)",
            )
    return get_approach_view(settings, request_id)


def write_test_plan_again(
    settings: Settings,
    request_id: str,
    base_revision: int,
    tester: LLMClient | None = None,
    now: datetime | None = None,
) -> ApproachView:
    """Write the test plan: the retry button after the Tester failed (step tests_pending)."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "tests_pending")
    _run_tester(settings, request_id, base_revision, tester, now, say_button=WRITE_PLAN_OPTION)
    return get_approach_view(settings, request_id)


def keep_case(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """Keep this case: the draft becomes the next T-number, "Yours", in a new plan version."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "case_check")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        draft = turn.state.draft_case
        plan = read_latest_plan(turn.conn, request_id)
        number = highest_test_number(turn.conn, request_id) + 1
        case = TestCase(
            test_id=f"T-{number}", criterion_id=draft.criterion_id, given=draft.given,
            expect=draft.expect, source="developer",
        )
        saved = TestPlanVersion(
            request_id=request_id,
            plan_version=plan.plan_version + 1,
            approach_version=plan.approach_version,
            cases=[*plan.cases, case],
            source_of_change="developer_case",
            model=plan.model,
        )
        insert_test_plan(turn.conn, saved, now)
        turn.state.draft_case = None
        turn.state.step = "tests"
        turn.say("developer", KEEP_CASE_OPTION)
        turn.audit(
            "developer", "test_case_kept",
            {"test_id": case.test_id, "criterion_id": case.criterion_id,
             "plan_version": saved.plan_version},
        )
        turn.say(
            "assistant",
            f"Added as test {case.test_id}, marked as yours. {len(saved.cases)} test cases in "
            "total. Do you accept the test plan?",
        )
    return get_approach_view(settings, request_id)


def discard_case(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "case_check")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.state.draft_case = None
        turn.state.step = "tests"
        turn.say("developer", DISCARD_CASE_OPTION)
        turn.audit("developer", "test_case_discarded")
        turn.say("assistant", "Discarded. Nothing was added to the test plan.")
    return get_approach_view(settings, request_id)


def accept_test_plan(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> ApproachView:
    """Accept test plan: runs the gate. All 4 checks true gives READY_TO_BUILD (section 6)."""
    now = now or datetime.now(UTC)
    snap = _snapshot(settings, request_id, base_revision)
    _require_step(snap, "tests")
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        plan = read_latest_plan(turn.conn, request_id)
        turn.say("developer", ACCEPT_PLAN_OPTION)
        turn.state.accepted_plan_version = plan.plan_version
        turn.audit("developer", "test_plan_accepted", {"plan_version": plan.plan_version})
        checks = _gate(turn.conn, turn.request, turn.state)
        failed = gate_problem_lines(checks)
        if failed:
            listed = "\n".join(f"- {line}" for line in failed)
            turn.say(
                "assistant",
                f"Not ready to build yet. These checks are not true:\n{listed}",
            )
        else:
            turn.state.step = "done"
            turn.move_to(STATUS_READY_TO_BUILD)
            turn.audit("system", "gate_passed", {"checks": [c.name for c in checks]})
            turn.say(
                "assistant",
                "All 4 gates passed. READY TO BUILD. The next step is choosing your workspace "
                "folder with the button below.",
            )
            # A requirement-lane Refine ends here (no effect for any other request).
            finish_revision(turn.conn, request_id, now)
    return get_approach_view(settings, request_id)


def has_approach(settings: Settings, request_id: str) -> bool:
    """True once the first approach has been saved (so ESCALATION_REQUIRED can be told apart:
    escalated in Approach, or earlier in Discover)."""
    with open_db(settings.db_path) as conn:
        ensure_approach_tables(conn)
        return read_approach_revision(conn, request_id) > 0


def get_approach_view(settings: Settings, request_id: str) -> ApproachView:
    """Everything the screen needs to show Approach, read on one connection so the status, the
    state and the chat always match each other."""
    with open_db(settings.db_path) as conn:
        ensure_approach_tables(conn)
        ensure_audit_table(conn)
        ensure_enhance_tables(conn)
        conn.execute("BEGIN")
        request = _require_request(conn, request_id)
        record = read_confirmed_record(conn, request_id, request.version)
        if record is None:
            raise ApproachError("This request is not confirmed yet, so Approach cannot show it.")
        net = read_accepted_net(conn, request_id, request.version) if record.kind != "new" else None
        state = read_approach_state(conn, request_id)
        approach = read_latest_approach(conn, request_id)
        plan = read_latest_plan(conn, request_id)
        messages = read_messages(conn, request_id)
        discovery = read_latest_result(conn, request_id)
        failed = first_call_failed(conn, request_id)
        failed_problems = first_call_problems(conn, request_id) if failed else []
        again = (
            state is None
            and request.status == STATUS_DISCOVERY_CONFIRMED
            and search_again_offered(conn, settings, request, discovery)
        )
        checks = (
            _gate(conn, request, state)
            if state
            else compute_gate(record, request.version, None, 0, 0, None, None)
        )
        revision = read_approach_revision(conn, request_id)
        ensure_build_tables(conn)
        frozen = (
            read_frozen_files(conn, request_id, approach.approach_version) if approach else {}
        )
        clash, can_change_criterion = _clash_offer(
            conn, request, state.step if state else "start"
        )
    contract_file = frozen.get("contract")
    error_lines, error_note = how_errors_are_reported(contract_file.text if contract_file else None)
    file_limit = _policy(settings, request_id).max_files
    step: ApproachStep = state.step if state else "start"
    buttons, prompt, note = _screen_for(step, state, failed, approach, _developer_cases(plan))
    if clash is not None and step == "review":  # G28 C1: the card; Accept stays, still blocked
        extra = [(CHANGE_DECISION_KEY, CHANGE_DECISION_OPTION)]
        if can_change_criterion:
            extra.append((CHANGE_CRITERION_KEY, CHANGE_CRITERION_OPTION))
        buttons = [*buttons[:1], *extra, *buttons[1:]]
        note = f"{clash.sentence} Accept approach stays blocked until they match."
    if again:  # Fix G7 D1: the index came after Discovery, so a new search may find reuse
        buttons = [*buttons, (SEARCH_AGAIN_KEY, SEARCH_AGAIN_OPTION)]
        note = f"{note}. {INDEX_NOW_AVAILABLE_LINE}" if note else INDEX_NOW_AVAILABLE_LINE
    return ApproachView(
        request=request,
        record=record,
        messages=messages,
        status_label=display_status(request.status),
        step=step,
        discovery=discovery,
        approach=approach,
        plan=plan,
        gate=checks,
        buttons=buttons,
        text_prompt=prompt,
        send_label=SEND_LABELS.get(step, "Send"),
        note=note,
        open_item=state.open_item if state else "",
        draft_case=state.draft_case if state else None,
        change_count=state.change_count if state else 0,
        developer_case_count=_developer_cases(plan),
        tests_folder=folder_for_tests(request_id),
        file_limit=file_limit,
        failed_first_call=failed,
        failed_problems=failed_problems,
        option_hints=_option_hints(state) if step == "choices" else {},
        revision=revision,
        demo_mode=settings.llm_provider == "fake",
        safety_net_cases=net.net.cases if net else [],
        error_lines=error_lines,
        error_note=error_note,
        clash=clash if step == "review" else None,
        can_change_criterion=can_change_criterion and step == "review",
        **_placement_view(settings, request_id, approach, state, record),
    )


# --- the steps behind the actions ---


def _answer_choice(
    settings: Settings,
    snap: _Snap,
    choice: str,
    custom: bool,
    base_revision: int,
    generator: LLMClient | None,
    now: datetime,
    card_summary: str | None = None,
) -> None:
    """Record one design answer. After the LAST one, ONE settle call makes the next version.
    `card_summary` is set only for the question card (G17): the chat then gets that one message
    (empty = none yet) instead of this answer's own lines, and its draft is dropped."""
    request_id = snap.request.request_id
    pending = snap.state.pending_choices[0]
    decision = ApproachDecision(
        question=pending.question, choice=choice, custom=custom, decided_at=now
    )
    decisions = [*snap.state.decisions, decision]
    remaining = snap.state.pending_choices[1:]
    settled: tuple[ApproachResult, RulebookVersion] | None = None
    if not remaining:
        pinned = get_rulebook_for_request(settings.db_path, request_id)
        context = _context(pinned, snap, decisions=decisions)
        result = _generate(settings, SETTLE, context, generator)
        if not result.ok:
            if _scope_refusal_to_senior(settings, snap, result, base_revision, now):
                return
            raise ApproachError(
                _failure_text(
                    result,
                    "settle the plan from your answers",
                    CARD_RETRY_LINE
                    if card_summary is not None
                    else "Nothing was saved, so choose again to retry.",
                )
            )
        settled = (result, pinned)

    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        state = turn.state
        if card_summary is None:
            turn.say("developer", choice)
        elif card_summary:
            turn.say("developer", card_summary)
        state.decisions = decisions
        state.pending_choices = remaining
        state.open_item = ""
        state.draft_answers = [d for d in state.draft_answers if d.question != pending.question]
        state.draft_index = 0
        turn.audit(
            "developer", "design_choice_recorded",
            {"question": pending.question, "choice": choice, "custom": custom},
        )
        if settled is None:
            if card_summary is None:
                turn.say("assistant", _ask_text(remaining[0]))
            return
        result, pinned = settled
        version = _new_version(
            snap, pinned, result, SETTLE, snap.approach.approach_version + 1, decisions
        )
        insert_approach_version(turn.conn, version, now)
        state.step = "review"
        turn.audit("llm", "approach_settled", _version_details(version))
        turn.say("assistant", "Noted. I settled the plan from your choices:")
        turn.say("assistant", _proposal_text(version, snap.record))


def _ask_for_help(
    settings: Settings, snap: _Snap, question: str, base_revision: int, now: datetime
) -> None:
    """"I need help deciding": the request waits with an open item (rule G5)."""
    with _turn(settings.db_path, snap.request.request_id, base_revision, now) as turn:
        turn.say("developer", HELP_DECIDING_OPTION)
        item = HELP_PREFIX + question
        if turn.state.open_item != item:
            turn.state.open_item = item
            turn.audit("developer", "help_requested", {"question": question})
        turn.say(
            "assistant",
            "Help requested. This request will wait here. You can come back and choose at any "
            "time. (A senior escalation inbox comes in a later phase.)",
        )


def _open_change_box(
    settings: Settings,
    request_id: str,
    base_revision: int,
    now: datetime,
    label: str,
    from_tests: bool,
) -> None:
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", label)
        turn.state.step = "change"
        turn.state.change_from_tests = from_tests
        turn.say("assistant", TEXT_PROMPTS["change"] + ".")


def _scope_refusal_to_senior(
    settings: Settings, snap: _Snap, result: ApproachResult, base_revision: int, now: datetime
) -> bool:
    """Escalation trigger 2b (spec section 7): the plan was refused because it needs a protected
    file or a path outside the allowed folders, and the 3 changes (G9) are used up, so the
    developer cannot change it again. True when the request went to a senior."""
    paths = scope_problem_paths(result.problems)
    if not paths or snap.state.change_count < MAX_CHANGES:
        return False
    request_id = snap.request.request_id
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        triggers = request_triggers(turn.conn, request_id)
        decision = out_of_scope_approach(triggers, paths, snap.state.change_count, MAX_CHANGES)
        open_item = decision.reason
        if not open_escalation(turn.conn, request_id, decision, now, open_item).opened:
            return False
        turn.state.open_item = open_item
        turn.state.step = "escalated"
        turn.audit("system", "escalated", {"step": snap.state.step, "open_item": open_item})
        turn.move_to(STATUS_ESCALATION)
    return True


def _change(
    settings: Settings,
    snap: _Snap,
    text: str,
    base_revision: int,
    generator: LLMClient | None,
    now: datetime,
) -> None:
    """The typed change: one Generator call, then a new approach version (the old one is kept)."""
    problem = change_text_problem(text)
    if problem:
        raise ApproachError(problem)
    typed = text.strip()
    request_id = snap.request.request_id
    pinned = get_rulebook_for_request(settings.db_path, request_id)
    context = _context(pinned, snap, decisions=snap.state.decisions, change_text=typed)
    result = _generate(settings, CHANGE, context, generator)
    if not result.ok:
        if _scope_refusal_to_senior(settings, snap, result, base_revision, now):
            return
        raise ApproachError(
            _failure_text(result, "apply your change", "Nothing was saved. Please try again.")
        )
    from_tests = snap.state.change_from_tests
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        state = turn.state
        turn.say("developer", typed)
        turn.audit(
            "developer", "approach_change_requested",
            {"text": typed, "from_tests": from_tests},
        )
        version = _new_version(
            snap, pinned, result, CHANGE, snap.approach.approach_version + 1, state.decisions
        )
        insert_approach_version(turn.conn, version, now)
        if not from_tests:
            state.change_count += 1
        state.change_from_tests = False
        state.pending_choices = result.reply.design_choices
        state.step = "choices" if state.pending_choices else "review"
        state.limit_reason = ""
        state.open_item = ""
        turn.audit("llm", "approach_changed", _version_details(version))
        turn.say("assistant", "Changed. Here is the new version:")
        turn.say("assistant", _proposal_text(version, snap.record))
        if state.pending_choices:
            turn.say("assistant", _ask_text(state.pending_choices[0]))
        elif state.change_count >= MAX_CHANGES and not from_tests:
            turn.say("assistant", CAP_MESSAGE)


def _accept(
    settings: Settings,
    snap: _Snap,
    reason: str,
    base_revision: int,
    tester: LLMClient | None,
    now: datetime,
    label: str = "",
) -> None:
    """Save 1: the approach is accepted (with the reason if over the file limit). Then the
    Tester writes the test plan (save 2, in _run_tester)."""
    request_id = snap.request.request_id
    clashes = decision_conflicts(snap.record, snap.approach)
    if clashes:  # G23 U5: blocked until the decision and the criterion match
        raise ApproachError(
            f"{clashes[0]} Choose Change something to change the decision, or change the "
            "criterion in Understand. Accept approach stays blocked until they match."
        )
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        state = turn.state
        version = snap.approach.approach_version
        turn.say("developer", reason or label or ACCEPT_APPROACH_OPTION)
        if reason:
            turn.audit(
                "developer", "file_limit_overridden",
                {"reason": reason, "files": len(snap.approach.plan.files),
                 "limit": _policy(settings, request_id).max_files},
            )
        state.accepted_approach_version = version
        state.limit_reason = reason
        state.step = "tests_pending"
        turn.audit("developer", "approach_accepted", {"approach_version": version})
        turn.say(
            "assistant",
            "Approach accepted. The independent Tester is now writing the test plan from your "
            "acceptance criteria. It does not see the file plan or any code.",
        )
    _run_tester(settings, request_id, base_revision + 1, tester, now)


def _run_tester(
    settings: Settings,
    request_id: str,
    base_revision: int,
    tester: LLMClient | None,
    now: datetime,
    say_button: str = "",
) -> None:
    """Save 2 of Accept approach, or the Write the test plan retry: the Tester's plan."""
    snap = _snapshot(settings, request_id, base_revision)
    decisions = snap.state.decisions
    client, error = _tester_client(settings, request_id, PLAN_STEP, tester)
    revision = revision_plan_of(settings.db_path, request_id)
    # Approach lane: None = not that lane, True = same design decisions, so the plan is kept.
    lane_keeps = approach_lane_plan_of(settings.db_path, request_id)
    keeps_plan = lane_keeps is True
    result = None
    # A change that only removed criteria needs no new cases: the Tester is not asked.
    no_new_cases = keeps_plan or (revision is not None and not revision.needs_cases)
    if client is not None and not no_new_cases:
        # Requirement lane: the Tester sees only the new and changed criteria (spec section 5).
        asked = snap.record
        if revision is not None:
            wanted = [c for c in snap.record.acceptance_criteria if c.id in revision.needs_cases]
            asked = snap.record.model_copy(update={"acceptance_criteria": wanted})
        guide = agent_test_guide(
            _policy(settings, request_id), [f.path for f in snap.approach.plan.files]
        )
        result = write_test_plan(client, asked, decisions, snap.developer_text, guide)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        if say_button:
            turn.say("developer", say_button)
        if not no_new_cases and (result is None or not result.ok):
            detail = error or (result.message if result else "") or NOT_REACHABLE
            turn.say(
                "assistant",
                f"The Tester could not write the test plan yet: {detail} "
                "Press Write the test plan to try again.",
            )
            return
        previous = read_latest_plan(turn.conn, request_id)
        if revision is not None:
            # Unchanged criteria keep every case, his "Yours" too; changed and removed lose them.
            old_cases = previous.cases if previous else []
            kept = [c for c in old_cases if c.criterion_id not in revision.dropped]
        elif keeps_plan:
            kept = list(previous.cases)  # the decisions did not change: every case stays
        else:
            kept = [c for c in (previous.cases if previous else []) if c.source == "developer"]
        first = highest_test_number(turn.conn, request_id) + 1
        replies = [] if no_new_cases else result.reply.cases
        model = "" if no_new_cases else result.model
        fresh = [
            TestCase(
                test_id=f"T-{number}", criterion_id=case.criterion_id, given=case.given,
                expect=case.expect, source="tester", new=revision is not None,
            )
            for number, case in enumerate(replies, start=first)
        ]
        cases = sorted([*kept, *fresh], key=lambda c: int(c.test_id.split("-")[1]))
        plan = TestPlanVersion(
            request_id=request_id,
            plan_version=(previous.plan_version + 1) if previous else 1,
            approach_version=turn.state.accepted_approach_version,
            cases=cases,
            source_of_change=(
                "revision" if revision is not None
                else "refine" if lane_keeps is not None
                else "tester_plan"
            ),
            model=model,
        )
        insert_test_plan(turn.conn, plan, now)
        turn.state.step = "tests"
        turn.audit(
            "llm", "test_plan_written",
            {"plan_version": plan.plan_version, "cases": len(cases), "model": model},
        )
        criteria = len({case.criterion_id for case in cases})
        if keeps_plan:
            turn.say(
                "assistant",
                f"The design decisions did not change, so the {len(cases)} test cases stay as "
                "they are. Do you accept the test plan?",
            )
            return
        # F1e (FYI): a case the requirement does not back is not planned, only named.
        not_covered = [] if result is None else result.not_covered
        if not_covered:
            turn.audit("system", "test_case_not_covered", {"count": len(not_covered)})
        fyi = "".join(f"\nFYI, Not covered by the requirement: {text}" for text in not_covered)
        turn.say(
            "assistant",
            f"The Tester wrote {len(cases)} test cases covering {criteria} of "
            f"{len(snap.record.acceptance_criteria)} criteria, in plain language. Is anything "
            f"missing? You can add your own cases.{fyi}",
        )


def _draft_case(
    settings: Settings,
    snap: _Snap,
    text: str,
    base_revision: int,
    tester: LLMClient | None,
    now: datetime,
) -> None:
    problem = case_text_problem(text)
    if problem:
        raise ApproachError(problem)
    _require_case_room(snap)
    typed = text.strip()
    client, error = _tester_client(settings, snap.request.request_id, CASE_STEP, tester)
    if client is None:
        raise ApproachError(f"The Tester could not be set up: {error} Nothing was saved.")
    result = draft_test_case(
        client, snap.record, snap.state.decisions, snap.plan.cases, typed, snap.developer_text
    )
    if not result.ok:
        raise ApproachError(
            _failure_text_plain(result.message, "turn that into a test case")
            + " Nothing was saved. Try again or rephrase it."
        )
    with _turn(settings.db_path, snap.request.request_id, base_revision, now) as turn:
        turn.say("developer", typed)
        if result.case is None:
            # No dead end: back to the tests step, nothing saved (planning decision P4).
            turn.state.step = "tests"
            turn.say("assistant", NO_CRITERION_MESSAGE)
            return
        turn.state.draft_case = result.case
        turn.state.step = "case_check"
        turn.audit(
            "llm", "test_case_drafted",
            {"criterion_id": result.case.criterion_id, "model": result.model},
        )
        turn.say(
            "assistant",
            f"Here is the case I drafted for {result.case.criterion_id}:\n"
            f"Given {result.case.given}. Expect {result.case.expect}.\n"
            "Keep this case or discard it.",
        )


# --- helpers ---


def _snapshot(settings: Settings, request_id: str, base_revision: int) -> _Snap:
    """Read before any AI call. Refused early if the window is out of date. Nothing is written."""
    with open_db(settings.db_path) as conn:
        ensure_approach_tables(conn)
        ensure_audit_table(conn)
        ensure_enhance_tables(conn)
        conn.execute("BEGIN")
        request = _require_open_request(conn, request_id)
        if read_approach_revision(conn, request_id) != base_revision:
            raise StaleRevisionError(STALE_MESSAGE)
        record = read_confirmed_record(conn, request_id, request.version)
        if record is None:
            raise ApproachError("This request is not confirmed yet, so Approach cannot start.")
        net = read_accepted_net(conn, request_id, request.version) if record.kind != "new" else None
        snap = _Snap(
            net=net,
            request=request,
            record=record,
            discovery=read_latest_result(conn, request_id),
            state=read_approach_state(conn, request_id),
            approach=read_latest_approach(conn, request_id),
            plan=read_latest_plan(conn, request_id),
            developer_text="\n".join(
                m.text for m in read_messages(conn, request_id) if m.speaker == "developer"
            ),
        )
    return snap


@contextmanager
def _write_transaction(db_path: Path) -> Iterator[sqlite3.Connection]:
    with open_db(db_path) as conn:
        # Set up tables before taking the lock: setting up a table ends any open transaction.
        ensure_rulebook_tables(conn)
        ensure_audit_table(conn)
        ensure_approach_tables(conn)
        ensure_enhance_tables(conn)
        # Phase 8: Accept test plan may close a requirement-lane Refine and reset the workspace.
        ensure_build_tables(conn)
        ensure_workspace_tables(conn)
        begin_write(conn)
        yield conn


@contextmanager
def _turn(db_path: Path, request_id: str, base_revision: int, now: datetime) -> Iterator[_Turn]:
    """Open one action's transaction, check the revision, and save the state at the end."""
    with _write_transaction(db_path) as conn:
        request = _require_open_request(conn, request_id)
        state = read_approach_state(conn, request_id)
        if state is None or state.revision != base_revision:
            raise StaleRevisionError(STALE_MESSAGE)
        turn = _Turn(conn, request, state, now)
        yield turn
        save_approach_state(conn, turn.state, base_revision, now)


def _require_open_request(conn: sqlite3.Connection, request_id: str) -> Request:
    """For developer actions: refused when the request is handed off (Phase 10)."""
    request = _require_request(conn, request_id)
    refuse_if_locked(conn, request_id)
    return request


def _require_request(conn: sqlite3.Connection, request_id: str) -> Request:
    request = read_request(conn, request_id)
    if request is None:
        raise ApproachError(f"Request {request_id} does not exist.")
    return request


def _require_step(snap: _Snap, *steps: str) -> None:
    step = snap.state.step if snap.state else "start"
    if step not in steps:
        raise ApproachError(_wrong_step_message(snap))


def _wrong_step_message(snap: _Snap) -> str:
    step = snap.state.step if snap.state else "start"
    messages = {
        "start": f"Please press {PROCEED_OPTION} first.",
        "choices": "A design choice is waiting. Please choose an option or type your own answer.",
        "review": (
            f"Please choose {ACCEPT_APPROACH_OPTION} or {HELP_BUTTON}, or type what should "
            f"change and press {CHANGE_OPTION}."
        ),
        "change": "Please type what should change first.",
        "limit_reason": "Please type the reason for the number of files first.",
        "tests_pending": f"Please press {WRITE_PLAN_OPTION}.",
        "tests": (
            f"Please choose {ACCEPT_PLAN_OPTION}, {GO_BACK_OPTION} or {HELP_BUTTON}, or type a "
            f"test case and press {ADD_CASE_OPTION}."
        ),
        "case_text": "Please type your test case first.",
        "case_check": f"Please choose {KEEP_CASE_OPTION} or {DISCARD_CASE_OPTION}.",
        "done": "This request is READY TO BUILD. It cannot be changed in this phase.",
        "escalated": "This request was handed to a senior developer.",
    }
    if snap.state is None and snap.request.status != STATUS_DISCOVERY_CONFIRMED:
        return f"Approach cannot start now: the status is {display_status(snap.request.status)}."
    return messages[step]


def _require_case_room(snap: _Snap) -> None:
    if _developer_cases(snap.plan) >= MAX_DEVELOPER_CASES:
        raise ApproachError(CASE_CAP_MESSAGE)


def _developer_cases(plan: TestPlanVersion | None) -> int:
    return sum(1 for case in plan.cases if case.source == "developer") if plan else 0


def _policy(settings: Settings, request_id: str):
    return get_rulebook_for_request(settings.db_path, request_id).rulebook.policy


def _context(
    pinned: RulebookVersion,
    snap: _Snap,
    decisions: list[ApproachDecision] | None = None,
    change_text: str = "",
) -> ApproachContext:
    return ApproachContext(
        charter=pinned.rulebook.charter,
        record=snap.record,
        discovery=snap.discovery,
        policy=pinned.rulebook.policy,
        previous=snap.approach,
        decisions=decisions or [],
        change_text=change_text,
        net_cases=snap.net.net.cases if snap.net else [],
    )


def _generate(
    settings: Settings, call: str, context: ApproachContext, client: LLMClient | None
) -> ApproachResult:
    """One Generator call. A setup problem becomes a failed result, so it is shown in words."""
    try:
        client = client or get_approach_client(settings, call)
    except (ConfigError, LLMClientError) as error:
        return ApproachResult(None, settings.llm_provider, "", 0, [str(error)], str(error))
    # Phase 10: a senior's guidance goes into this one call, then it is marked used.
    note = take_guidance(settings.db_path, context.record.request_id, USED_APPROACH)
    known = "" if context.record.kind == "new" else (
        background_facts(settings, context.record.request_id)
    )
    return generate_approach(
        client, call, replace(context, senior_guidance=note, background=known)
    )


def _tester_client(
    settings: Settings, request_id: str, step: str, client: LLMClient | None
) -> tuple[LLMClient | None, str]:
    try:
        if client:
            return client, ""
        # One request, one version: the Tester plans on the model pinned for this request (11-21).
        model = _policy(settings, request_id).tester_model
        return get_tester_client(settings, step, model), ""
    except (ConfigError, LLMClientError) as error:
        return None, str(error)


def _new_version(
    snap: _Snap,
    pinned: RulebookVersion,
    result: ApproachResult,
    call: str,
    number: int,
    decisions: list[ApproachDecision],
    source: str | None = None,
) -> ApproachVersion:
    # Phase 8 passes "revision" or "refine"; the calls of Phase 4 keep their own names.
    source = source or {PROPOSE: "proposal", SETTLE: "settled", CHANGE: "change"}[call]
    warnings, zones = compute_warnings(
        result.reply, pinned.rulebook.policy, snap.discovery, snap.record.destructive
    )
    return ApproachVersion(
        request_id=snap.request.request_id,
        approach_version=number,
        source=source,
        record_version=snap.record.version,
        rulebook_version=pinned.version_number,
        discovery_round=snap.discovery.round,
        plan=result.reply,
        decisions=decisions,
        warnings=warnings,
        zones_touched=zones,
        model=result.model,
        index_build=current_build(),
    )


def _version_details(version: ApproachVersion) -> dict:
    return {
        "approach_version": version.approach_version,
        "files": len(version.plan.files),
        "warnings": len(version.warnings),
        "model": version.model,
        **trimmed_audit(version.plan),
    }


def _gate(conn: sqlite3.Connection, request: Request, state: ApproachState | None):
    request_id = request.request_id
    confirmed_round = confirmed_discovery_round(conn, request_id)
    round_version = confirmed_round_record_version(conn, request_id, confirmed_round)
    return compute_gate(
        read_confirmed_record(conn, request_id, request.version),
        request.version,
        read_latest_approach(conn, request_id),
        count_rounds(conn, request_id),
        confirmed_round,
        state,
        read_latest_plan(conn, request_id),
        round_version,
        # Phase 9: read for every request; compute_gate only asks for it when the kind is not new.
        net_accepted=read_accepted_net(conn, request_id, request.version) is not None,
        kept_round_covers_request=discover_skip_covers(
            conn, request_id, round_version, request.version
        ),
    )


def _say(
    conn: sqlite3.Connection, request_id: str, speaker: Speaker, text: str, now: datetime
) -> None:
    add_message(conn, request_id, speaker, text, now)


def _failure_text(result: ApproachResult, what: str, closing: str = "") -> str:
    """The failure line. A caller with its own last sentence passes it as `closing`, so the
    standard "Press Try again" footer is not said twice."""
    message = result.message
    if closing:
        message = message.removesuffix(REJECTED_FOOTER).rstrip()
    return _failure_text_plain(message, what) + (f" {closing}" if closing else "")


def _failure_text_plain(message: str, what: str) -> str:
    return f"I couldn't {what}. {message or NOT_REACHABLE}"


def _proposal_text(version: ApproachVersion, record: RequestRecord | None = None) -> str:
    text = _proposal_core(version)
    clashes = decision_conflicts(record, version) if record else []
    if clashes:  # G23 U5: said now, so he is not surprised when Accept approach refuses
        text += f"\n{clashes[0]} Accept approach stays blocked until they match."
    return text


def _proposal_core(version: ApproachVersion) -> str:
    files = len(version.plan.files)
    noun = "code file" if files == 1 else "code files"
    text = (
        f"Approach v{version.approach_version}: {files} {noun} plus the tests, which the Tester "
        f"writes. {version.plan.summary}"
    )
    if version.plan.design_choices:
        text += " One design choice needs you. See the Approach tab."
    else:
        text += " Please check the Approach tab."
    return text


def _ask_text(choice) -> str:
    # The chat has no hover, so a cut question or impact shows its full text here (G7, L3).
    question = choice.full_text.get("question", choice.question)
    impact = choice.full_text.get("impact", choice.impact)
    return f"Design choice: {question}\n{impact}\nChoose below, or type your own answer."


def _detail_for(pending, text: str) -> str | None:
    """The full option text for a label or detail (pressed or typed); None = not an option."""
    for number, (label, detail) in enumerate(
        zip(pending.button_labels(), pending.options, strict=True), start=1
    ):
        if text in (label, detail):
            return pending.full_text.get(f"option_{number}", detail)
    return None


def _option_hints(state: ApproachState | None) -> dict[str, str]:
    """Button label -> the uncut option text (the cut one when nothing was cut)."""
    if state is None or not state.pending_choices:
        return {}
    pending = state.pending_choices[0]
    return {
        label: pending.full_text.get(f"option_{number}", detail)
        for number, (label, detail) in enumerate(
            zip(pending.button_labels(), pending.options, strict=True), start=1
        )
    }


def _screen_for(
    step: str,
    state: ApproachState | None,
    failed: bool,
    approach: ApproachVersion | None,
    developer_cases: int = 0,
) -> tuple[list[tuple[str, str]], str, str]:
    """The buttons, the text box prompt and a note for one step (spec section 1 table, and the
    Phase 6 fixes section 2 table). A capped box has no prompt: it is shown disabled with the
    cap message (the note)."""
    capped = state is not None and state.change_count >= MAX_CHANGES
    change = [] if capped else [(CHANGE_KEY, CHANGE_OPTION)]
    note = CAP_MESSAGE if capped and step in ("review", "limit_reason") else ""
    prompt = TEXT_PROMPTS.get(step, "")
    if step == "start":
        if failed:
            return [(START_KEY, TRY_AGAIN_OPTION)], "", START_FAILED_NOTE
        # Only a request saved before Approach started by itself is ever here without a failure.
        return [(START_KEY, PROCEED_OPTION)], "", START_LEGACY_NOTE
    if step == "choices":
        pending = state.pending_choices[0] if state and state.pending_choices else None
        if pending is None:
            return [], "", ""
        # G17 A1: the page draws the question card over these and blocks them (they stay for the
        # engine and for windows opened before G17)
        buttons = [(CHOOSE_KEY, label) for label in pending.button_labels()]
        return [*buttons, (DECIDE_HELP_KEY, HELP_DECIDING_OPTION)], prompt, ""
    if step == "review":
        return (
            [(ACCEPT_KEY, ACCEPT_APPROACH_OPTION), (HELP_KEY, HELP_BUTTON)],
            "" if capped else TYPING_PROMPTS["review"],
            note,
        )
    if step == "limit_reason":
        return [*change, (HELP_KEY, HELP_BUTTON)], prompt, note
    if step == "criterion_confirm":  # G28 C1
        go = (GO_UNDERSTAND_KEY, GO_UNDERSTAND_OPTION)
        return [go, (CRITERION_CANCEL_KEY, CRITERION_CANCEL_OPTION)], "", ""
    if step == "tests_pending":
        return [(WRITE_PLAN_KEY, WRITE_PLAN_OPTION), (HELP_KEY, HELP_BUTTON)], "", ""
    if step == "tests":
        case_capped = developer_cases >= MAX_DEVELOPER_CASES
        return (
            [
                (ACCEPT_PLAN_KEY, ACCEPT_PLAN_OPTION),
                (CHANGE_APPROACH_KEY, GO_BACK_OPTION),
                (HELP_KEY, HELP_BUTTON),
            ],
            "" if case_capped else TYPING_PROMPTS["tests"],
            CASE_CAP_MESSAGE if case_capped else "",
        )
    if step == "case_check":
        return [(KEEP_KEY, KEEP_CASE_OPTION), (DISCARD_KEY, DISCARD_CASE_OPTION)], "", ""
    return [], prompt, ""
