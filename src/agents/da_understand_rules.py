"""Fix G9 U5: what the rule check means for the Understand screen. Plain code, no AI, no database.

The flow (da_understand_flow) runs the check and saves its result on the session. This module only
reads that result: the lines that block Confirm, the buttons, and what a button changes.
"""

import re
from collections.abc import Sequence
from datetime import datetime

from agents.da_rule_check_agent import COULD_NOT_RUN
from agents.da_rule_conflicts import (
    LIMIT_CASE,
    LOGIC,
    SUMMARY,
    is_either_or,
    is_pure_reword,
    record_fingerprint,
    same_criterion,
)
from agents.da_understand_checks import is_vague_then
from pydantic_classes.da_request_record_models import (
    GAP_QUESTION_PREFIX,
    LIST_ITEM_LIMIT,
    LIST_LENGTH_LIMIT,
    NOT_NEEDED_LINE,
    AcceptanceCriterion,
    AutoReword,
    CriterionKind,
    Decision,
    RequestRecord,
    UnderstandSession,
)
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict

USE_WORDING_PREFIX = "Use the suggested wording "  # then the conflict's number
CHANGE_MYSELF_PREFIX = "Change it myself "  # then the conflict's number
ASK_EXCEPTION_PREFIX = "Ask for an exception "  # then the number; the box holds the reason
EXCEPTION_MIN_CHARS = 10
EXCEPTION_NEEDS_REASON = (
    f"Type the reason in the box first (at least {EXCEPTION_MIN_CHARS} characters), "
    "then press Ask for an exception."
)
TRY_AGAIN_OPTION = "Try again"
ADD_CRITERION_PREFIX = "Add this criterion "  # then the gap's number
NOT_NEEDED_PREFIX = "Not needed "  # then the number; the box holds the reason
NOT_NEEDED_NEEDS_REASON = (
    f"Type the reason in the box first (at least {EXCEPTION_MIN_CHARS} characters), "
    "then press Not needed."
)
NO_CRITERION_MESSAGE = "This gap has no usable criterion. Please change it yourself."
FULL_LIST_MESSAGE = (  # Fix G36 B1
    f"The acceptance criteria list is full ({LIST_LENGTH_LIMIT} of {LIST_LENGTH_LIMIT}). "
    "Replace or merge a criterion, or choose Not needed."
)
# Fix G36 C4: the text box of Replace and Merge
NEEDS_THREE_PARTS = (
    'Please write it as "Given ..., when ..., then ...", with at most '
    f"{LIST_ITEM_LIMIT} characters in each part."
)
NEEDS_ONE_RESULT = "This text gives two possible results. Please keep one."
NEEDS_VISIBLE_RESULT = (
    "The part after then must say something a person or a test can see, for example a message."
)
SAYS_THE_SAME = "{id} already says this. Change the text, or choose another answer."
_GIVEN_WHEN_THEN = re.compile(r"^given\s+(.+?)\s+when\s+(.+?)\s+then\s+(.+)$", re.I | re.S)
_RX_LINE = re.compile(r"^(RX-\d+): (.+?) allowed for (.+?), approved by ")
EXCEPTION_PROMPT_HEAD = (
    "A senior allowed these exceptions to the rulebook. They beat the rule they name, "
    "for that criterion only:\n"
)
RULE_NOTES_HEAD = (
    "Rule notes (advice from the rule check, not blocking; follow them where you can):\n"
)
CHANGE_MYSELF_MESSAGE = (
    "Type the new wording in the box and press Send. The rule check runs again when you confirm."
)
NO_WORDING_MESSAGE = "This conflict has no suggested wording. Please change it yourself."


def open_conflicts(session: UnderstandSession) -> list[RuleConflict]:
    """The conflicts that still count: only when the check read the text as it is now."""
    if session.rule_check_state == "ok" and _current(session):
        found = without_excepted(session.record, session.rule_conflicts)
        return [c for c in found if c.blocks]  # G13 L5: Should fix and FYI are notes
    return []


def rule_note_lines(conflicts: list[RuleConflict]) -> list[str]:
    """G13 L5: the non-blocking conflicts as short lines for the Summary tab and the prompts."""
    return [
        f"{c.criterion}: {c.title or c.rule}: {c.why.rstrip('. ')}."
        for c in conflicts
        if not c.blocks
    ]


def without_excepted(record: RequestRecord, conflicts: list[RuleConflict]) -> list[RuleConflict]:
    """Leave out the conflicts a senior allowed (RX-n)."""
    allowed = excepted_pairs(record)
    return [c for c in conflicts if (c.criterion, c.rule) not in allowed]


