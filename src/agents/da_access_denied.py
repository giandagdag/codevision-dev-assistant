"""Write the `access_denied` line of the admin audit (fix G29: W-7, S-2, D6).

Used when a signed-in person opens a page, or calls an action, that is not theirs. The line holds
who, and the address or action name. Never a password or any request text.
"""

from agents.da_admin_audit import add_admin_event
from agents.da_current_user import current_user
from configs.da_config import Settings


def record_access_denied(settings: Settings, what: str) -> None:
    user = current_user(settings, background=True) or {"lan_id": "unknown", "name": "unknown"}
    add_admin_event("access_denied", user["name"] or user["lan_id"], what, lan_id=user["lan_id"])
