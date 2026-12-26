"""Account rules for the interim sign-in (fix G29: L-1, L-3, L-4, L-6, L-7, A-2, A-3, A-6).

Passwords go through `werkzeug.security` only. No password, hash or setup code is ever logged,
audited or put in a message (S-4). Every decision on an account is audited in the admin audit with
the acting LAN ID (D6). The functions here check the data rules; the caller (the page or the
Admin action) checks WHO may call them (`require_admin()`).
"""

import hmac
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from agents.da_admin_audit import add_admin_event
from agents.da_admin_list import is_on_admin_list, is_valid_lan_id, load_admin_list
from agents.da_customer_data import customer_data_problem
from configs.da_config import Settings
from db_table_functions.da_db import open_db, to_db_time
from db_table_functions.db_tbl_da_accounts import (
    get_account,
    get_account_by_email,
    insert_account,
    update_account,
    update_account_if_status,
)

EMAIL_DOMAIN = "@uobgroup.com"
MIN_PASSWORD_LENGTH = 12
MAX_WRONG_TRIES = 5
LOCK_MINUTES = 15
TEMP_PASSWORD_LENGTH = 16
MAX_REASON_LENGTH = 200
SINGAPORE = timezone(timedelta(hours=8), "SGT")

PENDING, ACTIVE, REJECTED, DISABLED = "pending", "active", "rejected", "disabled"
AUTO_ACTIVATED = "sign-in (Admin list)"  # decided_by of an account turned active at sign-in (G32)
# decided_by of a pending account that only an Admin may approve (#214). The decision overwrites it.
NEEDS_ADMIN = "an Admin must approve"

# The same text for an unknown LAN ID and a wrong password (S-6). Never says which one was wrong.
WRONG_MESSAGE = "That LAN ID or password is not right. {left} tries left before the account locks."
# A password hash to check against when the LAN ID is unknown, so the time taken is the same.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


@dataclass
class RequestResult:
    ok: bool
    errors: dict[str, str] = field(default_factory=dict)  # field name -> message under the field
    status: str = ""  # pending or active when ok


@dataclass
class SignInResult:
    ok: bool
    kind: str = ""  # ok, wrong, locked, pending, rejected, disabled
    message: str = ""
    lan_id: str = ""
    full_name: str = ""
    session_version: int = 0
    must_change_password: bool = False


@dataclass
class ActionResult:
    ok: bool
    message: str = ""
    temp_password: str = ""  # only from reset_password, shown once, never saved in plain text


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(UTC)


def _audit(kind: str, actor: str, text: str, actor_name: str = "") -> None:
    add_admin_event(kind, actor_name or actor, text, lan_id=actor)


