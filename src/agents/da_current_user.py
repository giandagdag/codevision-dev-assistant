"""Who is acting (fix G29, W-1). One place that answers "who is signed in?".

AS400 picture: the job's user profile (`*USER`). The answer comes from the signed Flask session,
which the sign-in code (`web/da_sign_in.py`) fills at sign-in. Nothing here reads the Admin list on
a click: the guard there does, before the click, and takes the role away (fix G40 A3).
"""

from flask import has_request_context, session

from agents.da_admin_access import is_admin
from configs.da_config import Settings

# Only tests/conftest.py sets this True, so the old single-user tests run as they did before G29
# (D2). Strict (False) by default: no session means no user.
SIGN_IN_OFF_FOR_TESTS = False

SYSTEM_USER = {"lan_id": "system", "name": "system", "role": "Admin"}


class NotSignedIn(Exception):
    """There is no signed-in person for this call."""


class NotAdmin(Exception):
    """The signed-in person is not an Admin."""


def current_user(settings: Settings | None = None, background: bool = False) -> dict | None:
    """{lan_id, name, role} of the signed-in person, or None when nobody is signed in.

    Background jobs (nightly refresh, recovery at start, the build runner) pass background=True and
    get the fixed `system` user when there is no request. Anywhere else with no request raises
    NotSignedIn, never a Flask context error.
    """
    if SIGN_IN_OFF_FOR_TESTS:
        if settings is None:
            raise NotSignedIn("The test switch needs the settings to name the user.")
        who = settings.developer_id
        role = "Admin" if is_admin(settings, who) else "Developer"
        return {"lan_id": who, "name": who, "role": role}
    if not has_request_context():
        if background:
            return dict(SYSTEM_USER)
        raise NotSignedIn("No one is signed in: this ran outside a page request.")
    if not session.get("lan_id"):
        return None
    return {"lan_id": session["lan_id"], "name": session.get("name", ""), "role": session["role"]}


def require_user(settings: Settings | None = None, background: bool = False) -> dict:
    user = current_user(settings, background)
    if user is None:
        raise NotSignedIn("Sign in first.")
    return user


def acting_id(settings: Settings | None = None, background: bool = False) -> str:
    """The LAN ID of whoever is acting now: what `settings.developer_id` used to answer (W-1)."""
    if SIGN_IN_OFF_FOR_TESTS and settings is not None:
        return settings.developer_id  # no role lookup: old tests pass bare settings objects
    return require_user(settings, background)["lan_id"]


def require_admin(settings: Settings | None = None, background: bool = False) -> dict:
    user = require_user(settings, background)
    if user["role"] != "Admin":
        raise NotAdmin("This is for Admins.")
    return user
