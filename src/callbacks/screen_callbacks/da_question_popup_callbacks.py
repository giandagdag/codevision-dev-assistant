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
    MERGE_CRITERION,
    PICK_OPTIONS,
    REPLACE_CRITERION,
    REVISION_PREFIX,
    find_question,
)
from agents.da_refine_questions import answer_revision_question, revision_questions
from agents.da_request_owner import owner_or_refuse
from agents.da_understand_answers import (
    card_questions,
    merge_proposal,
    popup_back,
    popup_next,
)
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
    MERGING_TEXT,
    OLD_TEXT_LABEL,
    PICK_HINT,
    QUESTION_ASK_ID,
    QUESTION_BACK_ID,
    QUESTION_CRITERION_ID,
    QUESTION_DONE_ID,
    QUESTION_DRAFT_ID,
    QUESTION_ERROR_ID,
    QUESTION_FULL_ID,
    QUESTION_HINT_ID,
    QUESTION_KEY_ID,
    QUESTION_LATER_ID,
    QUESTION_MERGE_ID,
    QUESTION_MODAL_ID,
    QUESTION_NEXT_ID,
    QUESTION_OLD_ID,
    QUESTION_OPTIONS_ID,
    QUESTION_PICK_BOX_ID,
    QUESTION_PICK_ID,
    QUESTION_REOPEN_ID,
    QUESTION_REPLY_ID,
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
# G36 C2/C3: it also fills the criterion box. Replace takes the suggested criterion; Merge, or
# another pick while Merge is chosen, empties the box and writes a new numbered ask for the AI.
DRAFT_BODY = """
function(option, text, key, pick, criterion, draft, full) {
    const nothing = window.dash_clientside.no_update;
    if (!window.daDraftListener) {
        window.daDraftListener = true;
        // the time of the user's last keystroke or pick inside the card ("change" on blur is left
        // out: it comes with no new value)
        const mark = function () { window.daLastInput = Date.now(); };
        const inCard = t => t && t.closest && t.closest('#CARD_ID');
        document.addEventListener('input', e => { if (inCard(e.target)) { mark(); } }, true);
        // the dropdown's list is drawn outside the card and gives no "input" event
        document.addEventListener('click', function (e) {
            if (e.target.closest && e.target.closest('[role=option]')) { mark(); }
        }, true);
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' && inCard(e.target)) { mark(); }
        }, true);
    }
    const now = Date.now();
    const fired = window.dash_clientside.callback_context.triggered.map(t => t.prop_id);
    // A card being drawn fires the key input (an edit never does).
    const drawn = fired.some(id => id.startsWith('KEY_ID'));
    // the store lives as long as the browser tab, so the draft also names the request (address)
    const where = window.location.search;
    const same = draft && draft.key === key && draft.where === where;
    const card = {key: key, where: where, option: option, text: text, pick: pick || null,
                  criterion: criterion || ''};
    const differs = same && ['option', 'text', 'pick', 'criterion'].some(f => draft[f] !== card[f]);
    const ask = () => {
        window.daMergePick = null;
        return {n: now, key: key, pick: card.pick || ''};
    };
    // Drawing the card fires the callback again as the first restored value lands, and the
    // server's empty box can arrive after it: for a moment after a restore, the draft is written
    // again unless the user has typed since.
    const settling = window.daRestoredAt && now - window.daRestoredAt < 1500
        && !(window.daLastInput >= window.daRestoredAt);
    if (same && (drawn || (settling && differs))) {
        if (drawn) { window.daRestoredAt = now; }
        card.pick = draft.pick;
        // a merge whose answer never reached the old card is asked again
        const lost = drawn && draft.option === 'MERGE_OPTION' && !draft.criterion;
        return [draft.option, draft.text, draft.pick, draft.criterion, nothing,
                lost ? ask() : nothing];
    }
    if (!same) { return [nothing, nothing, nothing, nothing, card, nothing]; }
    const switched = draft.option !== card.option;
    // the AI's own pick, written by the reply callback, is not a new question to the AI
    const mine = draft.pick !== card.pick && card.pick !== window.daMergePick;
    if (draft.pick !== card.pick && !mine) { window.daMergePick = null; }
    if (switched && option === 'REPLACE_OPTION') {
        card.criterion = (full && full.suggested) || '';
        return [nothing, nothing, nothing, card.criterion, card, nothing];
    }
    if (option === 'MERGE_OPTION' && (switched || mine)) {
        card.criterion = '';
        return [nothing, nothing, nothing, '', card, ask()];
    }
    return [nothing, nothing, nothing, nothing, card, nothing];
}
""".replace("CARD_ID", QUESTION_MODAL_ID).replace("KEY_ID", QUESTION_KEY_ID).replace(
    "MERGE_OPTION", MERGE_CRITERION
).replace("REPLACE_OPTION", REPLACE_CRITERION)

