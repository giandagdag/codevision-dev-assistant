"""Save and read audit events. Append-only: there are no edit or delete functions (rule R1)."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from da_logging import get_logger
from db_table_functions.da_db import open_db, to_db_time
from db_table_functions.db_tbl_da_requests import ensure_request_tables
from pydantic_classes.da_models import Actor, AuditEvent

logger = get_logger(__name__)

# event_id is an auto-numbered row ID. It records insert order, so events that share a
# timestamp still list in the order they happened. AUTOINCREMENT means it is never reused.
#
# The triggers make the database itself refuse any edit or delete, even from code that skips
# this file. They are SQLite-only: CodeVision's database will need its own equivalent.
_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS da_audit_events (
    event_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES da_requests (request_id),
    timestamp  TEXT NOT NULL,
    actor      TEXT NOT NULL,
    event_type TEXT NOT NULL,
    details    TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS da_audit_events_no_update
BEFORE UPDATE ON da_audit_events
BEGIN
    SELECT RAISE(ABORT, 'Audit events are append-only and cannot be edited.');
END;

CREATE TRIGGER IF NOT EXISTS da_audit_events_no_delete
BEFORE DELETE ON da_audit_events
BEGIN
    SELECT RAISE(ABORT, 'Audit events are append-only and cannot be deleted.');
END;
"""


class UnknownRequestError(Exception):
    """An audit event was given for a request ID that does not exist."""


def add_audit_event(
    db_path: Path,
    request_id: str,
    actor: Actor,
    event_type: str,
    details: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> AuditEvent:
    """Append one event to a request's audit trail and return it.

    details must hold plain values only (text, numbers, lists, dicts), and never a secret such as
    an API key: audit events are kept forever and cannot be removed.
    """
    with open_db(db_path) as conn:
        ensure_audit_table(conn)
        event = insert_audit_event(conn, request_id, actor, event_type, details, now)
    logger.info("Audit event %s recorded for %s", event.event_type, request_id)
    return event


def insert_audit_event(
    conn: sqlite3.Connection,
    request_id: str,
    actor: Actor,
    event_type: str,
    details: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> AuditEvent:
    """Append one event on the caller's connection, so it is saved in the same transaction as
    the change it records (rule R6). The caller runs ensure_audit_table first."""
    event = AuditEvent(
        request_id=request_id,
        timestamp=now or datetime.now(UTC),
        actor=actor,
        event_type=event_type,
        details=details or {},
    )
    try:
        details_text = json.dumps(event.details)
    except (TypeError, ValueError) as error:
        # TypeError: a value JSON cannot hold. ValueError: details that refer back to
        # themselves (parked item P3).
        raise ValueError(
            f"Audit event details for {request_id} hold a value that cannot be saved ({error}). "
            "Use plain text, numbers, lists, or dicts only."
        ) from error
    exists = conn.execute(
        "SELECT 1 FROM da_requests WHERE request_id = ?", (request_id,)
    ).fetchone()
    if not exists:
        raise UnknownRequestError(
            f"Request {request_id} does not exist, so no audit event was recorded. "
            "Create the request first."
        )
    conn.execute(
        "INSERT INTO da_audit_events (request_id, timestamp, actor, event_type, details)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            event.request_id,
            to_db_time(event.timestamp),
            event.actor,
            event.event_type,
            details_text,
        ),
    )
    return event


def list_audit_events(db_path: Path, request_id: str) -> list[AuditEvent]:
    """Return a request's events in time order, then in the order they were added."""
    with open_db(db_path) as conn:
        ensure_audit_table(conn)
        rows = conn.execute(
            "SELECT request_id, timestamp, actor, event_type, details FROM da_audit_events"
            " WHERE request_id = ? ORDER BY timestamp, event_id",
            (request_id,),
        ).fetchall()
    return [
        AuditEvent(**{**dict(row), "details": json.loads(row["details"])}) for row in rows
    ]


def _best_round_event(conn: sqlite3.Connection, request_id: str, build_number: int) -> dict:
    """Details of the newest best_round_written event of this build (G27), or {}.
    A database with no audit table yet (a fresh one) has no such event."""
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'da_audit_events'"
    ).fetchone()
    if not table:
        return {}
    rows = conn.execute(
        "SELECT details FROM da_audit_events WHERE request_id = ?"
        " AND event_type = 'best_round_written' ORDER BY event_id DESC",
        (request_id,),
    ).fetchall()
    for row in rows:
        details = json.loads(row["details"])
        if details.get("build_number") == build_number:
            return details
    return {}


def written_round_limit(conn: sqlite3.Connection, request_id: str, build_number: int) -> int | None:
    """The round a budget-end close wrote for this build (G27), or None when it wrote the last.
    Readers of rounds and reviews drop later rounds, so every screen shows it as the last one."""
    return _best_round_event(conn, request_id, build_number).get("round_written")


def worse_round_line(conn: sqlite3.Connection, request_id: str, build_number: int) -> str:
    """The "Round 3 made it worse ..." line for the screens, or "" when the last round was kept."""
    return _best_round_event(conn, request_id, build_number).get("line", "")


def discover_skip_covers(
    conn: sqlite3.Connection, request_id: str, round_version: int | None, request_version: int
) -> bool:
    """G28 C4: True when a `discover_skipped` event links the request version the kept Discover
    round was built from (`round_version`) to the current request version."""
    if round_version is None:
        return False
    table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'da_audit_events'"
    ).fetchone()
    if not table:
        return False
    rows = conn.execute(
        "SELECT details FROM da_audit_events WHERE request_id = ?"
        " AND event_type = 'discover_skipped'",
        (request_id,),
    ).fetchall()
    return any(
        json.loads(row["details"]).get("from_version") == round_version
        and json.loads(row["details"]).get("to_version") == request_version
        for row in rows
    )


def ensure_audit_table(conn: sqlite3.Connection) -> None:
    # The audit table points at da_requests, so that table must exist first.
    ensure_request_tables(conn)
    conn.executescript(_CREATE_TABLE_SQL)
