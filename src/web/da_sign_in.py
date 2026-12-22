"""The sign-in guard and session (fix G29: W-2, W-3, W-4, S-1, S-3).

`install_sign_in(server, settings)` puts one `before_request` check in front of every address of
the Flask server (all Dash addresses too). AS400 picture: the sign-on check that runs before any
menu option. The sign-in pages themselves are in `da_sign_in_pages.py` (step 5).

The session cookie is signed (Flask), HttpOnly, SameSite=Lax, Secure when asked, and holds only
LAN ID, name, role, session_version, a form token and the last-seen time. Never a password or hash.
"""

import secrets
import time
from datetime import timedelta
from urllib.parse import quote

from flask import Flask, jsonify, redirect, request, session

from agents import da_current_user
from agents.da_admin_access import is_admin
from agents.da_secret_key import get_secret_key
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account

# Addresses that work without a session. Everything else needs one (S-1). A test lists every Flask
# rule and fails when a new one is neither here nor behind the guard.
OPEN_PATHS = ("/login", "/request-account", "/logout", "/favicon.ico")
# The change-password page needs a session (stricter than the spec's "its own form post"): a forced
# change happens after sign-in, so the person already has one.
CHANGE_PASSWORD_PATH = "/change-password"
# Dash fetches these on page open; they are not "a page open" for the account check (W-4).
NOT_A_PAGE_PREFIXES = ("/_dash", "/assets", "/_favicon", "/_reload")

# The clock, replaceable in tests (G29-17).
clock = time.time


def start_session(settings: Settings, lan_id: str, name: str, session_version: int,
                  must_change_password: bool) -> None:
    """Called after a good sign-in. The role is worked out here, once (W-2)."""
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

    @server.before_request
    def guard():
        if da_current_user.SIGN_IN_OFF_FOR_TESTS or request.path in OPEN_PATHS:
            return None
        if not session.get("lan_id"):
            return _no_session()  # no clear: a side request must not wipe the form token (#204)
        if _idle(settings):
            session.clear()
            return _no_session()
        if _is_page_open() and (message := _account_problem(settings)):
            session.clear()
            return redirect(f"/login?m={message}")
        if session.get("must_change") and request.path not in (CHANGE_PASSWORD_PATH, "/logout"):
            if request.path.startswith("/_dash"):
                return jsonify(error="Change your password first."), 403
            return redirect(CHANGE_PASSWORD_PATH)
        session["seen"] = clock()  # renews the idle timer; polls keep a session alive (#194 A)
        return None


def _idle(settings: Settings) -> bool:
    return clock() - session.get("seen", 0) > settings.session_idle_minutes * 60


def _no_session():
    if request.path.startswith("/_dash"):
        return jsonify(error="Sign in first."), 401
    return redirect(f"/login?next={quote(safe_next(request.full_path.rstrip('?')))}")


def _is_page_open() -> bool:
    return request.method == "GET" and not request.path.startswith(NOT_A_PAGE_PREFIXES)


def _account_problem(settings: Settings) -> str:
    """W-4: one read of the account row at page open. Empty text = fine, else the message key."""
    with open_db(settings.db_path) as conn:
        row = get_account(conn, session["lan_id"])
    if row is None or row["status"] != "active":
        return "disabled"
    if row["session_version"] != session.get("v"):
        return "reset"
    return ""
