"""Clicks in the question popup (Fix G12 Q1, Q3, Q4). Thin (R12): the checks live in
`da_understand_answers` and `da_question_popup`.

Like the function keys of a 5250 panel: Enter (Next) saves the field and shows the next one, F12
(Back) goes one back, and the last Enter runs the batch. The functions are at the top so tests can
call them; `register_da_question_popup_callbacks` attaches them.
"""

import json

from dash import Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate

from agents import da_approach_flow as approach_flow
from agents import da_refine_lanes as lanes
from agents.da_ai_lock import locked_call
from agents.da_approach_questions import approach_questions
from agents.da_question_popup import (
    APPROACH_PREFIX,
    REVISION_PREFIX,
    find_question,
    popup_questions,
)
from agents.da_refine_questions import answer_revision_question, revision_questions
from agents.da_request_owner import owner_or_refuse
from agents.da_understand_answers import popup_back, popup_next
from db_table_functions.da_db import DatabaseBusyError
from db_table_functions.db_tbl_da_understand import (
    StaleRevisionError,
    UnderstandError,
    get_session,
)
from layouts.da_developer_assistant_page import BUSY_ID, MESSAGE_ID, REFRESH_ID, STATE_ID
from layouts.da_question_popup_layout import (
    CARD_HIDDEN,
    CARD_SHOWN,
    COMPOSER_SLOT_ID,
    HIDDEN,
    PICK_HINT,
    QUESTION_BACK_ID,
    QUESTION_DRAFT_ID,
    QUESTION_ERROR_ID,
    QUESTION_HINT_ID,
    QUESTION_KEY_ID,
    QUESTION_LATER_ID,
    QUESTION_MODAL_ID,
    QUESTION_NEXT_ID,
    QUESTION_OPTIONS_ID,
    QUESTION_REOPEN_ID,
    QUESTION_TEXT_ID,
    box_for,
)
from web.da_workspace_bridge import clientside_function

SHOWN_ERRORS = (UnderstandError, DatabaseBusyError)
HIDE_JSON = json.dumps(HIDDEN)
CARD_SHOWN_JSON = json.dumps(CARD_SHOWN)
CARD_HIDDEN_JSON = json.dumps(CARD_HIDDEN)
# Answer later hides the card and shows the composer; Reopen does the reverse.
FLIP_BODY = f"""
const trigger = dash_clientside.callback_context.triggered[0];
const nothing = window.dash_clientside.no_update;
if (!trigger || !trigger.value) {{ return [nothing, nothing]; }}
return trigger.prop_id.startsWith('{QUESTION_LATER_ID}')
    ? [{CARD_HIDDEN_JSON}, {{}}]
    : [{CARD_SHOWN_JSON}, {HIDE_JSON}];
"""

# C5: keys 1 to 9 pick that option while the focus is not in a text box; the focus goes to the
# chosen option when a new question is drawn. Enter in the reason box adds a line (it is not the
# chat box) and Enter on Next or Finish is the browser's own button press. Nothing is decided here
# (R12): a key only clicks the radio, so the normal answer path runs. It runs inside the
# Enter-to-send callback (ENTER_TO_SEND_JS), which already fires on every page redraw; a second
# callback writing the same output is refused by Dash in the browser.
KEYS_BODY = f"""
const card = () => document.getElementById('{QUESTION_MODAL_ID}');
const radios = () => Array.from(card() ? card().querySelectorAll('input[type=radio]') : []);
if (!window.daCardKeys) {{
    window.daCardKeys = true;
    document.addEventListener('keydown', function (event) {{
        const target = event.target;
        if (!card() || card().offsetParent === null || !/^[1-9]$/.test(event.key)) {{ return; }}
        if (event.ctrlKey || event.altKey || event.metaKey || event.isComposing) {{ return; }}
        if (target && (target.tagName === 'TEXTAREA' || target.type === 'text')) {{ return; }}
        const radio = radios()[Number(event.key) - 1];
        if (radio) {{ radio.click(); radio.focus(); }}
    }});
}}
const shown = card() && card().offsetParent !== null;
const body = document.getElementById('da-question-body');
const seen = shown && body ? card().firstChild.textContent + body.textContent : '';
if (seen && seen !== window.daCardSeen) {{
    window.daCardSeen = seen;
    const pick = radios().find(r => r.checked) || radios()[0];
    if (pick) {{ pick.focus(); }}
}} else if (!seen) {{ window.daCardSeen = ''; }}
"""

