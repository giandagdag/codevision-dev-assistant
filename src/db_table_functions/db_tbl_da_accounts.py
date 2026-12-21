"""The `da_accounts` table: people who may sign in (fix G29, L-1).

AS400 picture: a user profile file. The key is the LAN ID in capitals. Only a one-way password hash
is stored, never the password. Times are UTC text from `to_db_time`.
"""

import sqlite3

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS da_accounts (
    lan_id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    reject_reason TEXT NOT NULL DEFAULT '',
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    decided_by TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL DEFAULT '',
    last_sign_in TEXT NOT NULL DEFAULT '',
    session_version INTEGER NOT NULL DEFAULT 1
);
"""

COLUMNS = (
    "lan_id", "email", "full_name", "password_hash", "status", "reject_reason",
    "must_change_password", "failed_count", "locked_until", "created_at", "decided_by",
    "decided_at", "last_sign_in", "session_version",
)


def ensure_accounts_table(conn: sqlite3.Connection) -> None:
    conn.executescript(_CREATE_SQL)


def get_account(conn: sqlite3.Connection, lan_id: str) -> sqlite3.Row | None:
    ensure_accounts_table(conn)
    return conn.execute(
        "SELECT * FROM da_accounts WHERE lan_id = ?", (lan_id.strip().upper(),)
    ).fetchone()


def get_account_by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    ensure_accounts_table(conn)
    return conn.execute(
        "SELECT * FROM da_accounts WHERE email = ?", (email.strip().lower(),)
    ).fetchone()


def list_accounts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    ensure_accounts_table(conn)
    return conn.execute("SELECT * FROM da_accounts ORDER BY created_at, lan_id").fetchall()


def insert_account(conn: sqlite3.Connection, values: dict) -> None:
    ensure_accounts_table(conn)
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    # Column names come from the code's own dict keys (never user text).
    assert all(name in COLUMNS for name in values), "unknown account column"
    conn.execute(f"INSERT INTO da_accounts ({names}) VALUES ({marks})", tuple(values.values()))


def update_account(conn: sqlite3.Connection, lan_id: str, changes: dict) -> None:
    assert all(name in COLUMNS and name != "lan_id" for name in changes), "unknown account column"
    sets = ", ".join(f"{name} = ?" for name in changes)
    conn.execute(
        f"UPDATE da_accounts SET {sets} WHERE lan_id = ?",
        (*changes.values(), lan_id.strip().upper()),
    )


def update_account_if_status(
    conn: sqlite3.Connection, lan_id: str, status: str, changes: dict
) -> bool:
    """Change a row only while it still has this status. True = this call won (first click wins)."""
    assert all(name in COLUMNS and name != "lan_id" for name in changes), "unknown account column"
    sets = ", ".join(f"{name} = ?" for name in changes)
    cursor = conn.execute(
        f"UPDATE da_accounts SET {sets} WHERE lan_id = ? AND status = ?",
        (*changes.values(), lan_id.strip().upper(), status),
    )
    return cursor.rowcount == 1
