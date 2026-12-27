"""Clicks on the Admin console tab "AI scorecard" (Fix G41, Part D). Thin: the run is in
`agents/da_scorecard_job.py`, the scores in `da_scorecard_scores.py`, the files in
`da_scorecard_store.py`.

Every function starts with the Admin check of the session (D9)."""

import uuid
from datetime import timedelta

from dash import ALL, Input, Output, State, ctx, dcc, no_update
from dash.exceptions import PreventUpdate

from agents.da_access_denied import admin_or_refuse
from agents.da_current_user import acting_id
from agents.da_scorecard_checks import load_checks
from agents.da_scorecard_job import (
    ALREADY_RUNNING,
    ATTEMPTS,
    all_runs,
    folder_of,
    readiness,
    running_status,
    start_scorecard,
    stop_scorecard,
)
from agents.da_scorecard_pdf import pdf_file_name, scorecard_pdf
from agents.da_scorecard_scores import Verdict, compare, verdict
from agents.da_scorecard_set import load_set
from agents.da_scorecard_store import ScorecardError, mark_by_hand, readable
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_callbacks
from configs.da_config import Settings
from layouts import da_admin_scorecard_tab as tab_view
from layouts.da_admin_common import TAB_SCORECARD
from layouts.da_admin_page import ADMIN_TABS_ID
from pydantic_classes.da_scorecard_models import ScorecardRun

CALLS_FOR_A_TRY = 5  # an estimate, only for the question before the very first run
CALLS_FOR_A_BUILD = 40  # the same, for the question before the first full check (Fix G42)


def get_scorecard_settings() -> Settings:
    """The Admin console's settings (a test that replaces those covers this tab too)."""
    return admin_callbacks.get_admin_settings()


def verdict_of(run: ScorecardRun, runs: list[ScorecardRun], against: str | None = None) -> Verdict:
    """Against the chosen run, else against the last complete one before it."""
    chosen = next((r for r in runs if r.run_id == against), None)
    if chosen is not None:
        return compare(run, chosen)
    return verdict(run, [r for r in runs if r.started < run.started])


def shown_run(runs: list[ScorecardRun], shown: str | None) -> ScorecardRun | None:
    """The chosen run, else the newest one."""
    return next((r for r in runs if r.run_id == shown), runs[0] if runs else None)


def draw_scorecard(
    settings: Settings, tab: str, shown: str | None = None, against: str | None = None,
    number: int | None = None,
) -> dict:  # fmt: skip
    """Everything on the tab, by output name; nothing for another tab or a non-Admin."""
    if tab != TAB_SCORECARD or not admin_or_refuse(settings, "draw_scorecard"):
        raise PreventUpdate
    stored = all_runs(settings)
    runs = readable(stored)
    latest = next((r for r in runs if r.status == "complete"), runs[0] if runs else None)
    run = shown_run(runs, shown)
    found = verdict_of(run, runs, against) if run else None
    status, problem = running_status(settings), readiness(settings).problem
    complete = [r for r in runs if r.status == "complete" and r is not run]
    return {
        "top": tab_view.top_content(latest, verdict_of(latest, runs) if latest else None),
        "run_off": bool(status or problem),
        "why_off": f"{ALREADY_RUNNING}." if status else problem,
        "stop": tab_view.SHOW if status else tab_view.HIDE,
        "progress": tab_view.progress_content(status),
        "poll_off": not status,
        "table": tab_view.table_content(run, found, number),
        "full_off": bool(status or problem),
        "detail": tab_view.detail_content(run, number),
        "builds": tab_view.builds_content(run, found),
        "runs": tab_view.runs_content(stored),
        "shown": _choices(runs),
        "against": _choices(complete),
        "pdf_off": run is None,
    }


def _choices(runs: list[ScorecardRun]) -> list[dict]:
    return [{"value": r.run_id, "label": tab_view.run_label(r)} for r in runs]


