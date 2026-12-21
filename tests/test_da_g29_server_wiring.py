import re
from datetime import UTC, datetime

import pytest

from agents import da_accounts, da_current_user
from agents.da_admin_audit import read_admin_events
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from callbacks.screen_callbacks.da_admin_page_callbacks import admin_content
from callbacks.screen_callbacks.da_inbox_page_callbacks import inbox_view
from layouts.da_admin_page import ADMIN_PATH
from layouts.da_inbox_page import INBOX_PATH
from tests.da_tree import all_text, components
from web import da_home_web_server as server

GOOD = "correct horse battery"
NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


@pytest.fixture
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


def make_app(make_settings, monkeypatch, **changes):
    settings = make_settings(**changes)
    monkeypatch.setattr(server, "get_settings", lambda: settings)
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings, server.create_app()


def sign_in(client, settings, lan_id):
    da_accounts.request_account(settings, lan_id, "Dee One", f"{lan_id.lower()}@uobgroup.com",
                                GOOD, GOOD, now=NOW)
    da_accounts.approve(settings, lan_id, "ADM001")
    page = client.get("/login").text
    token = re.search(r"name='token' value='([^']+)'", page).group(1)
    client.post("/login", data={"token": token, "lan_id": lan_id, "password": GOOD})


def hidden_links(node, found=None):
    """{label: is it hidden} for the Admin and Inbox NavLinks in a /_dash-layout answer."""
    found = {} if found is None else found
    if isinstance(node, dict):
        props = node.get("props", {})
        if node.get("type") == "NavLink" and props.get("label") in ("Admin", "Inbox"):
            found[props["label"]] = (props.get("style") or {}).get("display") == "none"
        for value in node.values():
            hidden_links(value, found)
    elif isinstance(node, list):
        for value in node:
            hidden_links(value, found)
    return found


def test_g29_1_a_plain_create_app_is_guarded(make_settings, monkeypatch, strict):
    _, app = make_app(make_settings, monkeypatch)
    client = app.server.test_client()

    assert client.get("/").headers["Location"].startswith("/login?next=")
    assert client.get("/admin").status_code == 302
    assert client.get("/inbox").status_code == 302
    assert client.post("/_dash-update-component").status_code == 401
    assert client.get("/login").status_code == 200


def test_main_uses_the_default_so_it_is_guarded(make_settings, published_rulebook, monkeypatch):
    seen = {}
    real = server.create_app
    monkeypatch.setattr(server, "create_app", lambda *a, **k: seen.update(a=a, k=k) or real())
    monkeypatch.setattr(server.Dash, "run", lambda self, **kwargs: None, raising=True)
    settings = make_settings()
    monkeypatch.setattr(server, "get_settings", lambda: settings)

    assert server.main() == 0
    assert seen == {"a": (), "k": {}}


def test_g29_9_and_18_header_and_menu_follow_the_person(make_settings, monkeypatch, strict):
    settings, app = make_app(make_settings, monkeypatch, admin_ids=("ADM001",))
    dev, admin = app.server.test_client(), app.server.test_client()
    sign_in(dev, settings, "DEV001")
    sign_in(admin, settings, "ADM001")

    page = dev.get("/").text
    assert "Sign in" not in page[:200]  # the person got the app, not the sign-in page
    layout = dev.get("/_dash-layout").get_json()
    text = str(layout)
    assert "DEV001 · Developer" in text and "Change password" in text and "Sign out" in text
    assert "/logout" in text
    assert hidden_links(layout) == {"Admin": True, "Inbox": True}  # kept in the page, not shown
    admin_layout = admin.get("/_dash-layout").get_json()
    assert "ADM001 · Admin" in str(admin_layout)
    assert hidden_links(admin_layout) == {"Admin": False, "Inbox": False}


def test_old_layout_is_a_plain_component_with_the_test_switch(make_settings, monkeypatch):
    _, app = make_app(make_settings, monkeypatch)

    links = components(app.layout, "NavLink")
    assert [link.label for link in links] == ["Developer Assistant", "Admin", "Inbox"]


def test_as_query_is_ignored(make_settings, monkeypatch, strict):
    settings, app = make_app(make_settings, monkeypatch)
    client = app.server.test_client()
    sign_in(client, settings, "DEV001")

    assert "DEV001 · Developer" in str(client.get("/_dash-layout?as=ADM001").get_json())


def test_g29_9_a_developer_sees_the_no_access_card_and_it_is_audited(
    make_settings, published_rulebook, monkeypatch, strict
):
    settings, app = make_app(make_settings, monkeypatch, admin_ids=("ADM001",))
    client = app.server.test_client()
    sign_in(client, settings, "DEV001")

    with app.server.test_request_context():
        with client.session_transaction() as saved:
            data = dict(saved)
        from flask import session

        session.update(data)
        seen = []
        card = admin_content(settings, ADMIN_PATH, "?tab=users", on_denied=seen.append)
        inbox = inbox_view(settings, INBOX_PATH, "", "DEV001", on_denied=seen.append)

    assert "You don't have access to this page" in all_text(card)
    assert "/admin?tab=users" in all_text(card) and "Go to Home" in all_text(card)
    assert "Admins" in all_text(inbox.listing[0])
    assert seen == ["/admin?tab=users", "/inbox"]


def test_the_registered_page_callback_writes_access_denied(
    make_settings, published_rulebook, monkeypatch, strict
):
    settings, app = make_app(make_settings, monkeypatch)
    client = app.server.test_client()
    sign_in(client, settings, "DEV001")
    from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb

    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    with client.session_transaction() as saved:
        data = dict(saved)
    with app.server.test_request_context():
        from flask import session

        session.update(data)
        callback = next(
            f for k, f in app.callback_map.items() if "da-admin-content" in k or "admin" in k
        )
        callback["callback"].__wrapped__("/admin", "?tab=users", None)

    events = [e for e in read_admin_events() if e["kind"] == "access_denied"]
    assert events and events[-1]["lan_id"] == "DEV001"
    assert events[-1]["text"] == "opened /admin?tab=users"