# G36: on a small screen the lower parts of a full card are below its edge, or behind Back and Next.
# The wait lets the browser draw them first.
SCROLL_DOWN = f"""
    setTimeout(() => {{
        const card = document.getElementById('{QUESTION_MODAL_ID}');
        if (card) {{ card.scrollTop = card.scrollHeight; }}
    }}, 150);
"""

# Next waits for a pick on a design choice, and for the AI while a merge is asked. Merging only
# counts while Merge is the chosen answer, so another answer always turns Next on again (G36 C3d).
PICK_BODY = f"""
function(option, key, pick, ask, done, full) {{
    const waiting = String(key || '').startsWith('{APPROACH_PREFIX}') && !option;
    const merge = option === '{MERGE_CRITERION}' && ask && ask.key === key;
    const answered = merge && done && done.n === ask.n;
    const merging = Boolean(merge && !answered);
    const picking = {json.dumps(PICK_OPTIONS)}.includes(option);
    const old = pick && full && full.texts[pick];
    if (picking) {{ {SCROLL_DOWN} }}
    return [waiting || merging, waiting ? '{PICK_HINT}' : '', picking ? {{}} : {HIDE_JSON},
            old ? '{OLD_TEXT_LABEL}' + old : '',
            merging ? '{MERGING_TEXT}' : (answered ? done.message : '')];
}}
"""

# G36 C3: the AI's answer goes into the card only when it belongs to the last ask, to this question,
# and Merge is still chosen (T3b: a late answer is ignored). set_props and not Outputs, for two
# reasons: the ask comes from the callback that reads these boxes, and Dash refuses such a circle;
# and Dash holds a callback back while one of its inputs is still being worked out, so "Merging..."
# would only show when the call is over. The "done" store has no such link to the call.
REPLY_BODY = f"""
function(reply, ask, option, key, pick) {{
    if (!reply || !reply.key || !ask || reply.n !== ask.n) {{ return; }}
    window.dash_clientside.set_props('{QUESTION_DONE_ID}', {{data: reply}});
    if (reply.key !== key || option !== '{MERGE_CRITERION}') {{ return; }}
    const chosen = reply.criterion || null;
    window.daMergePick = chosen !== (pick || null) ? chosen : null;
    window.daLastInput = Date.now();  // so a card that was just drawn does not put the draft back
    window.dash_clientside.set_props('{QUESTION_PICK_ID}', {{value: chosen}});
    window.dash_clientside.set_props('{QUESTION_CRITERION_ID}', {{value: reply.text}});
}}
"""


def handle_popup(
    next_clicks, back_clicks, option, text, state, refresh, settings, key="", pick="", criterion=""
):
    """Next, Finish or Back was pressed. Returns (refresh counter, message under the chat, the
    popup's own error line). `key` names the question the screen drew (G13 Q1)."""
    trigger = ctx.triggered_id
    if trigger not in (QUESTION_NEXT_ID, QUESTION_BACK_ID) or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    return perform_popup(settings, trigger, option, text, state, refresh, key, pick, criterion)


def perform_popup(
    settings, trigger, option, text, state, refresh, key="", pick="", criterion=""
):
    """`pick` and `criterion` are the dropdown and the box of Replace and Merge (G36 C2, C3)."""
    state = state or {}
    if option in PICK_OPTIONS:  # its own box, so a suggestion is never sent as a reason
        text = criterion
    if not owner_or_refuse(settings, state.get("request_id"), "perform_popup"):  # G29 R-5
        raise PreventUpdate
    return locked_call(
        state.get("request_id"),
        lambda: _perform_popup(settings, trigger, option, text, state, refresh, key, pick),
        lambda message: (no_update, message, ""),
    )


