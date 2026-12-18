"""G24 V1: after "My edit is right", the new After of a broken criterion is read from what the
failed test recorded (the Actual), in plain code. No AI writes it, so no rule talk reaches the chat.

AS400 picture: the job log of the failed test says "expected X, got Y"; the amendment simply puts
Y where the requirement said X.
"""

import sqlite3

from agents.da_build_flow import _latest_evidence as latest_evidence
from db_table_functions.db_tbl_da_build import read_build_state, read_rounds
from pydantic_classes.da_refine_models import CriterionOp


def _plain(text: str) -> str:
    """The stored value is a repr() text: 'abc' or "abc". Take the outer quotes off."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


def after_from_actual(then: str, expected: str, actual: str) -> str | None:
    """The criterion's Then with the quoted expected value replaced by the Actual.
    None when the expected value is not in the Then (no plain After; he types it)."""
    old, new = _plain(expected), _plain(actual)
    if not old or old not in then:
        return None
    return then.replace(old, new, 1)


def plain_after_ops(
    conn: sqlite3.Connection, request_id: str, record
) -> tuple[list[CriterionOp], list[str]]:
    """For each criterion a failed check broke: a `change` op with the plain After, or its id in
    the second list when the Actual cannot be read (no evidence, a cut value, several wrong lines,
    or an expected value that is not in the Then)."""
    build = read_build_state(conn, request_id)
    rounds = read_rounds(conn, request_id, build.build_number) if build else []
    report = rounds[-1].failure_report if rounds else None
    evidence = latest_evidence(rounds)
    by_id = {c.id: c for c in record.acceptance_criteria}
    wrong: dict[str, list] = {}
    for item in report.items if report else []:
        lines = [line for line in evidence.get(item.test_id, []) if not line.match]
        wrong.setdefault(item.criterion_id, []).extend(lines)
    ops, unread = [], []
    for criterion_id, lines in wrong.items():
        criterion = by_id.get(criterion_id)
        after = None
        if criterion is not None and len(lines) == 1 and not lines[0].cut:
            after = after_from_actual(criterion.then, lines[0].expected, lines[0].actual)
        if after is None:
            unread.append(criterion_id)
        else:
            ops.append(CriterionOp(op="change", id=criterion_id, then=after))
    return ops, unread
