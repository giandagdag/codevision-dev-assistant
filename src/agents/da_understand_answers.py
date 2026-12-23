"""Fix G12 Q3/Q4: the popup's answers become one chat message and one rule check.

Like a 5250 batch of panel entries: the developer fills the whole list one question at a time, and
only on the last Finish does the program apply everything and run its check, once. Each Next saves
that one answer on the session; the AI is not asked until the end.
"""

import re
from dataclasses import replace
from datetime import UTC, datetime

from agents import da_understand_advice as advice
from agents import da_understand_rules as rules
from agents.da_advice_reword import new_wording
from agents.da_gap_answer import UNREADABLE_LINE, plain_gap_answer
from agents.da_llm_client import LLMClient
from agents.da_merge_criteria import MergeProposal, failed_merge, propose_merge
from agents.da_package_question import BUILD_ASK
from agents.da_purpose import PURPOSE_CHOICES, PURPOSE_QUESTION
from agents.da_question_popup import (
    ADD_CRITERION,
    ADD_TO_OUTPUTS,
    ADVICE,
    ASK_SENIOR,
    CONFLICT,
    DECISION,
    GAP,
    MERGE_CRITERION,
    NOT_NEEDED,
    OWN_ANSWER,
    PACKAGE,
    PICK_OPTIONS,
    REPLACE_CRITERION,
    USE_ALTERNATIVE_PREFIX,
    USE_OUTPUT_PREFIX,
    USE_WORDING,
    Question,
    answer_for,
    asked_help,
    find_question,
    full_list_question,
    install_label,
    is_install_conflict,
    pair_target,
    popup_questions,
    recommended_label,
    save_answer,
)
from agents.da_rule_conflicts import LIMIT_CASE, logic_pair, unlisted_value
from agents.da_understand_checks import refresh_scope_conflicts
from agents.da_understand_flow import (
    CUSTOM_ANSWER_LIMIT,
    CUSTOM_TOO_LONG,
    DECISION_NOT_APPLIED,
    DECISION_STEP,
    HELP_PREFIX,
    _accept_developer_text,
    _advance,
    _advice_audit,
    _apply_result,
    _audit_failure,
    _check_rules,
    _interpret,
    _load_session,
    _run_gate,
    _store_rule_check,
    _turn,
    get_understand_view,
    open_exception,
    open_help,
    open_install,
)
from configs.da_config import Settings
from da_logging import get_logger
from db_table_functions.db_tbl_da_understand import UnderstandError, get_session
from pydantic_classes.da_models import STATUS_ESCALATION
from pydantic_classes.da_request_record_models import (
    Decision,
    QuestionAnswer,
    RequestRecord,
    UnderstandSession,
    UnderstandView,
)
from pydantic_classes.da_rule_conflict_models import RuleConflict

logger = get_logger(__name__)

ANSWERS_HEAD = "Your answers:"
ALREADY_COVERED = "{id} already covers this"
PICK_FIRST = "Please pick a criterion from the list first."
PICK_TAKEN = "{id} cannot be picked here: an earlier answer uses it. Pick another one."
ONLY_SUCCESS = "{id} is the only success case. Pick another one."
NOT_FOUND = "That question is not open any more. Please reload the page."


def card_questions(session: UnderstandSession) -> list[Question]:
    """Fix G36 C1/C5: the popup's questions, where each gap card knows the criteria list as it is
    after the earlier saved answers: whether it is full, and which criteria can still be picked."""
    questions = popup_questions(session)
    if not any(q.kind == GAP for q in questions):
        return questions
    # A senior's approval (RX-n) is stored by ID, so it would silently count for a new text
    # (Gian, #219): such a criterion is never offered.
    taken = {criterion for criterion, _ in rules.excepted_pairs(session.record)}
    record, now, shown = session.record, datetime.now(UTC), []
    for question in questions:
        if question.kind == GAP:
            picks = tuple(c for c in record.acceptance_criteria if c.id not in taken)
            question = replace(question, picks=picks)
            if rules.criteria_full(record):
                question = full_list_question(question)
        shown.append(question)
        answer = answer_for(session, question)
        if answer is None or question.kind == DECISION or asked_help(session, question):
            continue
        if question.kind == ADVICE:  # its new wording is written into these at Finish
            taken |= {item.about for item in advice.group_by_key(session, question.key)}
        try:
            after, _, senior = _apply_one(session, record, question, answer, True, now)
        except UnderstandError:
            continue  # that card says it itself, at the next Next
        if question.kind == GAP:
            taken |= _changed_criteria(record, after)
        taken |= {senior[0].criterion} if senior else set()
        record = after
    return shown


