"""Home list, search and Assign owner (fix G29: R-2, R-3, R-7). Plain code, no AI.

AS400 picture: a WRKSPLF-style list filtered by owner, plus a "find by number" prompt.
"""

import json
import re
from dataclasses import dataclass, field

from agents import da_current_user
from agents.da_accounts import ACTIVE
from agents.da_admin_audit import add_admin_event
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account, list_accounts
from db_table_functions.db_tbl_da_requests import ensure_request_tables
from db_table_functions.db_tbl_da_understand import ensure_understand_tables
from pydantic_classes.da_models import REQUEST_ID_PATTERN

NOT_FOUND = "No request with that ID."
HINT = "Words search only your own requests. A full request ID opens anyone's request, read only."


@dataclass
class RequestRow:
    request_id: str
    title: str
    status: str
    updated_at: str
    owner: str  # LAN ID as saved, "" when unknown
    owner_label: str  # "Full name (LAN ID)", or "Owner unknown"
    mine: bool


@dataclass
class SearchResult:
    card: RequestRow | None = None  # a full ID that exists
    rows: list[RequestRow] = field(default_factory=list)  # a words search
    line: str = ""  # "No request with that ID." or the count line


def _label(conn, owner: str) -> str:
    account = get_account(conn, owner) if owner else None
    # a saved ID that no account has (old data) is unknown too
    return f"{account['full_name']} ({owner})" if account else "Owner unknown"


def _rows(conn, sql: str, args: tuple, me: str) -> list[RequestRow]:
    ensure_request_tables(conn)
    found = conn.execute(
        "SELECT request_id, title, status, updated_at, developer_id FROM da_requests " + sql, args
    ).fetchall()
    rows = []
    for r in found:
        owner = r["developer_id"] or ""
        mine = owner.casefold() == me.casefold()
        rows.append(
            RequestRow(
                r["request_id"], r["title"], r["status"], r["updated_at"], owner,
                _label(conn, owner), mine,
            )
        )  # fmt: skip
    return rows


def everyone_rows(settings: Settings) -> list[RequestRow]:
    """Every request, newest first, with its owner. Admins only (R-2)."""
    da_current_user.require_admin(settings)
    me = da_current_user.acting_id(settings)
    with open_db(settings.db_path) as conn:
        return _rows(conn, "ORDER BY created_at DESC, request_id DESC", (), me)


def _latest_text(conn, request_id: str) -> str:
    ensure_understand_tables(conn)
    row = conn.execute(
        "SELECT record FROM da_request_records WHERE request_id = ? ORDER BY version DESC LIMIT 1",
        (request_id,),
    ).fetchone()
    if row is None:
        return ""
    record = json.loads(row["record"])
    criteria = " ".join(
        f"{c.get('given', '')} {c.get('when', '')} {c.get('then', '')}"
        for c in record.get("acceptance_criteria", [])
    )
    return f"{record.get('title', '')} {record.get('objective', '')} {criteria}"


def search_requests(settings: Settings, text: str) -> SearchResult:
    """A full ID opens anyone's request; any other text searches only my own (R-3)."""
    text = (text or "").strip()
    me = da_current_user.acting_id(settings)
    with open_db(settings.db_path) as conn:
        if re.match(REQUEST_ID_PATTERN, text.upper()):
            found = _rows(conn, "WHERE request_id = ?", (text.upper(),), me)
            return SearchResult(card=found[0]) if found else SearchResult(line=NOT_FOUND)
        where = "WHERE developer_id = ? COLLATE NOCASE ORDER BY created_at DESC"
        words = text.casefold().split()
        hits = []
        for row in _rows(conn, where, (me,), me):
            body = f"{row.title} {_latest_text(conn, row.request_id)}".casefold()
            if all(w in body for w in words):
                hits.append(row)
    return SearchResult(rows=hits, line=f"{len(hits)} of your requests match '{text}'")


def assignable_accounts(settings: Settings) -> list[tuple[str, str]]:
    """(LAN ID, "Full name (LAN ID)") of every active account, for the Assign owner dropdown."""
    with open_db(settings.db_path) as conn:
        return [
            (a["lan_id"], f"{a['full_name']} ({a['lan_id']})")
            for a in list_accounts(conn) if a["status"] == ACTIVE
        ]


def assign_owner(settings: Settings, request_id: str, new_lan_id: str) -> str:
    """Set the owner of an Owner unknown request. Returns "" when saved, else the reason (R-7)."""
    admin = da_current_user.require_admin(settings)
    with open_db(settings.db_path) as conn:
        ensure_request_tables(conn)
        account = get_account(conn, new_lan_id or "")
        if account is None or account["status"] != ACTIVE:
            return "Pick an active account."
        # Only while the owner is unknown (blank, or an ID no account has): a second Admin's
        # click finds it taken (first wins).
        before = conn.execute(
            "SELECT developer_id FROM da_requests WHERE request_id = ?", (request_id,)
        ).fetchone()
        old = (before["developer_id"] if before else "") or ""
        known = bool(old) and get_account(conn, old) is not None
        done = 0 if known or before is None else conn.execute(
            "UPDATE da_requests SET developer_id = ? WHERE request_id = ? AND developer_id = ?",
            (account["lan_id"], request_id, old),
        ).rowcount
    if before is None:
        return "No request with that ID."
    if not done:
        return "This request already has an owner."
    add_admin_event(
        "owner_assigned", admin["name"] or admin["lan_id"],
        f"{request_id}: was {old or '(unknown)'}, now {account['lan_id']}", lan_id=admin["lan_id"],
    )
    return ""
