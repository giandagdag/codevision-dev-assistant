"""The "Account requests" cards of the Inbox (fix G29: A-5). Read only; the decision is made by
`da_users_actions.run_user_action` (the same code as the Users tab, so first click wins in both).

AS400 picture: a message on the Admins' queue that any one operator may answer; the others see
who answered.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from agents.da_accounts import ACTIVE, EMAIL_DOMAIN, PENDING, REJECTED, _sgt
from agents.da_admin_list import is_valid_lan_id, load_admin_list
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import list_accounts

DECIDED_DAYS = 7  # a decided card stays visible this long
SETUP_CODE_NAME = "setup code"  # first Admins approved by the setup code: nobody to name, no card


@dataclass
class AccountCard:
    lan_id: str
    full_name: str
    email: str
    state: str  # pending, approved or rejected
    role_if_approved: str = ""
    checks: list[tuple[str, bool]] = field(default_factory=list)
    decided_by: str = ""
    decided_at: str = ""
    reason: str = ""


def _checks(row, rows) -> list[tuple[str, bool]]:
    others = [r for r in rows if r["email"] == row["email"] and r["lan_id"] != row["lan_id"]]
    return [
        ("LAN ID format is right", is_valid_lan_id(row["lan_id"])),
        (f"Email ends with {EMAIL_DOMAIN}", row["email"].endswith(EMAIL_DOMAIN)),
        ("No other account has this email", not others),
    ]


def account_cards(settings: Settings, now: datetime | None = None) -> list[AccountCard]:
    """Every pending account (oldest first), then the last 7 days of decisions (newest first)."""
    now = now or datetime.now(UTC)
    admins = load_admin_list(settings).lan_ids
    with open_db(settings.db_path) as conn:
        rows = list_accounts(conn)
    pending = [
        AccountCard(
            r["lan_id"], r["full_name"], r["email"], PENDING,
            "Admin" if r["lan_id"] in admins else "Developer", _checks(r, rows),
        )
        for r in rows if r["status"] == PENDING
    ]  # fmt: skip
    since = now - timedelta(days=DECIDED_DAYS)
    decided = [
        r for r in rows
        if r["status"] in (ACTIVE, REJECTED) and r["decided_at"] and r["decided_by"]
        and r["decided_by"] != SETUP_CODE_NAME
        and datetime.fromisoformat(r["decided_at"]) >= since
    ]  # fmt: skip
    decided.sort(key=lambda r: r["decided_at"], reverse=True)
    done = [
        AccountCard(
            r["lan_id"], r["full_name"], r["email"],
            "approved" if r["status"] == ACTIVE else "rejected",
            decided_by=r["decided_by"], decided_at=_sgt(r["decided_at"]), reason=r["reject_reason"],
        )
        for r in decided
    ]
    return [*pending, *done]


def pending_count(settings: Settings) -> int:
    """The number of accounts waiting for an Admin (for the Inbox menu count and the Overview)."""
    with open_db(settings.db_path) as conn:
        return sum(1 for r in list_accounts(conn) if r["status"] == PENDING)