def _require_questions(session: UnderstandSession) -> list[Question]:
    questions = card_questions(session)
    if not questions:
        raise UnderstandError(NOT_FOUND)
    return questions


class CardProblem(UnderstandError):
    """Fix G36 B2: an answer that cannot be applied, with the key of its question."""

    def __init__(self, key: str, message: str):
        super().__init__(message)
        self.key = key


def _first_misfit(
    session: UnderstandSession, questions: list[Question], index: int
) -> CardProblem | None:
    """Fix G36 B2: test-build the answers up to card `index`, nothing is saved. The first one that
    cannot be applied, or None. Only on the last card must every question have an answer."""
    last = index == len(questions) - 1
    given = [q for q in questions[: index + 1] if last or answer_for(session, q)]
    try:
        _build(session, given, trial=True)
    except CardProblem as problem:
        return problem
    return None


def popup_next(
    settings: Settings,
    request_id: str,
    option: str,
    text: str,
    base_revision: int,
    client: LLMClient | None = None,
    now: datetime | None = None,
    key: str = "",
    pick: str = "",
) -> UnderstandView:
    """Save the answer to the question on screen (found by its `key`, G13 Q1). Without an option
    the recommended one counts (Q2). On the last one, apply all the answers. `pick` is the
    criterion to replace or merge with (G36 C2, C3)."""
    now = now or datetime.now(UTC)
    session = _load_session(settings.db_path, request_id, base_revision)
    questions = _require_questions(session)
    index = find_question(questions, key, session.popup_index)
    if index < 0:
        raise UnderstandError(NOT_FOUND)
    option = option or recommended_label(questions[index])
    text = text.strip()
    if text:
        text = _accept_developer_text(text)  # same checks as any message (R8, R9)
    # A dry run first, so a bad answer is refused here, before anything is saved: the window's
    # revision then stays right and the developer fixes the answer in the same popup.
    trial = session.model_copy(deep=True)
    problem = save_answer(trial, questions[index], option, text, pick)
    if problem:
        raise UnderstandError(problem)
    packages = questions[0].kind == PACKAGE  # K3: asked after a build stopped, nothing else open
    misfit = None if packages else _first_misfit(trial, questions, index)
    if misfit is not None and misfit.key == questions[index].key:
        raise misfit  # G36 B2: shown on this card, nothing is saved
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        problem = save_answer(turn.session, questions[index], option, text, pick)
        if problem:
            raise UnderstandError(problem)
        turn.session.popup_index = min(index + 1, len(questions) - 1)
        turn.session.popup_error = ""
        if misfit is not None:  # G36 B4: an earlier answer no longer fits: open that card
            turn.session.popup_index = find_question(questions, misfit.key, 0)
            turn.session.popup_error = str(misfit)
        turn.session.last_changed_fields = []
    if misfit is not None or index < len(questions) - 1:
        return get_understand_view(settings, request_id)
    if packages:
        return _apply_packages(settings, request_id, base_revision + 1, now)
    return _apply_answers(settings, request_id, base_revision + 1, client, now)


