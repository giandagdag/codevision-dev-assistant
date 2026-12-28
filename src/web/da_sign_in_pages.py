"""The sign-in pages (fix G29: L-2, L-3, L-5, L-7, L-8). Plain Flask pages, no Dash (D4).

AS400 picture: the sign-on display. Every value shown is escaped with `html.escape`. Every form
carries the session's form token (S-3). No password is logged, audited or put in a message (D5).
Message texts not fixed by the spec are DRAFT wording from L-2 until Gian answers issue #194.
"""

from html import escape

from flask import Flask, redirect, request, session

from agents import da_accounts
from agents.da_admin_audit import add_admin_event
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account
from web.da_brand import CODEVISION_LOGO, UOB_LOGO, logo_image
from web.da_sign_in import form_token, safe_next, start_session, token_is_good
from web.da_tab_icon import icon_line

NAVY, BLUE, RED_TEXT = "#14284B", "#1F6FE0", "#B42318"
TOKEN_MESSAGE = "This page timed out. Please try again."
# Messages for `/login?m=<key>`, set when a session is ended (W-4, G40 A2).
LOGIN_MESSAGES = {
    "disabled": "This account is disabled. Ask an Admin.",
    "reset": "Your password was reset by an Admin. Sign in with the temporary password.",
}

STYLE = f"""
body{{margin:0;min-height:100vh;background:{NAVY};font-family:'Segoe UI',Roboto,Arial,sans-serif;
display:flex;align-items:center;justify-content:center}}
.card{{background:#fff;border-radius:10px;padding:32px;width:380px;max-width:92vw}}
h1{{font-size:22px;margin:0 0 16px;color:{NAVY}}}
label{{display:block;margin:12px 0 4px;font-size:14px}}
input{{width:100%;box-sizing:border-box;padding:8px;font-size:14px;border:1px solid #9AA5B5;
border-radius:6px}} .row{{display:flex;gap:6px}} .row button{{width:auto}}
button.main{{width:100%;margin-top:18px;padding:10px;background:{BLUE};color:#fff;border:0;
border-radius:6px;font-size:15px;cursor:pointer}} button{{cursor:pointer}}
.err{{color:{RED_TEXT};font-size:13px;margin-top:4px}}
.note{{font-size:13px;color:#4A5568;margin-top:14px}}
.box{{background:#FDECEA;color:{RED_TEXT};padding:10px;border-radius:6px;margin-bottom:12px;
font-size:14px}} a{{color:{BLUE}}}
.brand{{text-align:center;margin-bottom:20px;color:#4A5568}}
.brand img{{display:block;margin:0 auto 4px;height:140px;max-width:100%;object-fit:contain}}
.brand b{{display:block;font-size:20px;font-weight:800;color:{NAVY}}}
.barred{{box-sizing:border-box;padding-top:60px}}
.bar{{position:absolute;top:0;left:0;right:0;height:60px;box-sizing:border-box;padding:0 16px;
background:#fff;display:flex;align-items:center;justify-content:flex-end}} .bar img{{height:36px}}
"""

SHOW_HIDE = """<script>
function showHide(id,b){var f=document.getElementById(id);var s=f.type==='password';
f.type=s?'text':'password';b.textContent=s?'Hide':'Show';}</script>"""


def _page(title: str, body: str) -> str:
    """One sign-in page. The logos are inside the page (G34), so nobody needs a session for them."""
    codevision, uob = logo_image(CODEVISION_LOGO), logo_image(UOB_LOGO)
    name = f"<img src='{codevision}' alt='CodeVision'>" if codevision else "<b>CODEVISION</b>"
    # The body keeps 60px free for the bar, so the card is never under it.
    body_tag, bar = "<body>", ""
    if uob:
        body_tag = "<body class='barred'>"
        bar = f"<header class='bar'><img src='{uob}' alt='UOB'></header>"
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>{escape(title)}"
            f"</title>{icon_line()}"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<style>{STYLE}</style></head>{body_tag}{bar}<main class='card'>"
            f"<div class='brand'>{name}Developer Assistant</div>{body}</main>{SHOW_HIDE}"
            "</body></html>")


def _token_field() -> str:
    return f"<input type='hidden' name='token' value='{escape(form_token(), quote=True)}'>"


def _field(name: str, label: str, value: str = "", kind: str = "text", error: str = "") -> str:
    """One labelled input. A password field gets a Show/Hide button with an aria-label."""
    box = (f"<input id='{name}' name='{name}' type='{kind}' value='{escape(value, quote=True)}' "
           "autocomplete='off'>")
    if kind == "password":
        aria = escape(label.lower())
        box = (f"<div class='row'>{box}<button type='button' aria-label='Show or hide {aria}' "
               f"onclick=\"showHide('{name}',this)\">Show</button></div>")
    shown = f"<div class='err'>{escape(error)}</div>" if error else ""
    return f"<label for='{name}'>{escape(label)}</label>{box}{shown}"


def login_page(message: str = "", lan_id: str = "", next_address: str = "") -> str:
    box = f"<div class='box' role='alert'>{escape(message)}</div>" if message else ""
    return _page("Sign in", (
        "<h1>Sign in</h1>" + box +
        "<form method='post' action='/login'>" + _token_field() +
        f"<input type='hidden' name='next' value='{escape(next_address, quote=True)}'>"
        + _field("lan_id", "LAN ID", lan_id) + _field("password", "Password", kind="password")
        + "<button class='main' type='submit'>Sign in</button></form>"
        "<p class='note'>New to the Developer Assistant? "
        "<a href='/request-account'>Request an account</a></p>"
        "<p class='note'>Forgot your password? Ask an Admin to reset it.</p>"))