def ask_to_start(settings: Settings, full: bool = False) -> str:
    """D2: the question before a run, or the reason why none can start. The numbers come from the
    last complete run of the same kind."""
    if not admin_or_refuse(settings, "ask_to_start"):
        raise PreventUpdate
    ready = readiness(settings)
    if ready.problem:
        return ready.problem
    complete = [r for r in readable(all_runs(settings)) if r.status == "complete"]
    last_full = next((r for r in complete if r.full), None)
    if full and last_full:
        calls = _calls(last_full.tries) + _calls(last_full.builds)
        return tab_view.start_text(calls, ready.model, _took(last_full))
    calls, took = _quick_numbers(complete, last_full)
    if full:  # the programs were never built, so nobody knows how long that takes
        calls, took = calls + len(load_checks().programs) * CALLS_FOR_A_BUILD, None
    return tab_view.start_text(calls, ready.model, took)


def _quick_numbers(
    complete: list[ScorecardRun], last_full: ScorecardRun | None
) -> tuple[int, timedelta | None]:
    """AI calls and time of the last quick check, else of the tries of the last full check, else an
    estimate."""
    quick = next((r for r in complete if not r.full), None)
    if quick:
        return _calls(quick.tries), _took(quick)
    if last_full:
        return _calls(last_full.tries), timedelta(seconds=sum(t.seconds for t in last_full.tries))
    return len(load_set().requests) * ATTEMPTS * CALLS_FOR_A_TRY, None


def _calls(results: list) -> int:
    return sum(result.calls for result in results)


def _took(run: ScorecardRun) -> timedelta | None:
    return run.ended - run.started if run.ended else None


def start_run(settings: Settings, full: bool = False) -> str:
    """Start pressed: "" when it runs now, else the reason (it stays in the box)."""
    if not admin_or_refuse(settings, "start_run"):
        raise PreventUpdate
    started, message = start_scorecard(settings, acting_id(settings), full=full)
    return "" if started else message


def stop_run(settings: Settings) -> str:
    if not admin_or_refuse(settings, "stop_run"):
        raise PreventUpdate
    stop_scorecard(settings)
    return "Stopping. The app ends the question it is on first."


def look_at_progress(settings: Settings) -> list | None:
    """The progress line and bar, or None when the run has ended."""
    if not admin_or_refuse(settings, "look_at_progress"):
        raise PreventUpdate
    return tab_view.progress_content(running_status(settings)) or None


def set_by_hand(settings: Settings, button: dict, notes: dict[tuple, str]) -> str:
    """D6: Pass or Not pass on one try. Returns "" when it is saved, else what is wrong."""
    if not admin_or_refuse(settings, "set_by_hand"):
        raise PreventUpdate
    key = (button["run"], button["number"], button["attempt"])
    try:
        mark_by_hand(
            folder_of(settings), *key, bool(button["passed"]), notes.get(key) or "",
            acting_id(settings),
        )  # fmt: skip
    except ScorecardError as error:
        return str(error)
    return ""


def pdf_action(settings: Settings, shown: str | None, against: str | None) -> dict:
    """D8: the download of the run in the table, with the same comparison."""
    if not admin_or_refuse(settings, "scorecard_pdf"):
        raise PreventUpdate
    runs = readable(all_runs(settings))
    run = shown_run(runs, shown)
    if run is None:
        raise PreventUpdate
    data = scorecard_pdf(run, verdict_of(run, runs, against), tab_view.facts(run))
    return dcc.send_bytes(data, pdf_file_name(run))


def _clicked():
    """The id of the button that was really clicked. A button that was only drawn has no clicks."""
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return ctx.triggered_id


