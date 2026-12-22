"""Clicks on the Refine parts of the Developer Assistant screen (Phase 8 step 16b). Thin (R12):
every check lives in the engine functions that `da_refine_actions` calls.

The functions are at the top so tests can call them; `register_da_refine_callbacks` attaches them.
Re-scan and Restore build N run in the browser (step 16c), so they are not here.

AS400 picture: the function-key program of a 5250 screen. A key press names an action, the program
calls the one routine for it and then redraws the screen.
"""

from dash import ALL, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from agents import da_build_runner as build_runner
from agents import da_refine_lanes as lanes
from agents.da_ai_lock import AiBusyError, ai_turn
from agents.da_refine_actions import (
    SHOWN_CHAIN_ERRORS,
    Outcome,
    perform_pick,
    perform_refine,
)
from agents.da_refine_describe import describe_for_box
from agents.da_request_owner import owner_or_refuse
from db_table_functions.db_tbl_da_understand import StaleRevisionError
from layouts.da_build_panel import ADD_CASE_FIELD_TYPE, ADD_CASE_TYPE
from layouts.da_developer_assistant_page import (
    BUSY_ID,
    DESCRIBE_TYPE,
    MESSAGE_ID,
    REFINE_TYPE,
    REFRESH_ID,
    STATE_ID,
    TEXT_ID,
)
from layouts.da_refine_panels import CONFLICT_PICK_TYPE

SHOWN_ERRORS = SHOWN_CHAIN_ERRORS  # AiBusyError is an UnderstandError, so it is shown too
BUSY = [(Output(BUSY_ID, "style"), {"display": "block"}, {"display": "none"})]
CONFIRM_KEY = "confirm_v2"
# G24 V5: the Refine buttons show "loading" (greyed, no click) while a click runs, so a second
# click cannot start. Not `disabled`: Dash would set it back to False when the run ends, and undo
# a button the server drew off (found in the browser test, G24-9).
GREYED = [*BUSY, (Output({"type": REFINE_TYPE, "index": ALL}, "loading"), True, False)]


def run_refine(settings, key: str, state: dict, text: str = "", arg: str = "") -> str:
    """Call the one action a key stands for, start the build runner when the action began a build,
    and return the message line (empty when all went well). Errors the developer can read are
    raised for the caller to show."""
    request_id = state.get("request_id")
    if not owner_or_refuse(settings, request_id, "run_refine"):  # G29 R-5
        raise PreventUpdate
    # The build screen's revision is the BUILD revision; other screens have none to send.
    build_revision = state.get("revision") if state.get("build") else 0
    outcome: Outcome = perform_refine(
        settings, key, request_id, state.get("refine_revision", 0), text, arg, build_revision or 0
    )
    if outcome.job == "build":
        build_runner.submit_build(settings, request_id)
    return outcome.message


def handle_refine_button(settings, trigger, clicks_value, state, refresh, text=""):
    """A Refine button was pressed. `trigger` is its pattern id; the index is the action key.
    `text` is the box (the reason for Ask for an exception and Not needed).
    Returns (refresh counter, message under the chat)."""
    state = state or {}
    if not isinstance(trigger, dict) or not clicks_value or not state.get("refine"):
        raise PreventUpdate
    try:
        with ai_turn(state.get("request_id")):
            message = run_refine(settings, trigger["index"], state, text or "")
    except StaleRevisionError:
        return _redraw_stale(settings, trigger["index"], state, refresh)
    except AiBusyError as error:
        if trigger["index"] == CONFIRM_KEY:  # G24 V5: a second Confirm v2 while one runs is ignored
            return no_update, no_update
        return no_update, str(error)
    except SHOWN_ERRORS as error:
        return no_update, str(error)
    return (refresh or 0) + 1, message


def _redraw_stale(settings, key: str, state: dict, refresh):
    """G24 V4 and V5: the screen was older than the server. Redraw the latest state. A Confirm v2
    that arrives after the version was saved (the step moved on) is a double click: no line. Any
    other old click gets one chat line, never the red stale-window text."""
    request_id = state.get("request_id")
    now = lanes.get_refine_state(settings, request_id)
    moved_on = key == CONFIRM_KEY and now is not None and now.step != lanes.STEP_REQ_CHECKPOINT
    if not moved_on:
        lanes.say_out_of_date(settings, request_id)
    return (refresh or 0) + 1, ""