def check_new_password(password: str, confirm: str | None = None) -> str:
    """The message for a password that breaks a rule, or empty text when it is fine."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use {MIN_PASSWORD_LENGTH} characters or more."
    if confirm is not None and password != confirm:
        return "The two passwords do not match."
    return ""


def check_request_fields(
    lan_id: str, full_name: str, email: str, password: str, confirm: str
) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not is_valid_lan_id(lan_id.strip()):
        errors["lan_id"] = "A LAN ID is exactly 6 letters or digits."
    if not full_name.strip():
        errors["full_name"] = "Enter your full name."
    if not re.fullmatch(r"[^@\s]+" + re.escape(EMAIL_DOMAIN), email.strip().lower()):
        errors["email"] = f"Use your work email, ending with {EMAIL_DOMAIN}."
    for name, text in (("full_name", full_name), ("email", email)):  # G40 C8: the Inbox shows both
        if problem := customer_data_problem(text):
            errors[name] = problem
    message = check_new_password(password)
    if message:
        errors["password"] = message
    if password != confirm:
        errors["confirm"] = "The two passwords do not match."
    return errors


def request_account(
    settings: Settings,
    lan_id: str,
    full_name: str,
    email: str,
    password: str,
    confirm: str,
    setup_code: str = "",
    now: datetime | None = None,
) -> RequestResult:
    errors = check_request_fields(lan_id, full_name, email, password, confirm)
    if errors:
        return RequestResult(False, errors)
    lan_id, email = lan_id.strip().upper(), email.strip().lower()
    moment = to_db_time(_now(now))
    # L-4: on the Admin list AND the right code = active at once. The code is checked in constant
    # time, and an empty code in .env never matches. A wrong code is not told to the person.
    code_ok = bool(settings.admin_setup_code) and hmac.compare_digest(
        setup_code.encode(), settings.admin_setup_code.encode()
    )
    admins = load_admin_list(settings)
    admin_now = code_ok and lan_id in admins.lan_ids
    # #214: a listed LAN ID without the code must wait for an Admin, or anyone could skip the code.
    # A list file that cannot be read cannot say "not listed", so it counts as listed.
    waits_for = NEEDS_ADMIN if lan_id in admins.lan_ids or admins.error else ""
    with open_db(settings.db_path) as conn:
        existing = get_account(conn, lan_id)
        if get_account_by_email(conn, email) and (existing is None or existing["email"] != email):
            return RequestResult(False, {"email": "This email already has an account."})
        if existing is not None and existing["status"] != REJECTED:
            text = "This LAN ID already has an account."
            if existing["status"] == DISABLED:
                text += " Ask an Admin."
            return RequestResult(False, {"lan_id": text})
        values = {
            "email": email, "full_name": full_name.strip(),
            "password_hash": generate_password_hash(password),
            "status": ACTIVE if admin_now else PENDING, "reject_reason": "",
            "must_change_password": 0, "failed_count": 0, "locked_until": "",
            "created_at": moment, "decided_by": "setup code" if admin_now else waits_for,
            "decided_at": moment if admin_now else "",
        }
        if existing is None:
            insert_account(
                conn, {"lan_id": lan_id, **values, "last_sign_in": "", "session_version": 1}
            )
        else:  # a rejected LAN ID may ask again: the row goes back to pending (L-3)
            update_account(conn, lan_id, values)
    _audit("account_requested", lan_id, f"{lan_id} asked for an account", full_name.strip())
    if admin_now:
        _audit("account_approved", lan_id, f"{lan_id} approved by setup code", full_name.strip())
    return RequestResult(True, status=ACTIVE if admin_now else PENDING)


def _sgt(text: str) -> str:
    return datetime.fromisoformat(text).astimezone(SINGAPORE).strftime("%d %b %Y %H:%M")


def check_sign_in(
    settings: Settings, lan_id: str, password: str, now: datetime | None = None
) -> SignInResult:
    lan_id = lan_id.strip().upper()
    moment = _now(now)
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id)
        if row is None:
            check_password_hash(_DUMMY_HASH, password)  # same work as a real check (L-6)
            return SignInResult(False, "wrong", WRONG_MESSAGE.format(left=MAX_WRONG_TRIES - 1))
        locked = row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > moment
        if locked:  # a right password while locked is refused too
            check_password_hash(row["password_hash"], password)
            return SignInResult(
                False, "locked",
                f"This account is locked until {_sgt(row['locked_until'])} (Singapore time). "
                "Try again then, or ask an Admin to unlock it.",
            )
        if not check_password_hash(row["password_hash"], password):
            return _wrong_password(conn, row, moment)
        if row["status"] == PENDING and _turn_active_on_admin_list(settings, conn, row, moment):
            row = get_account(conn, lan_id)
        if row["status"] != ACTIVE:
            return _not_active(row)
        update_account(conn, lan_id, {
            "failed_count": 0, "locked_until": "", "last_sign_in": to_db_time(moment),
        })
        return SignInResult(
            True, "ok", lan_id=lan_id, full_name=row["full_name"],
            session_version=row["session_version"],
            must_change_password=bool(row["must_change_password"]),
        )


def _turn_active_on_admin_list(settings: Settings, conn, row, moment: datetime) -> bool:
    """G32 F1: a pending account on the Admin list, after a right password, turns active, but only
    if it asked while its LAN ID was not listed yet (#214). Only the pending status moves (rejected
    and disabled never do); a lost race changes nothing."""
    lan_id = row["lan_id"]
    if row["decided_by"] == NEEDS_ADMIN or not is_on_admin_list(settings, lan_id):
        return False
    changes = {"status": ACTIVE, "reject_reason": "", "decided_by": AUTO_ACTIVATED,
               "decided_at": to_db_time(moment)}
    if not update_account_if_status(conn, lan_id, PENDING, changes):
        return False
    text = f"{lan_id} turned active at sign-in: on the Admin list"
    _audit("account_auto_activated", lan_id, text, row["full_name"])
    return True


def _wrong_password(conn, row, moment: datetime) -> SignInResult:
    count = row["failed_count"] + 1
    if count >= MAX_WRONG_TRIES:
        until = to_db_time(moment + timedelta(minutes=LOCK_MINUTES))
        update_account(conn, row["lan_id"], {"failed_count": 0, "locked_until": until})
        _audit("account_locked", row["lan_id"], f"{row['lan_id']} locked after wrong tries")
        return SignInResult(
            False, "locked",
            f"Too many wrong tries. This account is locked until {_sgt(until)} (Singapore time).",
        )
    update_account(conn, row["lan_id"], {"failed_count": count})
    return SignInResult(False, "wrong", WRONG_MESSAGE.format(left=MAX_WRONG_TRIES - count))


def _not_active(row) -> SignInResult:
    status = row["status"]
    if status == PENDING:
        return SignInResult(
            False, PENDING, "Your request is waiting for an Admin to approve it."
        )
    if status == REJECTED:
        return SignInResult(
            False, REJECTED,
            f"Your request was not approved: {row['reject_reason']}. You can send a new request.",
        )
    return SignInResult(False, DISABLED, "This account is disabled. Ask an Admin.")


def _decide(
    settings: Settings, lan_id: str, from_status: str, changes: dict, admin: str, admin_name: str,
    kind: str, done: str, now: datetime | None = None,
) -> ActionResult:
    """Change an account only while it still has `from_status`; the second click changes nothing."""
    lan_id = lan_id.strip().upper()
    changes = {**changes, "decided_by": admin_name or admin, "decided_at": to_db_time(_now(now))}
    with open_db(settings.db_path) as conn:
        if get_account(conn, lan_id) is None:
            return ActionResult(False, "No account with that LAN ID.")
        won = update_account_if_status(conn, lan_id, from_status, changes)
        row = get_account(conn, lan_id)
    if not won:
        verb = {ACTIVE: "approved", REJECTED: "rejected"}.get(row["status"], row["status"])
        return ActionResult(False, f"Already {verb} by {row['decided_by'] or 'someone'}.")
    _audit(kind, admin, f"{lan_id}: {done}", admin_name)
    return ActionResult(True, done)


def approve(settings, lan_id, admin, admin_name="", now=None) -> ActionResult:
    return _decide(settings, lan_id, PENDING, {"status": ACTIVE, "reject_reason": ""}, admin,
                   admin_name, "account_approved", "Approved.", now)


def reject(settings, lan_id, admin, reason, admin_name="", now=None) -> ActionResult:
    reason = reason.strip()
    if not reason or len(reason) > MAX_REASON_LENGTH:
        return ActionResult(False, f"Give a reason, up to {MAX_REASON_LENGTH} characters.")
    if problem := customer_data_problem(reason):  # G40 C8
        return ActionResult(False, problem)
    return _decide(settings, lan_id, PENDING, {"status": REJECTED, "reject_reason": reason}, admin,
                   admin_name, "account_rejected", "Rejected.", now)


def disable(settings, lan_id, admin, admin_name="", now=None) -> ActionResult:
    if lan_id.strip().upper() == admin.strip().upper():
        return ActionResult(False, "You cannot disable your own account.")
    # A disabled account is signed out at its next click: session_version moves on (W-4, G40).
    return _change_active(settings, lan_id, {"status": DISABLED}, admin, admin_name,
                          "account_disabled", "Disabled.", now, bump=True)


def enable(settings, lan_id, admin, admin_name="", now=None) -> ActionResult:
    return _decide(settings, lan_id, DISABLED, {"status": ACTIVE}, admin, admin_name,
                   "account_enabled", "Enabled.", now)


def unlock(settings, lan_id, admin, admin_name="", now=None) -> ActionResult:
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id)
        if row is None:
            return ActionResult(False, "No account with that LAN ID.")
        update_account(conn, lan_id, {"failed_count": 0, "locked_until": ""})
    _audit("account_unlocked", admin, f"{lan_id.strip().upper()}: unlocked", admin_name)
    return ActionResult(True, "Unlocked.")


def edit(settings, lan_id, admin, full_name, email, admin_name="") -> ActionResult:
    email = email.strip().lower()
    errors = check_request_fields(lan_id, full_name, email, "x" * MIN_PASSWORD_LENGTH,
                                  "x" * MIN_PASSWORD_LENGTH)
    if "full_name" in errors or "email" in errors:
        return ActionResult(False, errors.get("full_name") or errors["email"])
    with open_db(settings.db_path) as conn:
        other = get_account_by_email(conn, email)
        if other is not None and other["lan_id"] != lan_id.strip().upper():
            return ActionResult(False, "This email already has an account.")
        if get_account(conn, lan_id) is None:
            return ActionResult(False, "No account with that LAN ID.")
        update_account(conn, lan_id, {"full_name": full_name.strip(), "email": email})
    _audit("account_edited", admin, f"{lan_id.strip().upper()}: name or email changed", admin_name)
    return ActionResult(True, "Saved.")


def reset_password(settings, lan_id, admin, admin_name="") -> ActionResult:
    """A random temporary password, shown once. Never saved in plain text, never logged (A-3)."""
    temp = secrets.token_urlsafe(TEMP_PASSWORD_LENGTH)[:TEMP_PASSWORD_LENGTH]
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id)
        if row is None:
            return ActionResult(False, "No account with that LAN ID.")
        update_account(conn, lan_id, {
            "password_hash": generate_password_hash(temp), "must_change_password": 1,
            "session_version": row["session_version"] + 1, "failed_count": 0, "locked_until": "",
        })
    _audit("password_reset", admin, f"{lan_id.strip().upper()}: password reset", admin_name)
    return ActionResult(True, "Password reset.", temp_password=temp)


def change_password(
    settings: Settings, lan_id: str, current: str, new: str, confirm: str
) -> ActionResult:
    """L-7: needs the current (or temporary) password; saving bumps session_version."""
    message = check_new_password(new, confirm)
    if message:
        return ActionResult(False, message)
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id)
        if row is None or not check_password_hash(row["password_hash"], current):
            return ActionResult(False, "The current password is not right.")
        if check_password_hash(row["password_hash"], new):
            return ActionResult(False, "Use a password different from the old one.")
        version = row["session_version"] + 1
        update_account(conn, lan_id, {
            "password_hash": generate_password_hash(new), "must_change_password": 0,
            "session_version": version,
        })
    _audit("password_changed", lan_id.strip().upper(), "password changed", row["full_name"])
    return ActionResult(True, "Password changed.")


def _change_active(settings, lan_id, changes, admin, admin_name, kind, done, now, bump):
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id)
        if row is not None and bump:
            changes = {**changes, "session_version": row["session_version"] + 1}
    return _decide(settings, lan_id, ACTIVE, changes, admin, admin_name, kind, done, now)