def conflict_lines(conflicts: list[RuleConflict]) -> list[str]:
    return [_conflict_line(number, c) for number, c in enumerate(conflicts, 1)]


def exception_ids(record: RequestRecord) -> dict[tuple[str, str], str]:
    """(criterion, rule) -> "RX-n" for every exception a senior allowed (RX-n lines)."""
    found = (_RX_LINE.match(line) for line in record.exceptions)
    return {(m.group(3), m.group(2)): m.group(1) for m in found if m}


def excepted_pairs(record: RequestRecord) -> set[tuple[str, str]]:
    return set(exception_ids(record))


def exception_prompt_lines(record: RequestRecord) -> str:
    """The RX-n lines for the Approach, Build and Tester prompts ("" when there are none)."""
    text = ""
    if record.exceptions:
        text = EXCEPTION_PROMPT_HEAD + "\n".join(f"- {line}" for line in record.exceptions) + "\n"
    if record.rule_notes:  # G13 L5: the notes travel with the exceptions to every prompt
        text += RULE_NOTES_HEAD + "\n".join(f"- {line}" for line in record.rule_notes) + "\n"
    return text


def exception_line(record: RequestRecord, rule: str, criterion: str, who: str, why: str) -> str:
    """The next RX-n line (spec U6 wording)."""
    number = len(record.exceptions) + 1
    return f"RX-{number}: {rule} allowed for {criterion}, approved by {who}, {why}"


def check_failed(session: UnderstandSession) -> bool:
    return session.rule_check_state == "failed" and _current(session)


def open_gaps(session: UnderstandSession) -> list[Gap]:
    """F1c: the gaps that still count (only when the check read the text as it is now)."""
    return list(session.gaps) if session.rule_check_state == "ok" and _current(session) else []


def remember_gap(session: UnderstandSession, case: str, helped: bool = False) -> None:
    """Every answer to a gap comes here (Fix G49 A2): it counts once, and a later check does not
    ask it again. "I need help" is no answer: the gap waits for the senior and does not count
    (A4). Plain code finds the limit question again by itself, so it is not kept."""
    session.answered_gaps = [c for c in session.answered_gaps if c != case]
    session.helped_gaps = [g for g in session.helped_gaps if g.case != case]
    if not helped:
        session.answered_gaps = [*session.answered_gaps, case]
    elif case != LIMIT_CASE:
        waiting = [g for g in session.gaps if g.case == case]
        session.helped_gaps = [*session.helped_gaps, *waiting]


def gap_lines(gaps: list[Gap]) -> list[str]:
    return [f"Gap: {gap.case}. {gap.question}" for gap in gaps]


def gate_lines(session: UnderstandSession) -> list[str]:
    """The lines that stop Confirm, in plain words, one per open conflict or gap (U5, F1c)."""
    lines = conflict_lines(open_conflicts(session)) + gap_lines(open_gaps(session))
    if check_failed(session):
        lines.append(COULD_NOT_RUN)
    return lines


def buttons(session: UnderstandSession) -> list[str]:
    """Per conflict: use the suggested wording, or change it yourself. Per gap: add the criterion,
    change it yourself, or not needed. Gaps are numbered after the conflicts. Try again after a
    failure."""
    out: list[str] = []
    conflicts = open_conflicts(session)
    for number, conflict in enumerate(conflicts, 1):
        if conflict.fix.strip():  # a plain conflict has only advice, nothing to paste
            out.append(f"{USE_WORDING_PREFIX}{number}")
        out += [f"{CHANGE_MYSELF_PREFIX}{number}", f"{ASK_EXCEPTION_PREFIX}{number}"]
    for number, gap in enumerate(open_gaps(session), len(conflicts) + 1):
        if gap.suggested_criterion.strip():
            out.append(f"{ADD_CRITERION_PREFIX}{number}")
        out += [f"{CHANGE_MYSELF_PREFIX}{number}", f"{NOT_NEEDED_PREFIX}{number}"]
    if check_failed(session):
        out.append(TRY_AGAIN_OPTION)
    return out


def is_given_when_then(text: str) -> bool:
    """True when the text reads "Given ..., when ..., then ..." (a gap's criterion)."""
    return _GIVEN_WHEN_THEN.match(text.strip()) is not None


def criterion_parts(text: str) -> tuple[str, ...] | None:
    """The Given, when and then of the text, or None when a part is missing, empty or too long."""
    match = _GIVEN_WHEN_THEN.match(text.strip())
    parts = tuple(part.strip(" ,.") for part in match.groups()) if match else ()
    return parts if parts and all(1 <= len(p) <= LIST_ITEM_LIMIT for p in parts) else None