def register_da_admin_scorecard_callbacks(app) -> None:
    ids = tab_view
    app.callback(
        output={
            "top": Output(ids.TOP_ID, "children"),
            "run_off": Output(ids.RUN_ID, "disabled"),
            "full_off": Output(ids.FULL_ID, "disabled"),
            "why_off": Output(ids.WHY_OFF_ID, "children"),
            "stop": Output(ids.STOP_BOX_ID, "style"),
            "progress": Output(ids.PROGRESS_ID, "children"),
            "poll_off": Output(ids.POLL_ID, "disabled"),
            "table": Output(ids.TABLE_ID, "children"),
            "detail": Output(ids.DETAIL_ID, "children"),
            "builds": Output(ids.BUILDS_ID, "children"),
            "runs": Output(ids.RUNS_ID, "children"),
            "shown": Output(ids.SHOWN_ID, "data"),
            "against": Output(ids.AGAINST_ID, "data"),
            "pdf_off": Output(ids.PDF_ID, "disabled"),
        },
        inputs={
            "tab": Input(ADMIN_TABS_ID, "value"),
            "shown": Input(ids.SHOWN_ID, "value"),
            "against": Input(ids.AGAINST_ID, "value"),
            "number": Input(ids.PICK_ID, "data"),
            "_refresh": Input(ids.REFRESH_ID, "data"),
        },
    )(
        lambda tab, shown, against, number, _refresh: draw_scorecard(
            get_scorecard_settings(), tab, shown, against, number
        )
    )

    def on_row(_clicks):
        return _clicked()["number"], ""

    app.callback(
        Output(ids.PICK_ID, "data"),
        Output(ids.HAND_ERROR_ID, "children"),
        Input({"type": ids.ROW_TYPE, "number": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )(on_row)

    def on_run_box(_run, _full, _start, _cancel, kind):
        """One box for both checks. `kind` remembers which button opened it, for Start."""
        button = _clicked()
        if button == ids.CANCEL_ID:
            return False, no_update, no_update, no_update, no_update
        if button in (ids.RUN_ID, ids.FULL_ID):
            full = button == ids.FULL_ID
            question = ask_to_start(get_scorecard_settings(), full)
            return True, question, no_update, ids.start_title(full), full
        problem = start_run(get_scorecard_settings(), bool(kind))
        refresh = no_update if problem else uuid.uuid4().hex
        return bool(problem), problem or no_update, refresh, no_update, no_update

    app.callback(
        Output(ids.MODAL_ID, "opened"),
        Output(ids.MODAL_TEXT_ID, "children"),
        Output(ids.REFRESH_ID, "data"),
        Output(ids.MODAL_ID, "title"),
        Output(ids.KIND_ID, "data"),
        Input(ids.RUN_ID, "n_clicks"),
        Input(ids.FULL_ID, "n_clicks"),
        Input(ids.START_ID, "n_clicks"),
        Input(ids.CANCEL_ID, "n_clicks"),
        State(ids.KIND_ID, "data"),
        prevent_initial_call=True,
    )(on_run_box)

    def on_stop(_clicks):
        _clicked()
        return stop_run(get_scorecard_settings())

    app.callback(
        Output(ids.WHY_OFF_ID, "children", allow_duplicate=True),
        Input(ids.STOP_ID, "n_clicks"),
        prevent_initial_call=True,
    )(on_stop)

    def on_pdf(_clicks, shown, against):
        _clicked()
        return pdf_action(get_scorecard_settings(), shown, against)

    app.callback(
        Output(ids.PDF_FILE_ID, "data"),
        Input(ids.PDF_ID, "n_clicks"),
        State(ids.SHOWN_ID, "value"),
        State(ids.AGAINST_ID, "value"),
        prevent_initial_call=True,
    )(on_pdf)

    def on_look(_n):
        progress = look_at_progress(get_scorecard_settings())
        # The end of the run: draw the whole tab again, which also ends this looking.
        return (no_update, uuid.uuid4().hex) if progress is None else (progress, no_update)

    app.callback(
        Output(ids.PROGRESS_ID, "children", allow_duplicate=True),
        Output(ids.REFRESH_ID, "data", allow_duplicate=True),
        Input(ids.POLL_ID, "n_intervals"),
        prevent_initial_call=True,
    )(on_look)

    def on_mark(_clicks, values, note_ids):
        button = _clicked()
        notes = {
            (i["run"], i["number"], i["attempt"]): value
            for i, value in zip(note_ids, values, strict=True)
        }
        problem = set_by_hand(get_scorecard_settings(), button, notes)
        return problem, no_update if problem else uuid.uuid4().hex

    mark = {"type": ids.MARK_TYPE, "passed": ALL, "run": ALL, "number": ALL, "attempt": ALL}
    note = {"type": ids.NOTE_TYPE, "run": ALL, "number": ALL, "attempt": ALL}
    app.callback(
        Output(ids.HAND_ERROR_ID, "children", allow_duplicate=True),
        Output(ids.REFRESH_ID, "data", allow_duplicate=True),
        Input(mark, "n_clicks"),
        State(note, "value"),
        State(note, "id"),
        prevent_initial_call=True,
    )(on_mark)