# C8: the card remembers what was picked or typed and not yet sent. A user change saves the draft
# with the question's key. When a card is drawn (the key input fired) and the saved key is the same
# question, the draft is written back (a redraw); a different key means a new question, so the
# server's values stand and become the new draft. One callback holds both jobs: Dash allows an id as
# Input and Output together only inside one callback.
DRAFT_BODY = """
function(option, text, key, draft) {
    const nothing = window.dash_clientside.no_update;
    if (!window.daDraftListener) {
        window.daDraftListener = true;
        // the time of the user's last keystroke or pick inside the card ("change" on blur is left
        // out: it comes with no new value)
        document.addEventListener('input', function (event) {
            const t = event.target;
            if (t && t.closest && t.closest('#CARD_ID')) { window.daLastInput = Date.now(); }
        }, true);
    }
    const now = Date.now();
    const fired = window.dash_clientside.callback_context.triggered.map(t => t.prop_id);
    // A card being drawn fires the key input (an edit never does).
    const drawn = fired.some(id => id.startsWith('KEY_ID'));
    // the store lives as long as the browser tab, so the draft also names the request (address)
    const where = window.location.search;
    const same = draft && draft.key === key && draft.where === where;
    const differs = same && (draft.option !== option || draft.text !== text);
    // Drawing the card fires the callback again as the first restored value lands, and the
    // server's empty box can arrive after it: for a moment after a restore, the draft is written
    // again unless the user has typed since.
    const settling = window.daRestoredAt && now - window.daRestoredAt < 1500
        && !(window.daLastInput >= window.daRestoredAt);
    if (same && (drawn || (settling && differs))) {
        if (drawn) { window.daRestoredAt = now; }
        return [draft.option, draft.text, nothing];
    }
    return [nothing, nothing, {key: key, where: where, option: option, text: text}];
}
""".replace("CARD_ID", QUESTION_MODAL_ID).replace("KEY_ID", QUESTION_KEY_ID)

PICK_BODY = f"""
function(option, key) {{
    const waiting = String(key || '').startsWith('{APPROACH_PREFIX}') && !option;
    return [waiting, waiting ? '{PICK_HINT}' : ''];
}}
"""


def handle_popup(next_clicks, back_clicks, option, text, state, refresh, settings, key=""):
    """Next, Finish or Back was pressed. Returns (refresh counter, message under the chat, the
    popup's own error line). `key` names the question the screen drew (G13 Q1)."""
    trigger = ctx.triggered_id
    if trigger not in (QUESTION_NEXT_ID, QUESTION_BACK_ID) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return perform_popup(settings, trigger, option, text, state, refresh, key)


def perform_popup(settings, trigger, option, text, state, refresh, key=""):
    state = state or {}
    if not owner_or_refuse(settings, state.get("request_id"), "perform_popup"):  # G29 R-5
        raise PreventUpdate
    return locked_call(
        state.get("request_id"),
        lambda: _perform_popup(settings, trigger, option, text, state, refresh, key),
        lambda message: (no_update, message, ""),
    )


def _perform_popup(settings, trigger, option, text, state, refresh, key=""):
    request_id, revision = state.get("request_id"), state.get("revision")
    try:
        if (key or "").startswith(APPROACH_PREFIX):  # G17 A1: a design choice, saved as a draft
            if trigger == QUESTION_BACK_ID:
                approach_flow.card_back(settings, request_id, revision)
            else:
                approach_flow.card_next(
                    settings, request_id, key, option or "", text or "", revision
                )
            return (refresh or 0) + 1, "", ""
        if (key or "").startswith(REVISION_PREFIX):  # G24 V6: a conflict or gap of a revision
            if trigger == QUESTION_NEXT_ID:  # Back is off: the card always shows the first one
                rev, chosen, typed = state.get("refine_revision", 0), option or "", text or ""
                try:
                    answer_revision_question(settings, request_id, rev, key, chosen, typed)
                except StaleRevisionError:  # G24 V4: redraw with the one chat line, no red text
                    lanes.say_out_of_date(settings, request_id)
            return (refresh or 0) + 1, "", ""
        session = get_session(settings.db_path, request_id) if request_id else None
        if session is not None and session.package_issues:
            # G13 K3: on the build screen the page revision is the build's, not the conversation's
            revision = session.revision
        if trigger == QUESTION_BACK_ID:
            popup_back(settings, request_id, revision)
        else:
            popup_next(settings, request_id, option or "", text or "", revision, key=key or "")
    except SHOWN_ERRORS as error:
        return no_update, "", str(error)  # the sentence shows inside the popup, nothing redraws
    return (refresh or 0) + 1, "", ""