def handle_conflict_pick(settings, trigger, clicks_value, state, refresh):
    """Keep mine or Take the AI's for one place. Returns (refresh counter, message)."""
    state = state or {}
    if not isinstance(trigger, dict) or not clicks_value or not state.get("build"):
        raise PreventUpdate
    if not owner_or_refuse(settings, state.get("request_id"), "handle_conflict_pick"):  # R-5
        raise PreventUpdate
    try:
        perform_pick(
            settings,
            state.get("request_id"),
            trigger["path"],
            trigger["conflict"],
            trigger["choice"],
            state.get("revision"),
        )
    except SHOWN_ERRORS as error:
        return no_update, str(error)
    return (refresh or 0) + 1, ""


def handle_add_case(settings, fields: dict, state, refresh):
    """Add a test case: `fields` holds the criterion and the typed words.
    Returns (refresh, message). The Tester call and the sandbox run take a while; the busy mode
    covers the wait."""
    state = state or {}
    if not state.get("refine"):
        raise PreventUpdate
    text, criterion = fields.get("text") or "", fields.get("criterion") or ""
    try:
        with ai_turn(state.get("request_id")):
            message = run_refine(settings, "add_case", state, text=text, arg=criterion)
    except SHOWN_ERRORS as error:
        return no_update, str(error)
    return (refresh or 0) + 1, message


def handle_describe(settings, clicks_value, state):
    """Let the AI describe it: returns (text box value, message). The draft is never sent; a failed
    call leaves the box as it was."""
    state = state or {}
    if not clicks_value or not state.get("refine"):
        raise PreventUpdate
    if not owner_or_refuse(settings, state.get("request_id"), "handle_describe"):  # R-5
        raise PreventUpdate
    try:
        with ai_turn(state.get("request_id")):
            draft = describe_for_box(
                settings, state.get("request_id"), state.get("refine_revision", 0)
            )
    except SHOWN_ERRORS as error:
        return no_update, str(error)
    return draft, ""


def register_da_refine_callbacks(app, current_settings) -> None:
    """Attach the Refine clicks. `current_settings` is called at click time (tests replace it)."""

    def on_describe(clicks, state):
        if not ctx.triggered or not ctx.triggered[0]["value"]:
            raise PreventUpdate
        return handle_describe(current_settings(), True, state)

    app.callback(
        Output(TEXT_ID, "value", allow_duplicate=True),
        Output(MESSAGE_ID, "children", allow_duplicate=True),
        Input({"type": DESCRIBE_TYPE, "index": ALL}, "n_clicks"),
        State(STATE_ID, "data"),
        running=BUSY,
        prevent_initial_call=True,
    )(on_describe)

    def on_refine_button(clicks, state, refresh, text):
        trigger = ctx.triggered_id
        if trigger is None or not ctx.triggered[0]["value"]:
            raise PreventUpdate
        return handle_refine_button(current_settings(), trigger, True, state, refresh, text)

    def on_conflict_pick(clicks, state, refresh):
        trigger = ctx.triggered_id
        if trigger is None or not ctx.triggered[0]["value"]:
            raise PreventUpdate
        return handle_conflict_pick(current_settings(), trigger, True, state, refresh)

    def on_add_case(clicks, values, state, refresh):
        if not ctx.triggered or not ctx.triggered[0]["value"]:
            raise PreventUpdate
        boxes = ctx.states_list[0]
        fields = {box["id"]["index"]: value for box, value in zip(boxes, values, strict=True)}
        return handle_add_case(current_settings(), fields, state, refresh)

    app.callback(
        Output(REFRESH_ID, "data", allow_duplicate=True),
        Output(MESSAGE_ID, "children", allow_duplicate=True),
        Input({"type": REFINE_TYPE, "index": ALL}, "n_clicks"),
        State(STATE_ID, "data"),
        State(REFRESH_ID, "data"),
        State(TEXT_ID, "value"),
        running=GREYED,
        prevent_initial_call=True,
    )(on_refine_button)
    app.callback(
        Output(REFRESH_ID, "data", allow_duplicate=True),
        Output(MESSAGE_ID, "children", allow_duplicate=True),
        Input(
            {"type": CONFLICT_PICK_TYPE, "path": ALL, "conflict": ALL, "choice": ALL}, "n_clicks"
        ),
        State(STATE_ID, "data"),
        State(REFRESH_ID, "data"),
        running=BUSY,
        prevent_initial_call=True,
    )(on_conflict_pick)
    app.callback(
        Output(REFRESH_ID, "data", allow_duplicate=True),
        Output(MESSAGE_ID, "children", allow_duplicate=True),
        Input({"type": ADD_CASE_TYPE, "index": ALL}, "n_clicks"),
        State({"type": ADD_CASE_FIELD_TYPE, "index": ALL}, "value"),
        State(STATE_ID, "data"),
        State(REFRESH_ID, "data"),
        running=BUSY,
        prevent_initial_call=True,
    )(on_add_case)