def _perform_popup(settings, trigger, option, text, state, refresh, key="", pick=""):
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
            popup_next(
                settings, request_id, option or "", text or "", revision, key=key or "",
                pick=pick or "",
            )  # fmt: skip
    except SHOWN_ERRORS as error:
        return no_update, "", str(error)  # the sentence shows inside the popup, nothing redraws
    return (refresh or 0) + 1, "", ""


def perform_merge(settings, ask, state):
    """Fix G36 C3: Merge was picked, or another criterion while Merge is chosen. Returns the reply
    with the number and key of its ask. No request lock: it saves nothing, and the lock would
    refuse the second pick while the first call still runs."""
    request_id = (state or {}).get("request_id")
    if not (ask or {}).get("key"):  # the card was just drawn, nothing was asked
        raise PreventUpdate
    if not owner_or_refuse(settings, request_id, "perform_merge"):
        raise PreventUpdate
    try:
        found = merge_proposal(settings, request_id, ask["key"], ask["pick"])
        shown = {"criterion": found.criterion, "text": found.text, "message": found.message}
    except SHOWN_ERRORS as error:
        shown = {"criterion": ask["pick"], "text": "", "message": str(error)}
    return {"n": ask["n"], "key": ask["key"], **shown}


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
        questions = card_questions(session) if session is not None else []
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
        State(QUESTION_PICK_ID, "value"),
        State(QUESTION_CRITERION_ID, "value"),
        running=[
            (Output(BUSY_ID, "style"), {"display": "block"}, {"display": "none"}),
            (Output(QUESTION_NEXT_ID, "loading"), True, False),
        ],
        prevent_initial_call=True,
    )(lambda n, b, o, t, s, r, *more: handle_popup(n, b, o, t, s, r, get_settings(), *more))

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
        Output(QUESTION_PICK_BOX_ID, "style"),
        Output(QUESTION_OLD_ID, "children"),
        Output(QUESTION_MERGE_ID, "children"),
        Input(QUESTION_OPTIONS_ID, "value"),
        Input(QUESTION_KEY_ID, "data"),
        Input(QUESTION_PICK_ID, "value"),
        Input(QUESTION_ASK_ID, "data"),
        Input(QUESTION_DONE_ID, "data"),
        State(QUESTION_FULL_ID, "data"),
    )

    app.clientside_callback(  # the red line is the lowest part, so a refusal is always seen
        f"function(error) {{ if (error) {{ {SCROLL_DOWN} }} }}",
        Input(QUESTION_ERROR_ID, "children"),
        prevent_initial_call=True,
    )

    app.callback(
        Output(QUESTION_REPLY_ID, "data"),
        Input(QUESTION_ASK_ID, "data"),
        State(STATE_ID, "data"),
        prevent_initial_call=True,
    )(lambda ask, state: perform_merge(get_settings(), ask, state))

    app.clientside_callback(
        REPLY_BODY,
        Input(QUESTION_REPLY_ID, "data"),
        State(QUESTION_ASK_ID, "data"),
        State(QUESTION_OPTIONS_ID, "value"),
        State(QUESTION_KEY_ID, "data"),
        State(QUESTION_PICK_ID, "value"),
        prevent_initial_call=True,
    )

    app.clientside_callback(
        DRAFT_BODY,
        Output(QUESTION_OPTIONS_ID, "value"),
        Output(QUESTION_TEXT_ID, "value"),
        Output(QUESTION_PICK_ID, "value"),
        Output(QUESTION_CRITERION_ID, "value"),
        Output(QUESTION_DRAFT_ID, "data"),
        Output(QUESTION_ASK_ID, "data"),
        Input(QUESTION_OPTIONS_ID, "value"),
        Input(QUESTION_TEXT_ID, "value"),
        Input(QUESTION_KEY_ID, "data"),
        Input(QUESTION_PICK_ID, "value"),
        Input(QUESTION_CRITERION_ID, "value"),
        State(QUESTION_DRAFT_ID, "data"),
        State(QUESTION_FULL_ID, "data"),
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