def box_for_option(settings, state, option, key=""):
    """The text box under the options: its label and whether it shows (an own answer or a
    reason needs it)."""
    request_id = (state or {}).get("request_id")
    if (key or "").startswith(APPROACH_PREFIX):  # G17 A1: the questions come from Approach
        questions = approach_questions(approach_flow.get_card_state(settings, request_id))
        index = find_question(questions, key, 0) if questions else -1
    elif (key or "").startswith(REVISION_PREFIX):  # G24 V6
        questions = revision_questions(lanes.get_refine_state(settings, request_id))
        index = find_question(questions, key, 0) if questions else -1
    else:
        session = get_session(settings.db_path, request_id)
        questions = popup_questions(session) if session is not None else []
        index = find_question(questions, key or "", session.popup_index) if questions else -1
    if index < 0:
        raise PreventUpdate
    question = questions[index]
    chosen = next((o for o in question.options if o.label == option), None)
    label, show = box_for(chosen)
    return label, {} if show else {"display": "none"}


def register_da_question_popup_callbacks(app, get_settings) -> None:
    app.callback(
        Output(REFRESH_ID, "data", allow_duplicate=True),
        Output(MESSAGE_ID, "children", allow_duplicate=True),
        Output(QUESTION_ERROR_ID, "children"),
        Input(QUESTION_NEXT_ID, "n_clicks"),
        Input(QUESTION_BACK_ID, "n_clicks"),
        State(QUESTION_OPTIONS_ID, "value"),
        State(QUESTION_TEXT_ID, "value"),
        State(STATE_ID, "data"),
        State(REFRESH_ID, "data"),
        State(QUESTION_KEY_ID, "data"),
        running=[
            (Output(BUSY_ID, "style"), {"display": "block"}, {"display": "none"}),
            (Output(QUESTION_NEXT_ID, "loading"), True, False),
        ],
        prevent_initial_call=True,
    )(lambda n, b, o, t, s, r, k: handle_popup(n, b, o, t, s, r, get_settings(), k))

    app.callback(
        Output(QUESTION_TEXT_ID, "label"),
        Output(QUESTION_TEXT_ID, "style"),
        Input(QUESTION_OPTIONS_ID, "value"),
        State(STATE_ID, "data"),
        State(QUESTION_KEY_ID, "data"),
    )(lambda option, state, key: box_for_option(get_settings(), state, option, key))

    # G17 A3: a design choice has no preselected answer, so Next waits for a pick
    app.clientside_callback(
        PICK_BODY,
        Output(QUESTION_NEXT_ID, "disabled"),
        Output(QUESTION_HINT_ID, "children"),
        Input(QUESTION_OPTIONS_ID, "value"),
        Input(QUESTION_KEY_ID, "data"),
    )

    app.clientside_callback(
        DRAFT_BODY,
        Output(QUESTION_OPTIONS_ID, "value"),
        Output(QUESTION_TEXT_ID, "value"),
        Output(QUESTION_DRAFT_ID, "data"),
        Input(QUESTION_OPTIONS_ID, "value"),
        Input(QUESTION_TEXT_ID, "value"),
        Input(QUESTION_KEY_ID, "data"),
        State(QUESTION_DRAFT_ID, "data"),
    )

    # C3: Answer later and Reopen only flip two styles in the browser. Nothing is saved, so the
    # request revision stays right for the next Next or Back.
    app.clientside_callback(
        clientside_function("later, reopen", FLIP_BODY),
        Output(QUESTION_MODAL_ID, "style", allow_duplicate=True),
        Output(COMPOSER_SLOT_ID, "style", allow_duplicate=True),
        Input(QUESTION_LATER_ID, "n_clicks"),
        Input(QUESTION_REOPEN_ID, "n_clicks"),
        prevent_initial_call=True,
    )