def retry_buttons(session: UnderstandSession) -> list[str]:
    """G12 Q4: the numbered rows are gone (the popup asks); only Try again stays on the screen."""
    return [TRY_AGAIN_OPTION] if check_failed(session) else []


def duplicate_of(record: RequestRecord, suggestion: str) -> str:
    """G12 Q5: the ID of a criterion that already says the same, or "" when none does."""
    return next((c.id for c in record.acceptance_criteria if same_criterion(c, suggestion)), "")


def conflict_for(session: UnderstandSession, option: str, prefix: str) -> RuleConflict | None:
    """The conflict a numbered button stands for, or None when the number is not an open one."""
    number = option.removeprefix(prefix)
    found = open_conflicts(session)
    return found[int(number) - 1] if number.isdigit() and 1 <= int(number) <= len(found) else None


def gap_for(session: UnderstandSession, option: str, prefix: str) -> Gap | None:
    """The gap a numbered button stands for (numbers continue after the conflicts)."""
    number = option.removeprefix(prefix)
    skip = len(open_conflicts(session))
    found = open_gaps(session)
    if not number.isdigit() or not 1 <= int(number) - skip <= len(found):
        return None
    return found[int(number) - skip - 1]


def criteria_full(record: RequestRecord) -> bool:
    return len(record.acceptance_criteria) >= LIST_LENGTH_LIMIT


def with_gap_criterion(record: RequestRecord, gap: Gap) -> RequestRecord:
    """The record plus the suggested criterion as the next AC-n. Raises ValueError with the real
    reason (Fix G36 B1): the list is full, or the suggestion has no usable three parts."""
    if criteria_full(record):
        raise ValueError(FULL_LIST_MESSAGE)
    parts = criterion_parts(gap.suggested_criterion)
    if parts is None:
        raise ValueError(NO_CRITERION_MESSAGE)
    given, when, then = parts
    number = max((int(c.id[3:]) for c in record.acceptance_criteria), default=0) + 1
    new = AcceptanceCriterion(
        id=f"AC-{number}", kind="failure", given=given, when=when, then=then
    )
    return record.model_copy(update={"acceptance_criteria": [*record.acceptance_criteria, new]})


def criterion_text_problem(criteria: Sequence[AcceptanceCriterion], text: str) -> str:
    """Fix G36 C4: why this text cannot take the place of a criterion, or "". The same checks a new
    criterion gets from the interpreter: three parts, one clear result, not vague, no repeat."""
    parts = criterion_parts(text)
    if parts is None:
        return NEEDS_THREE_PARTS
    if is_either_or(parts[2]):  # only the result: "code 'A' or 'B'" is fine as a Given
        return NEEDS_ONE_RESULT
    if is_vague_then(parts[2]):
        return NEEDS_VISIBLE_RESULT
    same = next((c.id for c in criteria if same_criterion(c, text)), "")
    return SAYS_THE_SAME.format(id=same) if same else ""


def only_success(record: RequestRecord, criterion_id: str) -> bool:
    """Fix G36 C6: True when this is the last success case, so it may not be replaced."""
    return [c.id for c in record.acceptance_criteria if c.kind == "success"] == [criterion_id]


def with_new_text(
    record: RequestRecord, criterion_id: str, text: str, kind: CriterionKind
) -> RequestRecord:
    """Fix G36 C2/C3: the record with this text in place of one criterion; the ID stays."""
    given, when, then = criterion_parts(text)
    changes = {"kind": kind, "given": given, "when": when, "then": then}
    criteria = [
        c.model_copy(update=changes) if c.id == criterion_id else c
        for c in record.acceptance_criteria
    ]
    return record.model_copy(update={"acceptance_criteria": criteria})


def not_needed_line(gap: Gap, reason: str) -> str:
    """The out-of-scope line that records a gap the developer says is not needed."""
    return f"{NOT_NEEDED_LINE}{gap.case}: {reason}"[:LIST_ITEM_LIMIT]


def with_not_needed(
    record: RequestRecord, gap: Gap, reason: str, now: datetime
) -> tuple[RequestRecord, str]:
    """Fix G36 E1: the record that says this gap is not needed, and the field that changed. An
    out-of-scope line, or a decision when that list is full, so the answer is never refused."""
    if len(record.out_of_scope) < LIST_LENGTH_LIMIT:
        lines = [*record.out_of_scope, not_needed_line(gap, reason)]
        return record.model_copy(update={"out_of_scope": lines}), "out_of_scope"
    decision = Decision(
        # the case comes first: the next check finds the answered gap by it
        question=f"{GAP_QUESTION_PREFIX}{gap.case}: {gap.question}"[:LIST_ITEM_LIMIT],
        choice=f"{NOT_NEEDED_LINE}{reason}"[:LIST_ITEM_LIMIT],
        decided_at=now,
    )
    return record.model_copy(update={"decisions": [*record.decisions, decision]}), "decisions"


