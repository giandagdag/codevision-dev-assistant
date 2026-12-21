"""What the Users tab lists (fix G29: A-1, A-4). Read only; the actions are in `da_accounts.py`.

The role column comes from the Admin list file, read once when the tab draws (D3b), never from
the account row: an account has no role of its own.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from agents.da_accounts import ACTIVE, DISABLED, PENDING, REJECTED, _sgt
from agents.da_admin_list import admins_file_path, load_admin_list
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import list_accounts

BAD_FILE_PREFIX = "The Admin list file could not be read: "
LOCKED = "locked"
STATUSES = ("all", PENDING, ACTIVE, LOCKED, DISABLED, REJECTED)


@dataclass
class UserRow:
    lan_id: str
    full_name: str
    email: str
    role: str  # Admin or Developer
    status: str  # pending, active, locked, disabled, rejected
    note: str  # a short line under the status
    last_sign_in: str


def _status_of(row, now: datetime) -> str:
    locked = row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > now
    return LOCKED if row["status"] == ACTIVE and locked else row["status"]


def _note(row, status: str, me: str) -> str:
    if row["lan_id"] == me.upper():
        return "You"
    if status == PENDING:
        return f"Asked {_sgt(row['created_at'])}"
    if status == LOCKED:
        return f"Locked until {_sgt(row['locked_until'])}"
    if status == REJECTED:
        return row["reject_reason"]
    return ""


def user_rows(settings: Settings, me: str, now: datetime | None = None) -> list[UserRow]:
    now = now or datetime.now(UTC)
    admins = load_admin_list(settings).lan_ids
    with open_db(settings.db_path) as conn:
        accounts = list_accounts(conn)
    rows = []
    for a in accounts:
        status = _status_of(a, now)
        rows.append(UserRow(
            a["lan_id"], a["full_name"], a["email"],
            "Admin" if a["lan_id"] in admins else "Developer", status,
            _note(a, status, me), _sgt(a["last_sign_in"]) if a["last_sign_in"] else "Never",
        ))  # fmt: skip
    return rows


def counts(rows: list[UserRow]) -> dict[str, int]:
    found = {name: 0 for name in STATUSES}
    found["all"] = len(rows)
    for row in rows:
        found[row.status] += 1
    return found


def filter_rows(rows: list[UserRow], text: str, status: str) -> list[UserRow]:
    """Search by name, LAN ID or email (letter case ignored), then by the status chip."""
    words = (text or "").casefold().split()
    return [
        r for r in rows
        if (status in ("", "all") or r.status == status)
        and all(w in f"{r.full_name} {r.lan_id} {r.email}".casefold() for w in words)
    ]  # fmt: skip


def admin_card(settings: Settings) -> tuple[str, list[tuple[str, str, bool]]]:
    """(error text, [(LAN ID, name, has an account)]) for the Admin list card (A-4)."""
    found = load_admin_list(settings)
    with open_db(settings.db_path) as conn:
        have = {a["lan_id"] for a in list_accounts(conn)}
    error = f"{BAD_FILE_PREFIX}{found.error}" if found.error else ""
    return error, [(lan, name, lan in have) for lan, name in found.people]


def admin_file_missing(settings: Settings) -> bool:
    """True while there is no Admin list file, so `DA_ADMIN_IDS` is what decides (Z-1)."""
    return not admins_file_path(settings).exists()
