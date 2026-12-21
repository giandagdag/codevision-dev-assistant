"""The actions of the Users tab (fix G29: A-2, A-3, A-6, S-2).

Every call starts with `require_admin()`: a Developer session gets `NotAdmin` and nothing changes.
Which action fits which status is checked here as well as on the screen, so a forged click on a
Rejected row does nothing (S-2).
"""

from agents import da_accounts as accounts
from agents.da_current_user import require_admin
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account

ACTIONS = ("approve", "reject", "edit", "reset", "disable", "unlock", "enable")
# stored status the account must have (a locked account is stored as active with a lock time)
_NEEDS = {
    "approve": ("pending",), "reject": ("pending",), "edit": ("active",),
    "reset": ("active",), "disable": ("active",), "unlock": ("active",),
    "enable": ("disabled",),
}  # fmt: skip


def run_user_action(
    settings: Settings, action: str, lan_id: str, reason: str = "", name: str = "", email: str = ""
) -> accounts.ActionResult:
    admin = require_admin(settings)
    who, label = admin["lan_id"], admin["name"]
    if action not in ACTIONS:
        return accounts.ActionResult(False, "That action is not known.")
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id or "")
    if row is None:
        return accounts.ActionResult(False, "No account with that LAN ID.")
    # approve and reject answer "Already approved by <name>." themselves (first click wins, A-6)
    if action not in ("approve", "reject") and row["status"] not in _NEEDS[action]:
        return accounts.ActionResult(False, f"This account is {row['status']}: not for {action}.")
    if action == "approve":
        return accounts.approve(settings, lan_id, who, label)
    if action == "reject":
        return accounts.reject(settings, lan_id, who, reason, label)
    if action == "edit":
        return accounts.edit(settings, lan_id, who, name, email, label)
    if action == "reset":
        return accounts.reset_password(settings, lan_id, who, label)
    if action == "disable":
        return accounts.disable(settings, lan_id, who, label)
    if action == "unlock":
        return accounts.unlock(settings, lan_id, who, label)
    return accounts.enable(settings, lan_id, who, label)
