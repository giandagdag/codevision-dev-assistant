"""Who may change a request (fix G29, R-5, S-2): only its owner. Admins too are viewers here; their
own actions live on the Inbox and Admin pages (R-6).
"""

from agents import da_current_user
from agents.da_access_denied import record_access_denied
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account
from db_table_functions.db_tbl_da_requests import ensure_request_tables


def owner_of(settings: Settings, request_id: str | None) -> str | None:
    """The saved owner LAN ID ("" when unknown), or None when there is no such request."""
    if not request_id:
        return None
    with open_db(settings.db_path) as conn:
        ensure_request_tables(conn)
        # plain SQL, not get_request: an old row with a blank owner must read as "unknown"
        row = conn.execute(
            "SELECT developer_id FROM da_requests WHERE request_id = ?", (request_id,)
        ).fetchone()
    return None if row is None else (row[0] or "")


def owner_label(settings: Settings, request_id: str | None) -> str:
    """The owner's full name; "" when the owner is unknown: blank, or a saved ID that no account
    has (an old row such as dev-home-01, spec: saved data from older versions)."""
    owner = owner_of(settings, request_id)
    if not owner:
        return ""
    with open_db(settings.db_path) as conn:
        account = get_account(conn, owner)
    return (account["full_name"] or owner) if account else ""


def may_change(settings: Settings, request_id: str | None, lan_id: str | None = None) -> bool:
    """True for the owner (case ignored) and when the request does not exist (the engine then
    answers with its own plain error). A request with no known owner is nobody's to change."""
    owner = owner_of(settings, request_id)
    if owner is None:
        return True
    try:
        who = lan_id or da_current_user.acting_id(settings)
    except da_current_user.NotSignedIn:
        return False
    return bool(owner) and owner.casefold() == who.casefold()


def owner_or_refuse(settings: Settings, request_id: str | None, action: str) -> bool:
    """The owner gate of a request action: True for the owner, else the refusal is audited with the
    action name and False comes back, so the caller changes nothing."""
    if may_change(settings, request_id):
        return True
    if not da_current_user.SIGN_IN_OFF_FOR_TESTS:  # old single-user tests must not write the audit
        record_access_denied(settings, f"{action} on {request_id}")
    return False