def with_wording(record: RequestRecord, conflict: RuleConflict) -> tuple[RequestRecord, str]:
    """The record with the suggested wording in the place the conflict names, and the field name.
    Raises ValueError when there is no wording or the place is gone."""
    wording = conflict.fix.strip()[:LIST_ITEM_LIMIT]
    if not wording:
        raise ValueError(NO_WORDING_MESSAGE)
    place = conflict.criterion
    if place == SUMMARY:
        return record.model_copy(update={"expected_behaviour": wording}), "expected_behaviour"
    if place.startswith("DD-") and place[3:].isdigit() and 0 < int(place[3:]) <= len(
        record.decisions
    ):
        decisions = list(record.decisions)
        index = int(place[3:]) - 1
        decisions[index] = decisions[index].model_copy(update={"choice": wording})
        return record.model_copy(update={"decisions": decisions}), "decisions"
    criteria = [
        c.model_copy(update={"then": wording}) if c.id == place else c
        for c in record.acceptance_criteria
    ]
    if criteria == record.acceptance_criteria:
        raise ValueError(NO_WORDING_MESSAGE)
    return record.model_copy(update={"acceptance_criteria": criteria}), "acceptance_criteria"


UNDO_REWORD_PREFIX = "Undo reword "  # then the criterion's ID


def apply_rewords(
    record: RequestRecord, conflicts: list[RuleConflict]
) -> tuple[RequestRecord, list[RuleConflict], list[AutoReword]]:
    """G13 L7: a blocking rule-ID conflict on one criterion whose suggested wording keeps every
    number, quote, error type, file, format and library is applied at once. Returns the new record,
    the conflicts still to ask, and what was applied (so Undo can restore it)."""
    asked: list[RuleConflict] = []
    applied: list[AutoReword] = []
    for conflict in conflicts:
        old = next((c.then for c in record.acceptance_criteria if c.id == conflict.criterion), "")
        # Rule IDs have no ":"; CHARTER, LIB, ZONE and CONSISTENCY always stay questions.
        plain = conflict.blocks and ":" not in conflict.rule and conflict.rule != LOGIC
        done = {a.criterion for a in applied}
        if not (plain and old and conflict.fix.strip()) or conflict.criterion in done:
            asked.append(conflict)
        elif not is_pure_reword(old, conflict.fix.strip()[:LIST_ITEM_LIMIT]):
            asked.append(conflict)
        else:
            record, _ = with_wording(record, conflict)
            applied.append(
                AutoReword(criterion=conflict.criterion, old_then=old, conflict=conflict)
            )
    return record, asked, applied


def undo_buttons(session: UnderstandSession) -> list[str]:
    return [f"{UNDO_REWORD_PREFIX}{a.criterion}" for a in session.auto_rewords]


def undo_reword(session: UnderstandSession, option: str) -> UnderstandSession | None:
    """G13 L7 Undo: the old text goes back and the conflict becomes a normal open question again
    (the check is marked as having read this text, so it counts at once)."""
    found = next(
        (a for a in session.auto_rewords if option == f"{UNDO_REWORD_PREFIX}{a.criterion}"), None
    )
    if found is None:
        return None
    criteria = [
        c.model_copy(update={"then": found.old_then}) if c.id == found.criterion else c
        for c in session.record.acceptance_criteria
    ]
    record = session.record.model_copy(update={"acceptance_criteria": criteria})
    return session.model_copy(
        update={
            "record": record,
            "auto_rewords": [a for a in session.auto_rewords if a is not found],
            "rule_conflicts": [*session.rule_conflicts, found.conflict],
            "rule_check_state": "ok",
            "rule_check_for": record_fingerprint(record),
        }
    )


def _current(session: UnderstandSession) -> bool:
    return session.rule_check_for == record_fingerprint(session.record)


def _conflict_line(number: int, conflict: RuleConflict) -> str:
    if conflict.rule == LOGIC:  # G13 L3: no coding rule is named
        line = f"{number}. {conflict.criterion} may expect the wrong result: "
        line += conflict.why.rstrip(". ") + "."
        return f"{line} Suggested: {conflict.fix}" if conflict.fix.strip() else line
    title = f" ({conflict.title})" if conflict.title else ""
    line = f"{number}. {conflict.criterion} conflicts with rule {conflict.rule}{title}: "
    line += conflict.why.rstrip(". ") + "."
    return f"{line} Suggested wording: {conflict.fix}" if conflict.fix.strip() else line
