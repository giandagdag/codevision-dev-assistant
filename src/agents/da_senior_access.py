"""Who may open the senior inbox (Phase 10 spec section 9, work fact WF-1).

A switch like the Admin one: at home `DA_SENIOR_IDS` plus every named or backup senior in the
ACTIVE catalog decide; at work the real source is not decided yet, so "codevision" lets nobody in
and says why in the log.
"""

from flask import has_request_context

from agents import da_current_user
from agents.da_admin_access import is_admin
from configs.da_config import Settings
from da_logging import get_logger
from db_table_functions.db_tbl_da_rulebook import get_active_version

logger = get_logger(__name__)

NOT_SENIOR_MESSAGE = "This page is for capability seniors."
NOT_CONFIGURED_LINE = "Senior access is not configured yet (DA_SENIOR_SOURCE=codevision)."


def catalog_senior_labels(settings: Settings) -> set[str]:
    """Every named and backup senior in the active rulebook version (home: the label is the ID)."""
    active = get_active_version(settings.db_path)
    if active is None:
        return set()
    labels = set()
    for capability in active.rulebook.policy.capabilities:
        labels.update(x.strip() for x in (capability.named_senior, capability.backup_senior) if x)
    return {label for label in labels if label}


def is_senior(settings: Settings, user_id: str) -> bool:
    if settings.senior_source == "codevision":
        logger.warning(NOT_CONFIGURED_LINE)
        return False
    who = (user_id or "").strip()
    if not who:
        return False
    return who in settings.senior_ids or who in catalog_senior_labels(settings)


def is_inbox_admin(settings: Settings, user_id: str) -> bool:
    """G13 K4: an Admin who is no senior may open the Inbox and answer package install asks only."""
    who = (user_id or "").strip()
    return bool(who) and who in settings.admin_ids


def can_open_inbox(settings: Settings, user_id: str) -> bool:
    """Fix G29 (A-7): the Inbox is for Admins only. In a signed-in page request the role from
    sign-in decides (W-2: removing an Admin from the file takes effect at their next sign-in).
    With no request (tests, background code) the Admin list answers for `user_id`."""
    if has_request_context() and not da_current_user.SIGN_IN_OFF_FOR_TESTS:
        user = da_current_user.current_user(settings)
        return bool(user) and user["role"] == "Admin"
    return is_admin(settings, user_id)