def request_page(errors: dict[str, str] | None = None, values: dict[str, str] | None = None,
                 message: str = "") -> str:
    errors, values = errors or {}, values or {}
    box = f"<div class='box' role='alert'>{escape(message)}</div>" if message else ""
    return _page("Request an account", (
        "<h1>Request an account</h1>" + box +
        "<form method='post' action='/request-account'>" + _token_field()
        + _field("lan_id", "LAN ID", values.get("lan_id", ""), error=errors.get("lan_id", ""))
        + _field("full_name", "Full name", values.get("full_name", ""),
                 error=errors.get("full_name", ""))
        + _field("email", "Work email", values.get("email", ""), error=errors.get("email", ""))
        + _field("password", "Password", kind="password", error=errors.get("password", ""))
        + _field("confirm", "Confirm password", kind="password", error=errors.get("confirm", ""))
        + "<details class='note'><summary>I'm on the Admin list</summary>"
        + _field("setup_code", "Admin setup code", kind="password") + "</details>"
        "<button class='main' type='submit'>Send for approval</button></form>"
        "<p class='note'><a href='/login'>Back to sign in</a></p>"))


def request_sent_page(lan_id: str) -> str:
    return _page("Request sent", (
        "<h1>Request sent</h1><p>Request sent. An Admin will check it. You can sign in with "
        f"LAN ID {escape(lan_id)} once it's approved.</p><a href='/login'>Back to sign in</a>"))


def change_password_page(forced: bool, message: str = "") -> str:
    box = f"<div class='box' role='alert'>{escape(message)}</div>" if message else ""
    first = "Temporary password" if forced else "Current password"
    return _page("Set a new password", (
        "<h1>Set a new password</h1>" + box +
        "<form method='post' action='/change-password'>" + _token_field()
        + _field("current", first, kind="password") + _field("new", "New password", kind="password")
        + _field("confirm", "Confirm new password", kind="password")
        + "<ul class='note'><li>12 characters or more</li><li>Different from the old one</li>"
        "<li>Both new passwords match</li></ul>"
        "<button class='main' type='submit'>Save and continue</button></form>"
        + _sign_out_form()))


def _sign_out_form() -> str:
    return ("<form method='post' action='/logout'>" + _token_field()
            + "<button type='submit' style='margin-top:10px'>Sign out</button></form>")


def register_sign_in_pages(server: Flask, settings: Settings) -> None:
    @server.get("/login")
    def login():
        message = LOGIN_MESSAGES.get(request.args.get("m", ""), "")
        return login_page(message, next_address=safe_next(request.args.get("next")))

    @server.post("/login")
    def login_post():
        nxt = safe_next(request.form.get("next"))
        lan_id = request.form.get("lan_id", "")
        if not token_is_good(request.form.get("token", "")):
            return login_page(TOKEN_MESSAGE, lan_id, nxt)
        result = da_accounts.check_sign_in(settings, lan_id, request.form.get("password", ""))
        if not result.ok:
            return login_page(result.message, lan_id, nxt)
        start_session(settings, result.lan_id, result.full_name, result.session_version,
                      result.must_change_password)
        return redirect("/change-password" if result.must_change_password else nxt)

    @server.route("/request-account", methods=["GET", "POST"])
    def request_account():
        if request.method == "GET":
            return request_page()
        form = request.form
        if not token_is_good(form.get("token", "")):
            return request_page(message=TOKEN_MESSAGE)
        lan_id = form.get("lan_id", "")
        result = da_accounts.request_account(
            settings, lan_id, form.get("full_name", ""), form.get("email", ""),
            form.get("password", ""), form.get("confirm", ""), form.get("setup_code", ""))
        if not result.ok:  # never send passwords back into the page
            keep = {k: form.get(k, "") for k in ("lan_id", "full_name", "email")}
            return request_page(result.errors, keep)
        return request_sent_page(lan_id.strip().upper())  # same page for pending and active (L-4)

    @server.route("/change-password", methods=["GET", "POST"])
    def change_password():
        forced = bool(session.get("must_change"))
        if request.method == "GET":
            return change_password_page(forced)
        form = request.form
        if not token_is_good(form.get("token", "")):
            return change_password_page(forced, TOKEN_MESSAGE)
        result = da_accounts.change_password(
            settings, session["lan_id"], form.get("current", ""), form.get("new", ""),
            form.get("confirm", ""))
        if not result.ok:
            return change_password_page(forced, result.message)
        with open_db(settings.db_path) as conn:  # keep THIS session signed in (L-7)
            session["v"] = get_account(conn, session["lan_id"])["session_version"]
        session["must_change"] = False
        return redirect("/")

    @server.post("/logout")
    def logout():
        lan_id = session.get("lan_id")
        if lan_id and not token_is_good(request.form.get("token", "")):
            return redirect("/")  # a forged sign-out does nothing (S-3)
        if lan_id:
            add_admin_event("sign_out", session.get("name", lan_id), "signed out", lan_id=lan_id)
        session.clear()
        return redirect("/login")
