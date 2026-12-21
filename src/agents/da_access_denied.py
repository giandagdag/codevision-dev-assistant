"""Write the `access_denied` line of the admin audit (fix G29: W-7, S-2, D6).

Used when a signed-in person opens a page, or calls an action, that is not theirs. The line holds
who, and the address or action name. Never a password or any request text.
"""

from agents import da_current_user
from agents.da_admin_audit import add_admin_event
from agents.da_current_user import NotAdmin, NotSignedIn, require_admin
from configs.da_config import Settings


def record_access_denied(settings: Settings, what: str) -> None:
    nobody = {"lan_id": "unknown", "name": "unknown"}
    user = da_current_user.current_user(settings, background=True) or nobody
    add_admin_event("access_denied", user["name"] or user["lan_id"], what, lan_id=user["lan_id"])


def admin_or_refuse(settings: Settings, action: str) -> bool:
    """The Admin gate of an action (S-2): True for an Admin, else the refusal is audited and False
    comes back, so the caller returns quietly as it did before G29. Reads the session role, never
    the Admin list file (D3b)."""
    try:
        require_admin(settings)
        return True
    except (NotAdmin, NotSignedIn):
        # The old single-user tests refuse on purpose; they must not write into the real index.
        if not da_current_user.SIGN_IN_OFF_FOR_TESTS:
            record_access_denied(settings, action)
        return False