def _apply_packages(
    settings: Settings, request_id: str, base_revision: int, now: datetime
) -> UnderstandView:
    """G13 K3 Finish: an alternative becomes a note for the Builder, "Ask to install" opens the
    Admin item, "I need help" joins the help item. A question left on help stays open."""
    session = _load_session(settings.db_path, request_id, base_revision)
    questions = _require_questions(session)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        left = []
        for issue, question in zip(session.package_issues, questions, strict=True):
            given = answer_for(session, question)
            if asked_help(session, question):
                open_help(turn, question.text, given.text)
                left.append(issue)
            elif given.option.startswith(USE_ALTERNATIVE_PREFIX):
                turn.session.package_choices.append(
                    f"Use {issue.alternative} instead of {issue.name}: {issue.name} is not "
                    "installed on the server."
                )
                turn.say("developer", f"Use {issue.alternative} instead of {issue.name}.")
                turn.audit("developer", "package_alternative_chosen", {"package": issue.name})
            else:
                turn.session.package_choices = [  # an old "use X instead" no longer applies
                    n for n in turn.session.package_choices if f" instead of {issue.name}:" not in n
                ]
                conflict = RuleConflict(BUILD_ASK, f"LIB:{issue.name}", "not installed", "")
                open_install(turn, conflict, given.text)
        turn.session.package_issues = left
        turn.session.question_answers, turn.session.popup_index = [], 0
        turn.session.popup_open = bool(left)
    return get_understand_view(settings, request_id)


def merge_proposal(
    settings: Settings, request_id: str, key: str, pick: str, client: LLMClient | None = None
) -> MergeProposal:
    """Fix G36 C3: what the card shows when Merge is picked. Saves nothing and holds no lock: the
    developer's Next saves it. Any failure gives him the old text to edit (C3c)."""
    session = get_session(settings.db_path, request_id)
    question = next((q for q in card_questions(session) if q.key == key), None) if session else None
    gap = next((g for g in rules.open_gaps(session) if f"{GAP}:{g.case}" == key), None) \
        if question is not None else None  # fmt: skip
    if gap is None or not question.picks:
        raise UnderstandError(NOT_FOUND)
    try:
        return propose_merge(settings, request_id, gap, question.picks, pick, client)
    except Exception as error:  # noqa: BLE001  the card must never stay on "Merging..."
        logger.warning("Merge: an unexpected %s", type(error).__name__)  # never the request's words
        return failed_merge(question.picks, pick)


