"""Clicks on the Admin console Users tab (fix G29: A-1 to A-4, A-6). Thin: the rules are in
`agents/da_users_actions.py` and `agents/da_accounts.py`.

Every function starts with the Admin check of the session (S-2); a Developer who forges a call is
refused and the refusal is audited.
"""

import uuid

from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from agents.da_access_denied import admin_or_refuse
from agents.da_current_user import acting_id
from agents.da_users_actions import run_user_action
from agents.da_users_list import admin_card, admin_file_missing, counts, filter_rows, user_rows
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_callbacks
from configs.da_config import Settings
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account
from layouts import da_admin_users_tab as users
from layouts.da_admin_common import TAB_USERS
from layouts.da_admin_page import ADMIN_TABS_ID


def get_users_settings() -> Settings:
    """The Admin console's settings (a test that replaces those covers this tab too)."""
    return admin_callbacks.get_admin_settings()


def draw_users(settings: Settings, tab: str, search: str | None, status: str | None):
    """(table, chip data, Admin list card) for the tab; nothing for another tab or a non-Admin."""
    if tab != TAB_USERS or not admin_or_refuse(settings, "draw_users"):
        raise PreventUpdate
    rows = user_rows(settings, acting_id(settings))
    error, people = admin_card(settings)
    return (
        users.users_table(filter_rows(rows, search or "", status or "all")),
        users.chip_data(counts(rows)),
        users.admins_card(error, people, admin_file_missing(settings)),
    )


def open_confirm(settings: Settings, action: str, lan_id: str):
    """(opened, pending, title, reason box style, edit box style, name, email) for one button."""
    if not admin_or_refuse(settings, "open_confirm"):
        raise PreventUpdate
    with open_db(settings.db_path) as conn:
        row = get_account(conn, lan_id)
    if row is None or action not in users.LABELS:
        raise PreventUpdate
    return (
        True, {"action": action, "lan_id": row["lan_id"], "name": row["full_name"]},
        users.modal_title_text(action, row["full_name"]),
        users.SHOW if action == "reject" else users.HIDE,
        users.SHOW if action == "edit" else users.HIDE,
        row["full_name"], row["email"],
    )  # fmt: skip


def confirm_action(settings: Settings, pending: dict | None, reason, name, email):
    """(modal stays open?, error text, refresh token, side card). A failure keeps the box open."""
    if not pending or not admin_or_refuse(settings, "confirm_action"):
        raise PreventUpdate
    result = run_user_action(
        settings, pending["action"], pending["lan_id"], reason or "", name or "", email or ""
    )
    if not result.ok:
        return True, result.message, no_update, no_update
    card = (
        users.temp_password_card(pending["name"], result.temp_password)
        if result.temp_password else []
    )
    return False, "", uuid.uuid4().hex, card


def register_da_admin_users_callbacks(app) -> None:
    app.callback(
        Output(users.TABLE_ID, "children"),
        Output(users.STATUS_ID, "data"),
        Output(users.ADMINS_ID, "children"),
        Input(ADMIN_TABS_ID, "value"),
        Input(users.SEARCH_ID, "value"),
        Input(users.STATUS_ID, "value"),
        Input(users.REFRESH_ID, "data"),
    )(lambda tab, search, status, _refresh: draw_users(get_users_settings(), tab, search, status))

    def on_button(_clicks):
        triggered = ctx.triggered_id
        if not isinstance(triggered, dict) or not ctx.triggered[0]["value"]:
            raise PreventUpdate  # a redrawn button starts at 0 clicks: not a click
        return open_confirm(get_users_settings(), triggered["action"], triggered["lan"])

    app.callback(
        Output(users.MODAL_ID, "opened"),
        Output(users.PENDING_ID, "data"),
        Output(users.MODAL_ID, "title"),
        Output(users.REASON_BOX_ID, "style"),
        Output(users.EDIT_BOX_ID, "style"),
        Output(users.NAME_ID, "value"),
        Output(users.EMAIL_ID, "value"),
        Input({"type": users.ACTION_TYPE, "action": ALL, "lan": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )(on_button)

    def on_confirm(_confirm, _cancel, pending, reason, name, email):
        if ctx.triggered_id == users.CANCEL_ID:
            return False, "", no_update, no_update
        if not ctx.triggered[0]["value"]:
            raise PreventUpdate
        return confirm_action(get_users_settings(), pending, reason, name, email)

    app.callback(
        Output(users.MODAL_ID, "opened", allow_duplicate=True),
        Output(users.ERROR_ID, "children"),
        Output(users.REFRESH_ID, "data", allow_duplicate=True),
        Output(users.SIDE_ID, "children"),
        Input(users.CONFIRM_ID, "n_clicks"),
        Input(users.CANCEL_ID, "n_clicks"),
        State(users.PENDING_ID, "data"),
        State(users.REASON_ID, "value"),
        State(users.NAME_ID, "value"),
        State(users.EMAIL_ID, "value"),
        prevent_initial_call=True,
    )(on_confirm)
