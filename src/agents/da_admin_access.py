"""Who may open the Admin console (spec section 3, work fact WF-2).

Fix G29: the Admin list file `da_admins.json` decides. While the file is missing, DA_ADMIN_IDS is
the fallback. A bad file means nobody is Admin. Case is ignored.
"""

from agents.da_admin_list import AdminList, load_admin_list
from configs.da_config import Settings

NOT_ADMIN_MESSAGE = "This page is for the CodeVision core team."


def is_admin(settings: Settings, user_id: str) -> bool:
    return _is_in(load_admin_list(settings), settings, user_id)


def _is_in(admins: AdminList, settings: Settings, user_id: str) -> bool:
    if not user_id or not user_id.strip():
        return False
    user_id = user_id.strip()
    if admins.from_file:  # the file exists: it alone decides, even when it is bad (empty list)
        return user_id.upper() in admins.lan_ids
    # File missing: DA_ADMIN_IDS; case ignored, because sign-in LAN IDs are always in capitals.
    return user_id.upper() in (admin.strip().upper() for admin in settings.admin_ids)


def lost_admin_role(settings: Settings, lan_id: str) -> bool:
    """Fix G40 A3: True when a signed-in Admin is no longer on the list. While the list cannot be
    read, nobody loses the role. One reading answers both, so a file that breaks in between takes
    no role away."""
    admins = load_admin_list(settings)
    return not admins.error and not _is_in(admins, settings, lan_id)