def popup_back(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> UnderstandView:
    now = now or datetime.now(UTC)
    _require_questions(_load_session(settings.db_path, request_id, base_revision))
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.session.popup_index = max(turn.session.popup_index - 1, 0)
        turn.session.popup_error = ""
        turn.session.last_changed_fields = []
    return get_understand_view(settings, request_id)


def _apply_answers(
    settings: Settings,
    request_id: str,
    base_revision: int,
    client: LLMClient | None,
    now: datetime,
) -> UnderstandView:
    """All answers in one go: one chat message, the record changed, one rule check, the gate."""
    session = _load_session(settings.db_path, request_id, base_revision)
    questions = _require_questions(session)
    plain, words, unreadable = _resolve_plain_gaps(settings, session, questions, client)
    record, lines, seniors = _build(plain, questions, now, words)
    picked = _picked_criteria(session, questions, record)
    helped = [q for q in questions if asked_help(session, q)]
    answered = [q for q in questions if q not in helped]
    record, settled, events, failed = _apply_advice(settings, session, record, answered, client)
    decided = [q for q in answered if q.kind == DECISION]
    # F1: every decision answer goes to the Understand AI in ONE call, with no lock held.
    result = _interpret_decisions(settings, session, record, decided, client) if decided else None
    final = refresh_scope_conflicts(result.record) if result is not None and result.ok else record
    checked = _check_rules(settings, session.model_copy(update={"record": final}), client)
    with _turn(settings.db_path, request_id, base_revision, now) as turn:
        turn.say("developer", "\n".join([ANSWERS_HEAD, *lines]))
        turn.session.record = record
        history = _with_replaced(session.record, record, turn.session)
        ids = {pick for _, _, pick in picked}
        # G36 C7: a picked criterion is a new one now: its old results and its Undo are gone
        turn.session.replaced_results = {k: v for k, v in history.items() if k not in ids}
        turn.session.auto_rewords = [
            a for a in turn.session.auto_rewords if a.criterion not in ids
        ]  # fmt: skip
        turn.session.pending_decisions = [
            p for p in turn.session.pending_decisions
            if f"{DECISION}:{p.question}" not in {q.key for q in decided}
        ]  # fmt: skip
        turn.session.decisions_announced = max(0, turn.session.decisions_announced - len(decided))
        carried = _changed(record, session.record)
        turn.session.question_answers, turn.session.popup_index = [], 0
        turn.session.popup_open = False
        turn.audit("developer", "popup_answers_applied", {"questions": len(questions)})
        for event, number, pick in picked:  # C8: the ID and the gap number, never the words
            turn.audit("developer", event, {"criterion": pick, "gap": number})
        turn.session.advice_open = [i for i in turn.session.advice_open if i not in settled]
        for event, item in events:
            _advice_audit(turn, event, item)
        for item in failed:  # G25 A3: say why; the question returns once without Switch
            again = advice.question_key(item) in session.advice_failed
            line = advice.RETRY_FAILED if again else advice.SWITCH_FAILED
            turn.say("assistant", line.format(suggest=item.suggest, about=item.about))
            if again:  # a second failure: not offered again
                turn.session.advice_open = [
                    i for i in turn.session.advice_open
                    if advice.question_key(i) != advice.question_key(item)
                ]  # fmt: skip
            elif advice.question_key(item) not in turn.session.advice_failed:
                turn.session.advice_failed.append(advice.question_key(item))
        if unreadable:
            turn.say("assistant", UNREADABLE_LINE)
        answered = {a.key: a for a in session.question_answers}
        for question in decided:
            given = answered[question.key]
            details = {"question": question.text, "choice": _choice_of(given),
                       "custom": given.option == OWN_ANSWER}  # fmt: skip
            turn.audit("developer", "decision_recorded", details)
        for conflict, reason in seniors:
            ask = open_install if is_install_conflict(conflict) else open_exception
            ask(turn, conflict, reason)
        for question in helped:  # one Inbox item holds these and the exceptions above
            open_help(turn, question.text, answer_for(session, question).text)
        if result is not None and result.ok:
            _apply_result(turn, result)
            carried += [f for f in turn.session.last_changed_fields if f not in carried]
        elif result is not None:
            turn.say("assistant", DECISION_NOT_APPLIED)
            _audit_failure(turn, DECISION_STEP, result)
        turn.session.last_changed_fields = carried
        # G36 D2: the check that asked these gaps found a full list, and every one is answered
        if (
            rules.criteria_full(session.record)
            and any(q.kind == GAP for q in questions)
            and not any(q.kind == GAP for q in helped)
        ):
            turn.session.full_gap_round_done = True
        _store_rule_check(turn, *checked)
        if turn.request.status != STATUS_ESCALATION:
            _advance(turn) if decided else _run_gate(turn)
    return get_understand_view(settings, request_id)


def _changed_criteria(old: RequestRecord, new: RequestRecord) -> set[str]:
    """The IDs of the criteria that are new or have another text."""
    return {c.id for c in new.acceptance_criteria if c not in old.acceptance_criteria}


def _picked_criteria(
    session: UnderstandSession, questions: list[Question], record: RequestRecord
) -> list[tuple[str, int, str]]:
    """Fix G36 C8: (audit event, gap number, criterion ID) for every Replace and Merge that really
    changed its criterion in the new `record`."""
    events = {REPLACE_CRITERION: "criterion_replaced", MERGE_CRITERION: "criterion_merged"}
    changed = _changed_criteria(session.record, record)
    given = [(number, answer_for(session, q)) for number, q in enumerate(questions, 1)]
    return [
        (events[a.option], number, a.criterion)
        for number, a in given if a.option in events and a.criterion in changed
    ]  # fmt: skip


def _with_replaced(old: RequestRecord, new: RequestRecord, session) -> dict[str, list[str]]:
    """G13 L2: the session's history plus every criterion "then" this answer replaced."""
    history = {k: list(v) for k, v in session.replaced_results.items()}
    now_then = {c.id: c.then for c in new.acceptance_criteria}
    for item in old.acceptance_criteria:
        if item.id in now_then and now_then[item.id] != item.then:
            history.setdefault(item.id, []).append(item.then)
    return history


def _changed(new: RequestRecord, old: RequestRecord) -> list[str]:
    return [n for n in RequestRecord.model_fields if getattr(new, n) != getattr(old, n)]


def _interpret_decisions(settings, session, record, decided: list[Question], client):
    """The one Understand AI call for all decision answers (F1). The questions and answers are
    joined into one question text and one answer text."""
    answers = {a.key: a for a in session.question_answers}
    asked = "\n".join(q.text for q in decided)
    given = "\n".join(f"{q.text} {_choice_of(answers[q.key])}" for q in decided)
    waiting = [p for p in session.pending_decisions if f"{DECISION}:{p.question}" not in answers]
    shown = session.model_copy(update={"record": record, "pending_decisions": waiting})
    return _interpret(settings, shown, DECISION_STEP, asked, given, client)


def _resolve_plain_gaps(settings, session, questions: list[Question], client):
    """P7-1: own gap answers in plain words become a criterion or a Not needed reason (one AI call
    each). Returns a copy of the session with those answers rewritten, the developer's own words
    by question key, and how many replies could not be read."""
    answers = {a.key: a for a in session.question_answers}
    changed, words, unreadable = {}, {}, 0
    for question in (q for q in questions if q.kind == GAP):
        given = answers.get(question.key)
        if given is None or given.option != OWN_ANSWER or rules.is_given_when_then(given.text):
            continue
        if question.case == LIMIT_CASE:  # G23 U4: numbers, not a criterion; _apply_gap writes them
            continue
        kind, criterion = plain_gap_answer(
            settings, question.case, question.text, given.text, client
        )  # fmt: skip
        unreadable += kind == "unreadable"
        words[question.key] = given.text
        if kind == "criterion":
            changed[question.key] = given.model_copy(update={"text": criterion})
        else:  # Not needed: the answer stays as the reason (the same fallback when unreadable)
            changed[question.key] = given.model_copy(update={"option": NOT_NEEDED})
    kept = [changed.get(a.key, a) for a in session.question_answers]
    return session.model_copy(update={"question_answers": kept}), words, unreadable


def _build(
    session: UnderstandSession,
    questions: list[Question],
    now: datetime | None = None,
    words: dict[str, str] | None = None,
    trial: bool = False,
):
    """The record after every answer, the chat lines, and the senior asks. Raises before any save
    when an answer cannot be applied. `words` holds the developer's own plain words by key.
    `trial` is the test build at Next: plain words are not a criterion yet, but take its place."""
    record, lines, seniors = session.record, [], []
    now = now or datetime.now(UTC)
    for number, question in enumerate(questions, 1):
        answer = answer_for(session, question)
        if answer is None:
            raise UnderstandError(NOT_FOUND)
        if asked_help(session, question):  # not an answer: nothing is applied (G13 Q4)
            lines.append(f"{_label(question, number)}: I need help")
            continue
        try:
            if question.kind == DECISION:
                record, line, senior = _apply_decision(record, question, answer, now)
            else:
                record, line, senior = _apply_one(session, record, question, answer, trial, now)
        except UnderstandError as error:
            raise CardProblem(question.key, str(error)) from error
        if words and question.key in words:  # "Gap 3: <your words> → AC-11: ..."
            line = line.replace(" → ", f": {words[question.key]} → ", 1)
        lines.append(f"{_label(question, number)}: {line}")
        seniors += [senior] if senior else []
    return record, lines, seniors


def _label(question: Question, number: int) -> str:
    names = {CONFLICT: "Conflict", GAP: "Gap", DECISION: "Decision", ADVICE: "Advice"}
    kind = names.get(question.kind, "Question")
    return f"{kind} {number}"


def _choice_of(answer) -> str:
    """The typed text only counts for "My own answer"; a box left filled under a listed option
    is ignored (the text box keeps its value when it is hidden)."""
    return answer.text if answer.option == OWN_ANSWER else answer.option


def _apply_decision(record: RequestRecord, question: Question, answer, now: datetime):
    """One decision answer becomes a Decision on the record (the purpose answer also fills its
    field). The Summary itself is updated by the one AI call that follows."""
    question_text = question.key.removeprefix(f"{DECISION}:")
    choice = _choice_of(answer)
    if len(choice) > CUSTOM_ANSWER_LIMIT:
        raise UnderstandError(CUSTOM_TOO_LONG)
    help_item = HELP_PREFIX + question_text
    decision = Decision(question=question_text, choice=choice, decided_at=now)
    values = record.model_dump() | {
        "decisions": [*record.decisions, decision],
        "open_items": [i for i in record.open_items if i != help_item],
    }
    new = RequestRecord.model_validate(values)
    if question_text == PURPOSE_QUESTION:
        new = new.model_copy(update={"output_consumer": PURPOSE_CHOICES[choice]})
    return new, f"{question_text} → {choice}", None


def _apply_advice(settings, session, record, questions: list[Question], client):
    """G13 Q3: the Switch and Keep answers. Switch asks the AI for the new wording (one call each,
    no lock held); a failed one leaves that advice open. Returns the new record, the advice that
    is settled, the audit events, and how many Switch calls failed."""
    answers = {a.key: a for a in session.question_answers}
    settled, events, failed = [], [], []
    for question in (q for q in questions if q.kind == ADVICE):
        answer = answers[question.key]
        for item in advice.group_by_key(session, question.key):  # A1: every place of the group
            own = answer.option == OWN_ANSWER  # G25: his typed text replaces the sentence
            if own or answer.option.startswith(advice.SWITCH_PREFIX):
                used = item.model_copy(update={"suggest": answer.text.strip()}) if own else item
                wording = used.suggest if own else new_wording(settings, record, item, client)
                try:
                    record, _ = rules.with_wording(
                        record, RuleConflict(item.about, "", "", wording)
                    )
                except ValueError:  # no wording came back, or the place is gone
                    failed.append(used)
                    continue
                note = advice.note_line(record, used, "switched")
                events.append(("advice_switched", used))
            else:
                note = advice.note_line(record, item, "kept", answer.text)
                events.append(("advice_kept", item))
            record = record.model_copy(update={"advice_notes": [*record.advice_notes, note]})
            settled.append(item)
    return record, settled, events, failed


def _apply_one(
    session, record, question: Question, answer: QuestionAnswer, trial: bool, now: datetime
):
    """(new record, the line for the message, (conflict, reason) when a senior is asked)."""
    option, text = answer.option, answer.text
    if question.kind == ADVICE:  # the record changes later, in _apply_advice (it needs the AI)
        return record, f"{question.key.split(':', 1)[1]} → {option}", None
    if question.kind == CONFLICT:
        return _apply_conflict(session, record, question, option, text)
    return _apply_gap(session, record, question, option, text, trial, now, answer.criterion)


def _apply_conflict(session, record, question: Question, option: str, text: str):
    found = {f"{CONFLICT}:{c.criterion}:{c.rule}": c for c in rules.open_conflicts(session)}
    conflict = found.get(question.key)
    if conflict is None:
        raise UnderstandError(NOT_FOUND)
    if option == ASK_SENIOR or option == install_label(conflict):
        text = text[:500]  # ExceptionAsk.reason allows 500; the old path cuts the same way
        who = "an Admin to install" if option != ASK_SENIOR else "a senior"
        return record, f"{conflict.criterion} → Ask {who}: {text}", (conflict, text)
    if option == ADD_TO_OUTPUTS:  # G23 U1: the criterion is right, the Outputs list was short
        value = unlisted_value(record, conflict.criterion)
        listed = f"{record.outputs}, '{value}'" if record.outputs.strip() else f"'{value}'"
        record = record.model_copy(update={"outputs": listed})
        return record, f"{conflict.criterion} → {option}: '{value}'", None
    pair = logic_pair(record, conflict)
    target = pair_target(conflict, pair, option) if pair else None
    if target:  # G23 U2: the picked result goes into the other criterion
        conflict = replace(conflict, criterion=target[0], fix=target[1])
    use = bool(target) or option == USE_WORDING or option.startswith(USE_OUTPUT_PREFIX)
    chosen = conflict if use else replace(conflict, fix=text)
    try:
        record, _ = rules.with_wording(record, chosen)
    except ValueError as error:
        raise UnderstandError(str(error)) from error
    return record, f"{conflict.criterion} → {option}: {chosen.fix}", None


def _apply_gap(
    session, record, question: Question, option: str, text: str, trial: bool = False,
    now: datetime | None = None, pick: str = "",
):  # fmt: skip
    gap = next((g for g in rules.open_gaps(session) if f"{GAP}:{g.case}" == question.key), None)
    if gap is None:
        raise UnderstandError(NOT_FOUND)
    if option in PICK_OPTIONS:
        return _apply_pick(record, question, option, text, pick, trial)
    if gap.case == LIMIT_CASE and option == OWN_ANSWER:  # G23 U4: his numbers go into the inputs
        if not re.search(r"\d", text):
            raise UnderstandError("Please give the number or numbers for the limit.")
        inputs = f"{record.inputs}\nLimit: {text.strip()}".strip()
        return record.model_copy(update={"inputs": inputs}), f"{gap.case} → Limit: {text}", None
    if trial and option == OWN_ANSWER and not rules.is_given_when_then(text):
        # G36 B3: the AI may turn these words into a criterion at Finish, so they take one place
        text = f"Given {gap.case}, when the answer is read, then it takes one place"
    if option == OWN_ANSWER and not rules.is_given_when_then(text):
        option = NOT_NEEDED  # P7-1 fallback: plain words nobody could turn into a criterion
    if option == NOT_NEEDED:
        record, _ = rules.with_not_needed(record, gap, text, now or datetime.now(UTC))
        return record, f"{gap.case} → Not needed: {text}", None
    chosen = gap if option == ADD_CRITERION else replace(gap, suggested_criterion=text)
    covered = rules.duplicate_of(record, chosen.suggested_criterion)
    if covered:  # Q5: never the same criterion twice
        return record, f"{gap.case} → {ALREADY_COVERED.format(id=covered)}", None
    try:
        record = rules.with_gap_criterion(record, chosen)
    except ValueError as error:
        raise UnderstandError(str(error)) from error
    kind = "Add" if option == ADD_CRITERION else OWN_ANSWER
    return record, f"{gap.case} → {kind}: {chosen.suggested_criterion}", None


def _apply_pick(
    record: RequestRecord, question: Question, option: str, text: str, pick: str, trial: bool
):
    """Fix G36 C2 to C6: this text takes the place of the picked criterion, with the same ID."""
    if not pick:
        raise UnderstandError(PICK_FIRST)
    if pick not in {c.id for c in question.picks}:
        raise UnderstandError(PICK_TAKEN.format(id=pick))
    replaced = option == REPLACE_CRITERION
    if replaced and rules.only_success(record, pick):
        raise UnderstandError(ONLY_SUCCESS.format(id=pick))
    covered = rules.duplicate_of(record, text)
    if covered and not trial:
        # the AI wrote the same criterion from an own answer at Finish, and Finish never refuses
        return record, f"{question.case} → {ALREADY_COVERED.format(id=covered)}", None
    problem = rules.criterion_text_problem(record.acceptance_criteria, text)
    if problem:
        raise UnderstandError(problem)
    old = next(c for c in record.acceptance_criteria if c.id == pick)
    record = rules.with_new_text(record, pick, text, "failure" if replaced else old.kind)
    done = "Replaced" if replaced else "Merged into"
    return record, f"{question.case} → {done} {pick}: {text}", None
