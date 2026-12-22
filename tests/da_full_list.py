"""Test helper for Fix G36: a request at the question card, with a chosen number of criteria."""

from datetime import UTC, datetime

from agents.da_rule_conflicts import record_fingerprint
from agents.da_understand_answers import popup_next
from db_table_functions.da_db import begin_write, open_db
from db_table_functions.db_tbl_da_understand import get_session, save_session
from pydantic_classes.da_models import STATUS_CLARIFICATION
from pydantic_classes.da_request_record_models import AcceptanceCriterion
from pydantic_classes.da_rule_conflict_models import Gap
from tests import da_play

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)
WORDS = ("apple", "bridge", "candle", "desert", "engine")


def make_criteria(count: int) -> list[AcceptanceCriterion]:
    """AC-1 and AC-2 are success cases, the others failure cases. No two are alike."""
    return [
        AcceptanceCriterion(
            id=f"AC-{n}",
            kind="success" if n <= 2 else "failure",
            given=f"a parcel of type {n}",
            when="the label is printed",
            then=f"the label shows code L{n}",
        )
        for n in range(1, count + 1)
    ]


def make_gap(number: int) -> Gap:
    word = WORDS[number]
    return Gap(
        f"{word} parcel",
        f"What does the {word} parcel do?",
        f"Given the {word} parcel, when the label is printed, then the label shows {word.upper()}",
    )


def request_with(
    settings, criteria: int, gaps: int | list = 2, not_wanted: int = 0, answers=(), **session
) -> str:
    """A request whose rule check found `gaps` gaps. `not_wanted` fills the out-of-scope list."""
    request_id = da_play.to_checkpoint(settings).request.request_id
    old = get_session(settings.db_path, request_id)
    record = old.record.model_copy(
        update={
            "acceptance_criteria": make_criteria(criteria),
            "out_of_scope": [f"Excluded thing {n}" for n in range(1, not_wanted + 1)],
        }
    )
    found = [make_gap(n) for n in range(gaps)] if isinstance(gaps, int) else gaps
    changes = {
        "record": record,
        "gaps": found,
        "step": "correction",
        "rule_check_state": "ok",
        "rule_check_for": record_fingerprint(record),
        "question_answers": list(answers),
        "popup_open": True,
    }
    with open_db(settings.db_path) as conn:
        begin_write(conn)
        conn.execute(
            "UPDATE da_requests SET status = ? WHERE request_id = ?",
            (STATUS_CLARIFICATION, request_id),
        )
        save_session(conn, old.model_copy(update=changes | session), old.revision, NOW)
    return request_id


def session_of(settings, request_id: str):
    return get_session(settings.db_path, request_id)


def press_next(settings, request_id: str, option: str, text: str = "", client=None, **more):
    """Next (or Finish) on the card that is open now."""
    revision = session_of(settings, request_id).revision
    return popup_next(settings, request_id, option, text, revision, client, **more)
