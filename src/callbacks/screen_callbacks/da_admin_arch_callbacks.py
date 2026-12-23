"""Callbacks of the architecture report buttons (Upgrade I A2 to A4). Admin only. Thin: the work is
in agents/da_arch_report.py."""

from dash import ALL, Input, Output, State, ctx, dcc, no_update
from dash.exceptions import PreventUpdate

from agents.da_access_denied import admin_or_refuse
from agents.da_arch_report import (
    latest_run,
    pdf_download_data,
    start_arch_report,
    summary_line,
)
from agents.da_current_user import acting_id
from callbacks.screen_callbacks.da_admin_page_callbacks import get_admin_settings
from layouts.da_admin_arch_bar import ARCH_NOTE_TYPE, ARCH_PDF_TYPE, ARCH_RUN_TYPE
from layouts.da_admin_page import DATA_VERSION_ID, IMPACT_FILE_ID


def run_action(settings) -> str:
    """The note under the buttons after Run: why it did not start, or that it did."""
    if not admin_or_refuse(settings, "run_action"):
        raise PreventUpdate
    return start_arch_report(settings, acting_id(settings))[1]


def pdf_action(settings):
    """The dcc.Download data for the newest run, or None when nothing has run yet."""
    if not admin_or_refuse(settings, "pdf_action"):
        raise PreventUpdate
    found = pdf_download_data(settings.db_path)
    return dcc.send_bytes(found[0], found[1]) if found else None


def last_run_note(settings) -> str:
    return summary_line(latest_run(settings.db_path))


def notes_to_show(newest: str, notes: list, triggered) -> list:
    """The line of each report bar. A job that starts or ends (`triggered` is set) writes them all;
    a tab that was just built only fills its own empty line, so a "started" note on another tab
    stays (Fix G37 B5)."""
    return [newest if triggered or not note else no_update for note in notes]


def register_arch_callbacks(app) -> None:
    notes = Output({"type": ARCH_NOTE_TYPE, "where": ALL}, "children", allow_duplicate=True)

    @app.callback(
        notes,
        Input({"type": ARCH_RUN_TYPE, "where": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def on_run(_clicks):
        if not ctx.triggered or not ctx.triggered[0]["value"]:
            raise PreventUpdate
        return [run_action(get_admin_settings())] * len(ctx.outputs_list)

    @app.callback(
        Output({"type": ARCH_NOTE_TYPE, "where": ALL}, "children"),
        Input(DATA_VERSION_ID, "data"),
        State({"type": ARCH_NOTE_TYPE, "where": ALL}, "children"),
    )
    def on_open_or_job_end(_data, notes):
        return notes_to_show(last_run_note(get_admin_settings()), notes, ctx.triggered_id)

    @app.callback(
        Output(IMPACT_FILE_ID, "data", allow_duplicate=True),
        Input({"type": ARCH_PDF_TYPE, "where": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def on_pdf(_clicks):
        if not ctx.triggered or not ctx.triggered[0]["value"]:
            raise PreventUpdate
        data = pdf_action(get_admin_settings())
        if data is None:
            raise PreventUpdate
        return data
