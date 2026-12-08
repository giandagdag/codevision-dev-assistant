"""Who may open the Admin console (spec section 3, work fact WF-2).

The list in DA_ADMIN_IDS decides, at home and at work (Gian, #134: no other source for now; a
CodeVision role or group comes later). An empty list means nobody is Admin.
"""

from configs.da_config import Settings

NOT_ADMIN_MESSAGE = "This page is for the CodeVision core team."


def is_admin(settings: Settings, user_id: str) -> bool:
    return bool(user_id) and user_id.strip() in settings.admin_ids
