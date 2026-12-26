"""The sign-in guard and session (fix G29: W-2, W-3, W-4, S-1, S-3).

`install_sign_in(server, settings)` puts one `before_request` check in front of every address of
the Flask server (all Dash addresses too). AS400 picture: the sign-on check that runs before any
menu option. The sign-in pages themselves are in `da_sign_in_pages.py` (step 5).

The session cookie is signed (Flask), HttpOnly, SameSite=Lax, Secure when asked, and holds only
LAN ID, name, role, session_version, a form token and the last-seen time. Never a password or hash.
"""

import secrets
import time
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from flask import Flask, g, jsonify, redirect, request, session
from flask.sessions import SecureCookieSessionInterface

from agents import da_current_user
from agents.da_admin_access import is_admin, lost_admin_role
from agents.da_secret_key import get_secret_key
from configs.da_config import Settings
from db_table_functions.da_db import DatabaseBusyError, open_db
from db_table_functions.db_tbl_da_accounts import get_account

# Addresses that work without a session. Everything else needs one (S-1). A test lists every Flask
# rule and fails when a new one is neither here nor behind the guard.
OPEN_PATHS = ("/login", "/request-account", "/logout", "/favicon.ico")
# The change-password page needs a session (stricter than the spec's "its own form post"): a forced
# change happens after sign-in, so the person already has one.
CHANGE_PASSWORD_PATH = "/change-password"
# The browser fetches these for a page; they are not "a page open" for the account check (W-4).
NOT_A_PAGE_PREFIXES = ("/_dash", "/assets", "/_favicon", "/_reload")
# Dash's own script files: the only /_dash addresses without an account check (G40 A1).
DASH_SCRIPTS_PREFIX = "/_dash-component-suites/"

# Fix G40: every Dash answer names the role of the session, so the page notices when it changed.
ROLE_HEADER = "X-DA-Role"

# The clock, replaceable in tests (G29-17).
clock = time.time


def start_session(settings: Settings, lan_id: str, name: str, session_version: int,
                  must_change_password: bool) -> None:
    """Called after a good sign-in. Only here a person gets the Admin role (W-2)."""
    session.clear()
    session.permanent = True
    session.update({
        "lan_id": lan_id, "name": name,
        "role": "Admin" if is_admin(settings, lan_id) else "Developer",
        "v": session_version, "must_change": bool(must_change_password),
        "token": secrets.token_urlsafe(24), "seen": clock(),
    })


def form_token() -> str:
    """The token a sign-in-page form must carry (S-3). Made on first use, kept in the session."""
    if "token" not in session:
        session["token"] = secrets.token_urlsafe(24)
    return session["token"]


def token_is_good(posted: str) -> bool:
    expected = session.get("token", "")
    return bool(expected) and bool(posted) and secrets.compare_digest(posted, expected)


def safe_next(address: str | None) -> str:
    """Only an address inside this app: starts with one `/`, never `//`, no scheme (S-3)."""
    if not address or not address.startswith("/") or address.startswith(("//", "/\\")):
        return "/"
    return address


def install_sign_in(server: Flask, settings: Settings) -> None:
    server.secret_key = get_secret_key(settings)
    server.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.cookie_secure,
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=settings.session_idle_minutes),
    )

    server.session_interface = _SessionCookies()

    @server.before_request
    def guard():
        if da_current_user.SIGN_IN_OFF_FOR_TESTS or request.path in OPEN_PATHS:
            return None
        if not session.get("lan_id"):
            return _no_session()  # no clear: a side request must not wipe the form token (#204)
        if _idle(settings):
            session.clear()
            return _no_session()
        if _is_page_open() or _is_dash_call():
            if problem := _account_problem(settings):
                return _refused(problem)
            _take_role_away(settings)
        if session.get("must_change") and request.path not in (CHANGE_PASSWORD_PATH, "/logout"):
            if request.path.startswith("/_dash"):
                return jsonify(error="Change your password first.", go=CHANGE_PASSWORD_PATH), 403
            return redirect(CHANGE_PASSWORD_PATH)
        session["seen"] = clock()  # renews the idle timer; polls keep a session alive (#194 A)
        g.da_let_through = _is_dash_call()
        return None

    @server.after_request
    def second_look(response):
        """Fix G40 T5: an AI call can take a minute. When the account changed meanwhile, the answer
        must not write the old session over the new one of another tab."""
        if not g.get("da_let_through"):
            return response
        try:
            g.da_keep_cookie = bool(_account_problem(settings))
            _take_role_away(settings)
        except DatabaseBusyError:
            g.da_keep_cookie = True
        response.headers[ROLE_HEADER] = session["role"]
        return response


class _SessionCookies(SecureCookieSessionInterface):
    """Flask's own session cookie, except that an answer can leave the browser's cookie as it is."""

    def should_set_cookie(self, app, session):
        return not g.get("da_keep_cookie") and super().should_set_cookie(app, session)


def _idle(settings: Settings) -> bool:
    return clock() - session.get("seen", 0) > settings.session_idle_minutes * 60


def _no_session():
    if request.path.startswith("/_dash"):
        ended = session.get("ended")  # why the first refused call of this browser was refused
        go = f"/login?m={ended}" if ended else "/login"
        return jsonify(error="Sign in first.", go=go), 401
    return redirect(f"/login?next={quote(safe_next(request.full_path.rstrip('?')))}")


def _refused(problem: _Problem):
    """Fix G40 A2: the account was disabled or its password changed. Nothing of the click is done.
    `go` tells the page script (da_session_watch.js) where to go; empty = load this page again."""
    if _is_dash_call() and problem.own_change:
        # Sent just before the new cookie of the person's own change came back: leave that cookie.
        g.da_keep_cookie = True
        return jsonify(error="Your password was changed.", go=""), 401
    session.clear()
    if not _is_dash_call():
        return redirect(f"/login?m={problem.key}")
    session["ended"] = problem.key  # for the other tabs of this browser; a sign-in clears it
    return _no_session()


def _take_role_away(settings: Settings) -> None:
    """Fix G40 A3, for a removal only: a new Admin signs in again to get the role."""
    if session.get("role") == "Admin" and lost_admin_role(settings, session["lan_id"]):
        session["role"] = "Developer"


def _is_page_open() -> bool:
    return request.method == "GET" and not request.path.startswith(NOT_A_PAGE_PREFIXES)


def _is_dash_call() -> bool:
    return request.path.startswith("/_dash") and not request.path.startswith(DASH_SCRIPTS_PREFIX)


@dataclass(frozen=True)
class _Problem:
    key: str  # the message key of the sign-in page
    own_change: bool = False  # the person changed the password, no Admin did


def _account_problem(settings: Settings) -> _Problem | None:
    """One read of the account row, at a page open (W-4) and at every Dash call (G40 A1)."""
    with open_db(settings.db_path) as conn:
        row = get_account(conn, session["lan_id"])
    if row is None or row["status"] != "active":
        return _Problem("disabled")
    if row["session_version"] != session.get("v"):
        return _Problem("reset", own_change=not row["must_change_password"])
    return None
