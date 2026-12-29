"""What is on the Developer Assistant screen: the Home page and the request workspace.

Presentation only (rule R12). Every function here turns data that the 2A engine already
prepared into components; nothing here decides a status, a question or a check. Think of it as
the display file (DDS) of a 5250 program: it says where each field goes, not what it means.
"""

import dash_mantine_components as dmc
from dash import dcc, html
from dash_iconify import DashIconify

from agents.da_check_words import CHECK_KIND, CHECK_PILL
from agents.da_disabled_reasons import CHOOSE_FIRST, QUESTIONS_OPEN, off_line
from agents.da_discover_flow import (
    CONFIRM_OPTION,
    ESCALATE_OPTION,
    FAKE_INDEX_NOTICE,
    HINT_OPTION,
    HINT_QUESTION,
    INDEX_NOW_AVAILABLE_LINE,
    outcome_status,
)
from agents.da_handoff_screen import (
    FOLLOW_UP_KEY,
    READY_KEY,
    HandoffBox,
)
from agents.da_refine_describe import DESCRIBE_KEY, DESCRIBE_LABEL
from agents.da_refine_flow import RESCAN_KEY
from agents.da_refine_hooks import STEP_REQ_APPROACH, STEP_REQ_FINDINGS
from agents.da_refine_lanes import (
    STEP_APPROACH,
    STEP_BUG,
    STEP_REQ_CHECKPOINT,
    STEP_REQ_REVISE,
)
from agents.da_refine_screen import RESCAN_HINT, RefineBox, RefineBuildPanel, VersionHistory
from agents.da_understand_assume import ASSUME_BASIS
from agents.da_understand_checks import MAX_MESSAGE_LENGTH
from agents.da_understand_flow import (
    ALWAYS_VISIBLE,
    FORM_BOXES,
    FORM_OPTIONAL_BOX,
    HELP_OPTION,
    OPTIONAL_QUESTION,
    PROCEED_OPTION,
)
from agents.da_workspace_flow import CHANGE_FOLDER_KEY
from layouts.da_approach_panel import approach_panel
from layouts.da_build_panel import build_tab, poll_interval, tests_tab
from layouts.da_capability_map_view import map_link
from layouts.da_lock_buttons import explain_disabled, off_hint
from layouts.da_question_popup_layout import (
    CARD_HIDDEN,
    COMPOSER_SLOT_ID,
    HIDDEN,
    QUESTION_DRAFT_ID,
    QUESTION_REOPEN_ID,
    reopen_button,
    send_hint,
)
from layouts.da_refine_panels import (
    approach_version_blocks,
    refine_build_blocks,
    version_history_blocks,
)
from layouts.da_workspace_panel import (
    ALLOW_LABEL,
    FOLDER_LIGHT_CLASS,
    FOLDER_NEEDS_CLASS,
    FOLDER_OK_CLASS,
    RECONNECT_KEY,
    USE_KEY,
    USE_LABEL,
    WS_BUSY_TEXT,
    build_panel,
    workspace_chip,
    workspace_hop_stores,
    workspace_stores,
    ws_button_id,
)
from pydantic_classes.da_approach_models import ApproachView
from pydantic_classes.da_build_models import BuildView
from pydantic_classes.da_discovery_models import DiscoveryView
from pydantic_classes.da_models import (
    STATUS_CONFIRMED,
    STATUS_DISCOVERY_CONFIRMED,
    STATUS_ESCALATION,
    STATUS_NO_MATCH,
    STATUS_READY_TO_BUILD,
    STATUS_SEARCHING,
    STATUS_SIMILAR_FOUND,
    Request,
    display_status,
)
from pydantic_classes.da_request_record_models import AcceptanceCriterion, UnderstandView
from pydantic_classes.da_workspace_models import WorkspaceView
from styles import da_styles
from web import da_web_components as parts

# Ids the callbacks use. Dictionary ids are CodeVision's habit for repeated components.
LOCATION_ID = "url"  # the page's dcc.Location; at work this is CodeVision's own (spec Q6)
PAGE_CONTENT_ID = "da-page-content"
REFRESH_ID = "da-refresh"
REPORT_FILE_ID = "da-report-file"  # the dcc.Download of the Tests tab's PDF button
STATE_ID = "da-workspace-state"
TEXT_ID = "da-text"
SEND_ID = "da-send"
SKIP_ID = "da-skip"
MESSAGE_ID = "da-message"
CHOICE_TYPE = "da-choice"
REFINE_TYPE = "da-refine"  # Phase 8 step 16: the Refine buttons, the id index is the action key
DESCRIBE_TYPE = "da-describe-bug"  # B2 S4: fills the text box with a draft, never sends it
REFINE_MAIN_KEYS = (
    "confirm_v2", "findings_ok", "repro_yes", "own_add", "bug_fix", "apply", "check_edits",
)
REFINE_CANCEL_KEYS = ("cancel", "restore_cancel")  # drawn as plain grey outline, apart (B2 S2)
KEYS_ID = "da-keys-ready"  # target of the Enter-to-send script; holds nothing
TABS_ID = "da-panel-tabs"  # G9 S4: the right-panel tabs
TAB_KEY_ID = "da-tab-key"  # the step + tab the server chose for this draw
TAB_MEMORY_ID = "da-tab-memory"  # the tab the user opened, with the key it was opened under
BUSY_ID = "da-busy"  # the "searching" line, shown only while a Discover action runs
# The 4-box form (Phase 6 fixes). Pattern ids, so the page can have none of them (all other
# screens) and one callback still reads all five boxes in order.
FORM_BOX_TYPE = "da-form-box"
FORM_ERROR_TYPE = "da-form-error"
FORM_SUBMIT_TYPE = "da-form-submit"
FORM_SUBMIT_LABEL = "Submit"
FORM_OPTIONAL_HINT = "This box may stay empty."
FORM_BUSY_TEXT = "⏳ Reading your answers…"
FORM_COMPOSER_TEXT = "Fill in the form above, then press Submit"

ENHANCE_CARD_ID = "da-enhance-card"
SWITCH_ID = "da-switch-enhance"  # card 1 offer: "Switch to Enhance or fix"
DECLINE_ID = "da-switch-decline"  # card 1 offer: "No, this is new"
SWITCH_LABEL = "Switch to Enhance or fix"
DECLINE_LABEL = "No, this is new"
ENHANCE_CARD_TITLE = "Change an existing program"
ENHANCE_CARD_TEXT = (
    "Name the program. I'll protect what works today and change only what you agree."
)
CODE_BANNER = "No code is written yet"
DEMO_BANNER = "Demo mode: replies are scripted"
# B1 F7: on every page of the home shell while the AI is the fake one.
DEMO_PAGE_BANNER = "Demo mode: made-up data, not CodeVision."
EMPTY_TEXT = "Waiting for your answer"
OTHER_PLACEHOLDER = "Other, type here"
CRITERIA_TITLE = "Acceptance criteria (each one gets tested)"
ADVICE_TITLE = "Design advice"
CRITERIA_EMPTY = "Each success or negative case becomes a testable criterion"
# What the developer reads for a "failure" criterion. The record keeps the kind "failure".
NEGATIVE_LABEL = "Negative scenario"
NEGATIVE_MARK = "*"
CRITERIA_LEGEND = f"{NEGATIVE_MARK} {NEGATIVE_LABEL} testing"
# Mantine cuts a badge's text with "..." when the badge is squeezed in a row. The ID must always
# show in full: no shrinking, and the label may not be clipped.
ID_BADGE_STYLE = {"flexShrink": 0, "overflow": "visible", "width": "auto"}
ID_BADGE_STYLES = {"label": {"overflow": "visible", "textOverflow": "clip"}}
UNDERSTAND_STEP = 1
DISCOVER_STEP = 2
APPROACH_STEP = 3
BUILD_STEP = 4
HANDOFF_STEP = 6  # the stepper's sixth step lights once the request is handed off
HANDOFF_TYPE = "da-handoff"  # Phase 10: the Handoff buttons, the id index is the action key
# The Discover buttons use the same pattern id as the Understand choices (the callbacks tell them
# apart by the workspace state). Their ids are plain ASCII keys, never the label: Dash cannot read
# the click count of a button whose id holds an emoji (it matches ids as escaped text).
START_KEY = "start"
CONFIRM_KEY = "confirm"
ESCALATE_KEY = "escalate"
TRY_DISCOVERY_OPTION = "Try again"  # the only start button: Discover starts by itself
SEARCH_AGAIN_OPTION = "Search again"
BUSY_TEXT = "⏳ Searching approved sources…"
APPROACH_BUSY_TEXT = "⏳ Working on it…"
# Approach buttons that are real main actions (filled). A design choice is NOT one of them.
MAIN_ACTION_KEYS = ("start", "accept", "accept_plan", "write_plan", "keep")
BUILD_LABEL = "Build"
BUILD_KEY = "build"
# What the note above the workspace buttons says at each step.
BUILD_NOTES: dict[str, str] = {
    "b_running": "The build is running on the server. You can leave this page",
    "b_round_failed": "The build is running on the server. You can leave this page",
    "b_interrupted": "The build paused. Resume it, cancel it, or get help",
    "b_unable": "I could not write tests. Resume the build, change the approach, or get help",
    "b_done": "The build is finished. Your code files are being written to your folder",
    "b_written": "The build is finished and written to your folder",
    "b_write_stopped": "The write stopped because you changed a file",
    "escalated": "This request was handed to a senior developer",
}
# Fix G50 P3 and P4: what the bar says while the browser wants to ask for the folder again.
DONE_NEEDS_NOTE = f"The build is finished. Press {ALLOW_LABEL} so I can write the files."
RUNNING_NEEDS_NOTE = "Chrome needs your permission again before the files can be written."
WORKSPACE_NOTES: dict[str, str] = {
    "start": "Choose your local CodeVision folder. Your browser asks you to allow it",
    "ws_blocked": "This folder doesn't match the plan yet. Choose another folder or get help",
    "ws_ready": "Your workspace is ready",
    "ws_fallback": "Your browser cannot reach the folder. Use the ZIP and upload instead",
}
# What the note above the Approach buttons says at each step.
APPROACH_NOTES: dict[str, str] = {
    "choices": "Choose an option to continue, or type your own answer",
    "review": "Review the Approach tab, then choose how to continue",
    "limit_reason": "Type a reason to accept this many files, or choose another option",
    "criterion_confirm": "Go back to Understand to change the criterion, or cancel",
    "tests_pending": "The Tester has not written the test plan yet",
    "tests": "Review the test plan, then choose how to continue",
    "case_check": "Keep this test case or discard it",
}

# The other tabs exist on the demo but belong to later phases: shown greyed out.
PANEL_TABS: tuple[tuple[str, str], ...] = (
    ("Summary", "tabler:clipboard-list"),
    ("Discovery", "tabler:search"),
    ("Approach", "tabler:compass"),
    ("Build", "tabler:hammer"),
    ("Tests", "tabler:test-pipe"),
    ("Audit", "tabler:receipt"),
)


NET_TAB_NAME = "Safety net"  # Phase 9: only on an Enhance request, after the six fixed tabs
NET_TAB_VALUE = "safety-net"


def layout() -> list:
    """The page itself. The content is filled in by the callbacks, from the URL."""
    return [
        dcc.Store(id=REFRESH_ID, data=0),
        dcc.Store(id=KEYS_ID),
        dcc.Store(id=QUESTION_DRAFT_ID, storage_type="memory"),  # C8: the card's unsent draft
        dcc.Store(id=TAB_MEMORY_ID),
        dcc.Download(id=REPORT_FILE_ID),
        *workspace_hop_stores(),
        dmc.Box(id=PAGE_CONTENT_ID, style=da_styles.PAGE),
    ]


# --- Home ---


def render_home(
    requests: list[Request],
    notes: dict[str, str] | None = None,
    above_list: list | None = None,
    list_title: str = "My recent requests",
    list_body=None,
) -> list:
    """`notes` (Phase 10): the words after a status pill, by request ID ("with <label>").
    Fix G29: `above_list` (search box, switch, result), `list_title` and `list_body` (the Everyone
    table) replace the plain list when given."""
    return [
        dmc.Title("Developer Assistant", order=2, c=da_styles.NAVY),
        dmc.Text("Start a new change, or get your own code reviewed.", c=da_styles.MUTED, mb="md"),
        dmc.SimpleGrid(
            [
                dcc.Link(
                    _entry_card(
                        "tabler:message-circle",
                        "Start a change request",
                        "Describe what you need in plain words. I'll clarify it step by step.",
                    ),
                    href="?new=1",
                    id="da-start-card",
                    style={"textDecoration": "none", "display": "block", "height": "100%"},
                ),
                enhance_card(),
                _entry_card(
                    "tabler:shield-check",
                    "Review my code",
                    "Coming in a later phase",
                    disabled=True,
                ),
            ],
            cols=3,
            mb="lg",
        ),
        dmc.Paper(
            [
                dmc.Text(list_title, fw=700, c=da_styles.NAVY, mb="sm"),
                *(above_list or []),
                list_body if list_body is not None else _requests_table(requests, notes or {}),
            ],
            withBorder=True,
            radius="md",
            p="md",
        ),
    ]


def enhance_card() -> html.Div:
    """Home card 2 (Phase 9). A click starts an Enhance request; the callback creates it."""
    return html.Div(
        _entry_card("tabler:file-search", ENHANCE_CARD_TITLE, ENHANCE_CARD_TEXT),
        id=ENHANCE_CARD_ID,
        n_clicks=0,
        style={"cursor": "pointer", "height": "100%"},
    )


def _entry_card(icon: str, title: str, text: str, disabled: bool = False) -> dmc.Paper:
    return dmc.Paper(
        [
            DashIconify(icon=icon, width=28, color=da_styles.MUTED if disabled else da_styles.BLUE),
            dmc.Text(title, fw=700, size="lg", c=da_styles.MUTED if disabled else da_styles.NAVY),
            dmc.Text(text, size="sm", c=da_styles.MUTED),
        ],
        withBorder=True,
        radius="md",
        p="lg",
        h="100%",
        opacity=0.6 if disabled else 1,
    )


def _requests_table(requests: list[Request], notes: dict[str, str]):
    if not requests:
        return dmc.Text("No requests yet. Start one above.", c=da_styles.MUTED, size="sm")
    header = dmc.TableThead(
        dmc.TableTr([dmc.TableTh("Request"), dmc.TableTh("Title"), dmc.TableTh("Status")])
    )
    rows = [
        dmc.TableTr(
            [
                dmc.TableTd(_row_link(request, request.request_id)),
                dmc.TableTd(_row_link(request, request.title)),
                dmc.TableTd(
                    _row_link(
                        request,
                        parts.status_pill(request.status, notes.get(request.request_id, "")),
                    )
                ),
            ]
        )
        for request in requests
    ]
    return dmc.Table([header, dmc.TableTbody(rows)], highlightOnHover=True)


def _row_link(request: Request, content) -> dcc.Link:
    # Every cell links to the same request, so a click anywhere on the row resumes it.
    return dcc.Link(
        content,
        href=f"?request={request.request_id}",
        style={"textDecoration": "none", "color": "inherit", "display": "block"},
    )


def render_message_page(text: str) -> list:
    """A plain message with a way back, for example a request that does not exist."""
    return [
        dmc.Text(text, c="red", mb="md"),
        dcc.Link("Back to Home", href="?", id="da-back-home"),
    ]


# --- Workspace ---


def _switch_offer_buttons() -> dmc.Group:
    return dmc.Group(
        [
            dmc.Button(SWITCH_LABEL, id=SWITCH_ID),
            dmc.Button(DECLINE_LABEL, id=DECLINE_ID, variant="default"),
        ],
        p="md",
    )


def render_workspace(
    view: UnderstandView,
    switch_offer: bool = False,
    enhance: dict | None = None,
    code_written: bool = False,
) -> list:
    """`switch_offer`: the Enhance switch offer waits for an answer (Phase 9, D-N).
    `enhance` (Phase 9, step 18c): `pill` (header text), `scope` (tick list under the chat)."""
    enhance = enhance or {}
    return _workspace(
        title=view.request.title,
        request_id=view.request.request_id,
        status=enhance.get("pill") or view.request.status,
        demo_mode=view.demo_mode,
        messages=[parts.chat_bubble(message) for message in view.messages]
        + ([_form()] if view.input_mode == "form" else [])
        + ([_switch_offer_buttons()] if switch_offer else [])
        + list(enhance.get("scope") or []),
        composer=_composer(
            view.input_mode,
            view.choices,
            view.can_skip,
            view.prompt,
            view.custom_choice_allowed,
            view.send_label,
            view.text_prompt,
            view.open_questions,
            # F1: at a decision the popup asks; only "I need help deciding" stays as a button
            help_only=bool(view.open_questions and view.custom_choice_allowed),
        ),
        panel=_summary_panel(view),
        state={"request_id": view.request.request_id, "revision": view.revision},
        busy_text=_understand_busy_text(view),
        code_written=code_written,
    )


def _understand_busy_text(view: UnderstandView) -> str:
    """The line shown while an action runs: reading the form, or (at the checkpoint, where
    Proceed also starts Discover) a general "working" line."""
    if view.input_mode == "form":
        return FORM_BUSY_TEXT
    return APPROACH_BUSY_TEXT if view.send_label != "Send" else ""


def render_new_workspace(demo_mode: bool) -> list:
    """The blank workspace. The first message creates the request (spec 3.2 step 1)."""
    return _workspace(
        title="New change request",
        request_id=None,
        status="DRAFT",
        demo_mode=demo_mode,
        messages=[
            dmc.Text(
                "Describe the change you need in plain words. I'll ask a few short questions "
                "before anything is built.",
                c=da_styles.MUTED,
                size="sm",
                p="md",
            )
        ],
        composer=_composer("text", [], False, ""),
        panel=_summary_panel(None),
        state={"request_id": None, "revision": None},
    )


def _workspace(
    title,
    request_id,
    status,
    demo_mode,
    messages,
    composer,
    panel,
    state,
    step: int = UNDERSTAND_STEP,
    discovery: list | None = None,
    busy_text: str = "",
    approach: list | None = None,
    chip=None,
    build: list | None = None,
    stores: list | None = None,
    tests: list | None = None,
    poll=None,
    open_tab: str | None = None,
    code_written: bool = False,
    net: list | None = None,
    audit: list | None = None,
) -> list:
    """`net`: the Safety net tab of an Enhance request (Phase 9, step 18c). None = no such tab.
    `audit`: the Audit tab of a handed-off request (Phase 10). None = the tab stays greyed."""
    top = dmc.Group(
        [
            dmc.Group(
                [
                    dcc.Link(
                        dmc.Group([DashIconify(icon="tabler:arrow-left", width=16), "Home"], gap=4),
                        href="?",
                        id="da-home-link",
                        style={"textDecoration": "none", "color": da_styles.MUTED},
                    ),
                    dmc.Text(title, fw=700, size="xl", c=da_styles.NAVY),
                    dmc.Code(request_id) if request_id else None,
                ]
            ),
            dmc.Group([chip, parts.status_pill(status)], gap="sm")
            if chip
            else parts.status_pill(status),
        ],
        justify="space-between",
        mb=4,
    )
    chat_head = dmc.Group(
        [
            dmc.Text("Developer Assistant chat", fw=600, c=da_styles.NAVY),
            # G23 S1: shown only until the first build writes files; hidden for good after that.
            None
            if code_written
            else dmc.Badge(
                CODE_BANNER,
                color="orange",
                variant="light",
                leftSection=_lock(),
                id="da-code-badge",
            ),
        ],
        justify="space-between",
        p="sm",
        style={"borderBottom": f"1px solid {da_styles.LINE}"},
    )
    chat = dmc.Paper(
        [
            chat_head,
            dmc.Alert(DEMO_BANNER, color="violet", variant="light", m="sm", p="xs")
            if demo_mode
            else None,
            dmc.Box(
                dmc.Box(messages, style=da_styles.CHAT_MESSAGES),
                id="da-chat-scroll",
                style=da_styles.CHAT_SCROLL,
            ),
            dmc.Text("", id=MESSAGE_ID, c="red", size="sm", px="md", **{"aria-live": "assertive"}),
            dmc.Text(busy_text, id=BUSY_ID, size="sm", px="md", style={"display": "none"}),
            composer,
        ],
        withBorder=True,
        radius="md",
        style=da_styles.COLUMN,
    )
    tab_list = dmc.TabsList(
        [
            dmc.TabsTab(
                name,
                value=name.lower(),
                leftSection=DashIconify(icon=icon, width=16),
                disabled=not (
                    name == "Summary"
                    or (name == "Discovery" and discovery)
                    or (name == "Approach" and approach)
                    or (name == "Build" and build)
                    or (name == "Tests" and tests)
                    or (name == "Audit" and audit)
                ),
                px="xs",
            )
            for name, icon in PANEL_TABS
        ]
        + (
            [
                dmc.TabsTab(
                    NET_TAB_NAME,
                    value=NET_TAB_VALUE,
                    leftSection=DashIconify(icon="tabler:shield-check", width=16),
                    px="xs",
                )
            ]
            if net and discovery
            else []
        ),
        # All six tabs stay on one line; a narrow window scrolls them sideways.
        style={"flexWrap": "nowrap", "overflowX": "auto", "flexShrink": 0},
    )
    if discovery:
        # Discover or Approach is under way: those tabs can be used. The newest one opens first.
        panels = [_tab_panel(panel, "summary"), _tab_panel(discovery, "discovery")]
        if approach:
            panels.append(_tab_panel(approach, "approach"))
        if build:
            panels.append(_tab_panel(build, "build"))
        if tests:
            panels.append(_tab_panel(tests, "tests"))
        if net:
            panels.append(_tab_panel(net, NET_TAB_VALUE))
        if audit:
            panels.append(_tab_panel(audit, "audit"))
        chosen = open_tab or ("approach" if approach else "discovery")
        tabs = dmc.Tabs(
            [tab_list, *panels],
            value=chosen,
            id=TABS_ID,
            style={**da_styles.COLUMN, "flex": 1},
        )
        side_children = [tabs]
    else:
        chosen = "summary"
        side_children = [
            dmc.Tabs(tab_list, value="summary", id=TABS_ID),
            dmc.Box(panel, style=da_styles.PANEL_BODY),
        ]
    side = dmc.Paper(side_children, withBorder=True, radius="md", style=da_styles.COLUMN)
    return [
        dcc.Store(id=STATE_ID, data=state),
        # G9 S4: step + tab the server chose; the same key on a redraw keeps the user's tab.
        dcc.Store(id=TAB_KEY_ID, data=f"{request_id}|{step}|{chosen}"),
        *(stores or []),
        *([poll] if poll is not None else []),
        parts.stepper(step),
        dmc.Box(top, mt=4),
        dmc.Box([chat, side], style=da_styles.WORKSPACE_GRID),
    ]


def add_pill_note(page, note: str):
    """Add ", with <label>" to the ESCALATION REQUIRED pill (spec section 14). The pill is found
    by its words, so a page without one is returned unchanged."""
    if isinstance(page, list | tuple):
        for item in page:
            add_pill_note(item, note)
    elif isinstance(getattr(page, "children", None), str):
        if page.children == display_status(STATUS_ESCALATION) and type(page).__name__ == "Badge":
            page.children = f"{page.children}, {note}"
    elif hasattr(page, "children"):
        add_pill_note(page.children, note)
    return page


def add_rules_line(page, line: str):
    """Upgrade H D7: one muted line between the title row and the chat. A page that is not a
    workspace (a message page) is returned unchanged."""
    if line and isinstance(page, list) and len(page) >= 2:
        page.insert(-1, dmc.Text(line, size="sm", c=da_styles.MUTED, id="da-rules-updated"))
    return page


def replace_composer(page: list, line: str, note: str = "") -> list:
    """Swap the composer (the last part of the chat box) for one read-only line with a lock.
    `note` (the open item) is shown small under the line.

    Used for the chat lock of an open escalation (spec section 11) and for the senior's read-only
    view. `page` is what `_workspace` returned; a page of another shape is returned unchanged."""
    chat = chat_box_of(page)
    if chat is None:
        return page
    slot = _card_slot(chat.children[-1])
    if slot is not None:  # G16: an open question card stays; only the composer under it is swapped
        slot.children = _waiting_box(line, note)
        slot.style = {}  # the waiting line shows next to the card
        return page
    chat.children[-1] = _waiting_box(line, note)
    return page


def chat_box_of(page):
    """The chat box (grid -> first column) of a workspace page, or None for another shape."""
    grid = page[-1] if page else None
    boxes = getattr(grid, "children", None)
    chat = boxes[0] if isinstance(boxes, list) and boxes else None
    return chat if isinstance(getattr(chat, "children", None), list) and chat.children else None


def _card_slot(last):
    """The composer slot of a chat box that carries a question card, else None."""
    parts = getattr(last, "children", None)
    slot = parts[-1] if isinstance(parts, list) and len(parts) == 2 else None
    return slot if getattr(slot, "id", None) == COMPOSER_SLOT_ID else None


def _find_id(component, wanted: str):
    if component is None or isinstance(component, (str, int, float)):
        return None
    if isinstance(component, (list, tuple)):
        return next((f for f in (_find_id(c, wanted) for c in component) if f is not None), None)
    if getattr(component, "id", None) == wanted:
        return component
    return _find_id(getattr(component, "children", None), wanted)


def place_question_card(page, card, open_questions: int = 0):
    """G16 C1: the question card goes in the chat slot, over the composer. Both stay in the tree
    (the callbacks name the composer's ids); the card's own `style` and the slot's `style` are the
    two that flip. The Approach composer has no reopen button or Send hint yet, so they are added
    here. A page of another shape is returned unchanged."""
    chat = chat_box_of(page)
    if chat is None:
        return page
    composer = chat.children[-1]
    if open_questions and _find_id(composer, QUESTION_REOPEN_ID) is None:
        send, text = _find_id(composer, SEND_ID), _find_id(composer, TEXT_ID)
        if send is not None and text is not None:
            send.disabled = True
            text.placeholder = send_hint(open_questions)
            why = off_line("Send", QUESTIONS_OPEN)
            explain_disabled(composer, lambda b: why if b is send else "")
        composer = dmc.Box([reopen_button(open_questions), composer])
    shown = getattr(card, "style", None) != CARD_HIDDEN
    chat.children[-1] = dmc.Box(
        [card, dmc.Box(composer, id=COMPOSER_SLOT_ID, style=HIDDEN if shown else {})],
        style=da_styles.QUESTION_WRAP,  # the card's 50% is then 50% of the chat box
    )
    return page


def _waiting_box(line: str, note: str):
    return dmc.Box(
        [
            dmc.Group([_lock(), dmc.Text(line, size="sm", fw=600)], id="da-waiting-line"),
            dmc.Text(note, size="xs", c=da_styles.MUTED) if note else None,
        ],
        style=da_styles.COMPOSER,
    )


def _tab_panel(content: list, value: str) -> dmc.TabsPanel:
    """One right-panel tab: the same scrolling body as the plain Summary, inside a tab panel that
    is limited to the height left in the column (see da_styles.TAB_PANEL)."""
    return dmc.TabsPanel(
        dmc.Box(content, style=da_styles.PANEL_BODY), value=value, style=da_styles.TAB_PANEL
    )


def _lock():
    return DashIconify(icon="tabler:lock", width=12)


# --- Discover (Phase 3) ---


def render_discover_workspace(
    understand: UnderstandView,
    view: DiscoveryView,
    approach: ApproachView | None = None,
    refine: RefineBox | None = None,
    enhance: dict | None = None,
    code_written: bool = False,
) -> list:
    """The workspace once the request is confirmed: Discover is step 2, the chat carries on, and
    the Discovery tab opens as soon as there is a round to show. Once Discover is confirmed, the
    approach view brings the active Proceed to Approach button (Phase 4).

    `enhance` (Phase 9, step 18c, Enhance requests only): `pill`, `impact` (blocks under the
    findings), `net` (the Safety net tab), `composer` and `state` (the safety-net steps s_* have
    their own buttons and revision, so they replace the Approach ones)."""
    enhance = enhance or {}
    # SEARCHING with no saved round also opens the tab, to say the round did not finish.
    show_tab = view.result is not None or view.request.status == STATUS_SEARCHING
    confirmed = view.request.status == STATUS_DISCOVERY_CONFIRMED and approach is not None
    request_id = view.request.request_id
    state = {"request_id": request_id, "revision": view.revision, "discover": True}
    if confirmed:
        # Once Discover is confirmed the buttons belong to Approach, with its own revision.
        state = {"request_id": request_id, "revision": approach.revision, "approach": True}
    in_lane = refine is not None and refine.offered
    if in_lane:
        # A requirement lane runs Discover again: its buttons are Refine's (step 16).
        state["refine"], state["refine_revision"] = True, refine.refine_revision
    if in_lane:
        composer = _discover_composer(view, refine)
    else:
        composer = _approach_composer(approach) if confirmed else _discover_composer(view)
    if enhance.get("composer") is not None:
        composer, state = enhance["composer"], enhance["state"]
    discovery_blocks = _discovery_panel(view) if show_tab else None
    if discovery_blocks is not None and enhance.get("impact"):
        discovery_blocks = [*discovery_blocks, *enhance["impact"]]
    return _workspace(
        title=view.request.title,
        request_id=view.request.request_id,
        status=enhance.get("pill") or view.request.status,
        demo_mode=view.demo_mode,
        messages=[parts.chat_bubble(message) for message in view.messages],
        composer=composer,
        panel=_summary_panel(understand),
        state=state,
        code_written=code_written,
        step=DISCOVER_STEP,
        discovery=discovery_blocks,
        net=enhance.get("net"),
        poll=enhance.get("poll"),
        open_tab=NET_TAB_VALUE if enhance.get("net") and discovery_blocks else None,
        # After a round, "Findings look right" also starts Approach, so the line is a general one.
        busy_text=BUSY_TEXT if view.request.status == STATUS_CONFIRMED else APPROACH_BUSY_TEXT,
    )


# F3: the right-panel tab a Refine step is about. A running build or check run keeps the Build tab.
REFINE_STEP_TABS = {
    STEP_REQ_CHECKPOINT: "summary",
    STEP_REQ_FINDINGS: "discovery",
    STEP_REQ_APPROACH: "approach",
    STEP_APPROACH: "approach",
}


def refine_step_tab(refine: RefineBox | None) -> str | None:
    """The tab to open for the Refine step on screen, or None (then the Build tab as before)."""
    return REFINE_STEP_TABS.get(refine.step) if refine is not None else None


def render_approach_workspace(
    understand: UnderstandView,
    discovery: DiscoveryView,
    view: ApproachView,
    workspace: WorkspaceView | None = None,
    build: BuildView | None = None,
    refine: RefineBox | None = None,
    history: VersionHistory | None = None,
    refine_panel: RefineBuildPanel | None = None,
    enhance: dict | None = None,
    handoff: HandoffBox | None = None,
    code_written: bool = False,
) -> list:
    """The workspace from APPROACH_PROPOSED on: Approach is step 3 and its tab opens first.

    `handoff` (Phase 10): the Handoff buttons and notes; once handed off the Audit tab holds the
    PR summary and the composer is a read-only line.

    `enhance` (Phase 9, step 18c): `net` (the Safety net tab) and `plan` (the read-only net section
    of the test plan, added under the Approach tab).

    From READY_TO_BUILD on, `workspace` (Phase 5) adds the header chip, the folder buttons, and
    the Build tab once the check has passed. The page state then carries the WORKSPACE revision,
    because every button on this screen belongs to the workspace."""
    enhance = enhance or {}
    net_blocks = enhance.get("net")
    plan_extra = list(enhance.get("plan") or [])
    if workspace is not None:
        # Once a build has started, every button on this screen belongs to the BUILD (its own
        # revision); before that, to the workspace.
        building = build is not None and build.state.step != "start"
        state = {
            "request_id": view.request.request_id,
            "revision": build.revision if building else workspace.revision,
            "approach": True,
            "workspace": True,
        }
        if building:
            state["build"] = True
            # The step drawn on screen: poll_build redraws only when the server step differs.
            state["build_step"] = build.state.step
        if refine is not None and refine.offered:
            # Send and the Refine buttons are Refine's now; they carry the Refine revision.
            state["refine"], state["refine_revision"] = True, refine.refine_revision
        offered = handoff is not None and handoff.offered
        locked = offered and handoff.locked
        if offered:
            state["handoff"], state["handoff_revision"] = True, handoff.revision
        if building:
            build_content = build_tab(
                build,
                refine.hint if refine and refine.offered else "",
                [*refine_build_blocks(refine_panel), *handoff_build_blocks(handoff)],
            )
        else:
            build_content = build_panel(workspace) if workspace.step == "ws_ready" else None
        return _workspace(
            title=view.request.title,
            request_id=view.request.request_id,
            status=_pill_status(view.request.status, build if building else None),
            demo_mode=view.demo_mode,
            messages=[parts.chat_bubble(message) for message in view.messages],
            composer=(
                locked_composer(handoff)
                if locked
                else _approach_composer(
                    view, workspace, build if building else None, refine, handoff
                )
            ),
            panel=[*_summary_panel(understand), *version_history_blocks(history)],
            state=state,
            step=HANDOFF_STEP if locked else (BUILD_STEP if building else APPROACH_STEP),
            discovery=_discovery_panel(discovery),
            busy_text=WS_BUSY_TEXT,
            approach=[
                *approach_panel(view, workspace.check),
                *plan_extra,
                *approach_version_blocks(history),
            ],
            net=net_blocks,
            chip=workspace_chip(workspace),
            build=build_content,
            stores=workspace_stores(
                workspace,
                build,
                refine.restore_build if refine is not None else 0,
                handoff.revision if offered else 0,
            ),
            tests=tests_tab(build) if building else None,
            poll=poll_interval(build) if building else None,
            open_tab=(handoff.open_tab if offered else None)
            or refine_step_tab(refine)
            or ("build" if building else None),
            code_written=code_written,
            audit=audit_blocks(handoff) if locked else None,
        )
    return _workspace(
        title=view.request.title,
        request_id=view.request.request_id,
        status=view.request.status,
        demo_mode=view.demo_mode,
        messages=[parts.chat_bubble(message) for message in view.messages],
        composer=_approach_composer(view),
        panel=_summary_panel(understand),
        state={"request_id": view.request.request_id, "revision": view.revision, "approach": True},
        step=APPROACH_STEP,
        discovery=_discovery_panel(discovery),
        busy_text=APPROACH_BUSY_TEXT,
        approach=[*approach_panel(view), *plan_extra],
        net=net_blocks,
        code_written=code_written,
    )


def approach_buttons(view: ApproachView) -> list[tuple[str, str]]:
    """The Approach choice buttons as (key, label) pairs, in screen order. The button id holds
    the position (P19); the callback calls this again to turn a position back into a key."""
    return view.buttons


def _approach_composer(
    view: ApproachView | None,
    workspace: WorkspaceView | None = None,
    build: BuildView | None = None,
    refine: RefineBox | None = None,
    handoff: HandoffBox | None = None,
) -> dmc.Box:
    """The bottom of the chat in Approach: the buttons of the step, and a text box that opens
    only at the steps that take typed text (rule G1). The Refine box (Phase 8) opens the text
    box at `b_written`, or closes it with the cap message."""
    buttons = view.buttons if view else []
    prompt = view.text_prompt if view else ""
    text_open = bool(prompt)
    send_label = view.send_label if view else "Send"
    if refine is not None and refine.offered:
        prompt, text_open = refine.placeholder, refine.text_open
        send_label = refine.send_label
    describe = (
        [
            parts.choice_button(
                DESCRIBE_LABEL, {"type": DESCRIBE_TYPE, "index": DESCRIBE_KEY}, parts.SECONDARY
            )
        ]
        if refine is not None and refine.offered and refine.step == STEP_BUG
        else []
    )
    controls = dmc.Box(
        [
            *describe,
            dmc.Textarea(
                id=TEXT_ID,
                # A box that is closed because a limit was reached says so (the cap message).
                placeholder=prompt
                or (view.note if view and view.note else "Text input is paused until you choose"),
                disabled=not text_open,
                autosize=True,
                minRows=2,
                maxRows=6,
                inputProps={"maxLength": MAX_MESSAGE_LENGTH},
            ),
            dmc.Group(
                [
                    dmc.Button("Skip", id=SKIP_ID, style={"display": "none"}),
                    off_hint(  # G13 U1
                        dmc.Button(
                            send_label,
                            id=SEND_ID,
                            disabled=not text_open,
                            leftSection=DashIconify(icon="tabler:send", width=16),
                        ),
                        off_line("Send", CHOOSE_FIRST),
                    ),
                ],
                justify="flex-end",
                mt="xs",
            ),
        ],
        style=da_styles.COMPOSER if text_open else {**da_styles.COMPOSER, "opacity": 0.6},
    )
    if build is not None and not (view is not None and view.step == "escalated"):
        return dmc.Box([_build_bar(build, workspace, refine, handoff), controls])
    if view is not None and view.request.status == STATUS_READY_TO_BUILD:
        done = dmc.Box(
            [
                dmc.Alert(
                    "READY TO BUILD", color="green", variant="light", mb="xs", id="da-ready-chat"
                ),
                _workspace_buttons(workspace) if workspace is not None else None,
            ],
            style=da_styles.CHOICES_BAR,
            pb="xs",
        )
        return dmc.Box([done, controls])
    if view is not None and view.step == "escalated":
        done = dmc.Box(
            [dmc.Text(view.open_item, size="sm"), _hidden_reconnect(workspace)],
            style=da_styles.CHOICES_BAR,
            pb="xs",
        )
        return dmc.Box([done, controls])
    if not buttons:
        return controls
    note = (view.note if view else "") or APPROACH_NOTES.get(view.step if view else "", "")
    problems = view.failed_problems if view else []
    hints = view.option_hints if view else {}
    return dmc.Box([_approach_bar(buttons, note, problems, hints), controls])


def _only_when_needed(component):
    """Drawn hidden; the class shows it while the browser needs your OK again (Fix G50 P1)."""
    component.className = FOLDER_NEEDS_CLASS
    component.style = {"display": "none"}
    return component


def _hidden_reconnect(workspace: WorkspaceView | None, kind: str = parts.NORMAL):
    """The button "Allow folder access" (D-E, W4)."""
    if workspace is None or workspace.step != "ws_ready" or workspace.mode != "picker":
        return None
    return _only_when_needed(
        parts.choice_button(ALLOW_LABEL, ws_button_id(RECONNECT_KEY, "bar"), kind)
    )


def _is_checking(build: BuildView | None) -> bool:
    """True while a check run is running (polling is true exactly while a run runs)."""
    running = build is not None and build.polling
    return running and build.run is not None and build.run.kind == CHECK_KIND


def _pill_status(status: str, build: BuildView | None) -> str:
    """F6: while a check run is running the pill says TESTING. Screen only: the status stays
    BUILDING inside the system."""
    return CHECK_PILL if _is_checking(build) else status


def handoff_buttons(handoff: HandoffBox) -> list:
    """The server-run Handoff buttons. The id holds the key (ASCII), like the Refine buttons."""
    return [
        parts.choice_button(
            label,
            {"type": HANDOFF_TYPE, "index": key},
            parts.PRIMARY if key in (READY_KEY, FOLLOW_UP_KEY) else parts.SECONDARY,
        )
        for key, label in handoff.buttons
    ]


def locked_composer(handoff: HandoffBox) -> dmc.Box:
    """HANDED_OFF: no text box, one read-only line, and the follow-up button."""
    return dmc.Box(
        [
            dmc.Group([_lock(), dmc.Text(handoff.note, size="sm", fw=600)], id="da-locked-line"),
            dmc.Group(handoff_buttons(handoff), mt="xs", mb="xs"),
        ],
        style=da_styles.CHOICES_BAR,
        pb="xs",
    )


def audit_blocks(handoff: HandoffBox) -> list:
    """The Audit tab of a handed-off request: the lock banner and the PR summary box."""
    return [
        dmc.Alert(
            "Handed off. This request is locked.",
            color="teal",
            variant="light",
            mb="sm",
            id="da-lock-banner",
        ),
        parts.summary_box(handoff.summary),
    ]


def handoff_build_blocks(handoff: HandoffBox | None) -> list:
    """The Build tab's pointer to the summary (one place to copy from: the Audit tab)."""
    if handoff is None or not handoff.locked:
        return []
    return [dmc.Text("The PR summary is on the Audit tab.", size="sm", id="da-open-summary")]


def _build_bar(
    build: BuildView,
    workspace: WorkspaceView | None = None,
    refine: RefineBox | None = None,
    handoff: HandoffBox | None = None,
) -> dmc.Box:
    """The buttons under the chat once a build has started (spec section 1). Browser-run ones
    (Re-scan and build again) start JavaScript; server-run ones use the normal choice path.
    At `b_written` the Refine buttons (Re-scan, Check my edits, Restore) are added."""
    offered = bool(refine and refine.offered)
    extra_browser = refine.browser_buttons if offered else []
    # While a Refine lane is open its buttons replace the Build ones (the build is finished).
    lane = offered and refine.lane
    # Fix G50 P3: the build is finished and only the folder permission can be missing.
    to_write = build.auto_write and _hidden_reconnect(workspace) is not None
    shown = [
        parts.choice_button(label, ws_button_id(key, "bar"), parts.PRIMARY)
        for key, label in [*([] if lane else build.browser_buttons), *extra_browser]
    ]
    # Position in this list is the button id (P19) for the Build buttons.
    build_buttons = [
        (
            key,
            parts.choice_button(
                label,
                {"type": CHOICE_TYPE, "index": number},
                parts.SECONDARY if key == "help" else parts.NORMAL,
            ),
        )
        for number, (key, label) in enumerate([] if lane else build.buttons)
    ]
    # F8: Get help comes last, after the Refine buttons (Check my edits, Restore or Undo).
    shown += [button for key, button in build_buttons if key != "help"]
    if handoff is not None and handoff.offered and not lane:
        # G17: Ready for handoff comes before Restore (C-S2: Ready, Restore, Get help).
        ready = [
            parts.choice_button(label, ws_button_id(key, "bar"), parts.PRIMARY)
            for key, label in handoff.browser_buttons
        ]
        if to_write:
            for button in ready:
                button.className = FOLDER_LIGHT_CLASS
        shown += ready
        shown += handoff_buttons(handoff)
    shown += refine_buttons(refine) if offered else []
    shown += [button for key, button in build_buttons if key == "help"]
    reconnect = _hidden_reconnect(workspace, parts.PRIMARY if to_write else parts.NORMAL)
    if reconnect is not None:
        shown.insert(0 if to_write else len(shown), reconnect)
    if build.auto_write and build.mode == "download":
        download = ws_button_id("build_download", "bar")
        shown.append(parts.choice_button("Download ZIP", download, parts.PRIMARY))
    status = dmc.Alert(
        display_status(_pill_status(build.request_status, build)),
        color="red" if build.request_status == "NOT_PASSING" else "blue",
        variant="light",
        mb="xs",
        id="da-build-chat-status",
    )
    note = (refine.note if offered and refine.note else "") or BUILD_NOTES.get(build.state.step, "")
    handoff_lines = []
    if handoff is not None and handoff.offered and not lane:
        note = handoff.note or note
        handoff_lines = [dmc.Text(line, size="xs", c="red") for line in handoff.blockers]
    notes, needs_line = [dmc.Text(note, size="xs", fw=600)], []
    if to_write:
        notes[0].className = FOLDER_OK_CLASS
        notes.append(_only_when_needed(dmc.Text(DONE_NEEDS_NOTE, size="xs", fw=600)))
    elif reconnect is not None and build.polling and not _is_checking(build):
        needs_line = [_only_when_needed(dmc.Text(RUNNING_NEEDS_NOTE, size="xs"))]
    return dmc.Box(
        [
            status,
            dmc.Group([_lock(), *notes]),
            *needs_line,
            *handoff_lines,
            dmc.Group(shown, mt="xs", mb="xs"),
            *button_hints(extra_browser, handoff if not lane else None),
        ],
        style=da_styles.CHOICES_BAR,
        pb="xs",
    )


def button_hints(refine_browser: list, handoff: HandoffBox | None) -> list:
    """Fix G9 S1: a dimmed hint line for Re-scan and for Ready for handoff, when shown."""
    lines = []
    if any(key == RESCAN_KEY for key, _ in refine_browser):
        lines.append(RESCAN_HINT)
    if handoff is not None and handoff.offered and handoff.hint:
        lines.append(handoff.hint)
    return [dmc.Text(line, size="xs", c=da_styles.MUTED) for line in lines]


def refine_buttons(refine: RefineBox) -> list:
    """The server-run Refine buttons. The id holds the key (ASCII, never the label), so a click
    names its own action; the engine refuses an unknown key or an old window (step 16)."""
    def draw(key: str, label: str):
        kind = (
            parts.CANCEL
            if key in REFINE_CANCEL_KEYS
            else parts.PRIMARY
            if key in REFINE_MAIN_KEYS
            else parts.SECONDARY
            if key == "help"
            else parts.NORMAL
        )
        return parts.choice_button(
            label, {"type": REFINE_TYPE, "index": key}, kind, disabled=key in refine.disabled_keys
        )

    main = [draw(key, label) for key, label in refine.buttons if key not in REFINE_CANCEL_KEYS]
    cancel = [draw(key, label) for key, label in refine.buttons if key in REFINE_CANCEL_KEYS]
    # B2 S2: Cancel sits after a divider, apart from the lane buttons.
    divider = [dmc.Divider(orientation="vertical", h=24)] if main and cancel else []
    return [*main, *divider, *cancel]


def _workspace_buttons(workspace: WorkspaceView) -> dmc.Box:
    """The folder buttons of this workspace step. Browser-run buttons start JavaScript; the
    server-run ones (Change the approach, Get help) use the normal choice-button path."""
    # G13 P7-6: Pick a different folder is a light button; the folder-picking buttons stay filled.
    shown = [
        parts.choice_button(
            label, ws_button_id(key, "bar"),
            parts.NORMAL if key == CHANGE_FOLDER_KEY else parts.PRIMARY,
        )
        for key, label in workspace.browser_buttons
    ]
    if workspace.step == "start":
        # Hidden until the browser finds a remembered folder; then it reads "Use <name>" (D-B).
        use = parts.choice_button(USE_LABEL, ws_button_id(USE_KEY, "bar"), parts.NORMAL)
        use.style = {"display": "none"}
        shown.insert(0, use)
    shown += [
        parts.choice_button(
            label,
            {"type": CHOICE_TYPE, "index": number},
            parts.SECONDARY if key == "help" else parts.NORMAL,
        )
        for number, (key, label) in enumerate(workspace.buttons)
    ]
    reconnect = _hidden_reconnect(workspace)
    if reconnect is not None:
        shown.append(reconnect)
    if workspace.step == "ws_ready":
        # Browser-run: the page re-scans your folder first (B1), then the server starts the build.
        # P7-6: Build comes first, so it is the first button read; Pick a different folder follows.
        shown.insert(
            0, parts.choice_button(BUILD_LABEL, ws_button_id(BUILD_KEY, "bar"), parts.PRIMARY)
        )
    note = workspace.note or WORKSPACE_NOTES.get(workspace.step, "")
    return dmc.Box(
        [
            dmc.Group([_lock(), dmc.Text(note, size="xs", fw=600)]),
            dmc.Group(shown, mt="xs", mb="xs"),
        ]
    )


def approach_button_kind(key: str) -> str:
    """The style of an Approach button: filled for the real main actions, outlined for help and
    for going back, light for the rest. Position does not matter, so the options of a design
    choice all look equal (Phase 6 fixes, section 4)."""
    if key in ("help", "decide_help", "change_approach"):
        return parts.SECONDARY
    if key in MAIN_ACTION_KEYS:
        return parts.PRIMARY
    return parts.NORMAL


def _with_hint(button, hint: str):
    """G7: the full option text on hover and on keyboard focus (plain text, never HTML)."""
    if not hint:
        return button
    return dmc.Tooltip(
        button, label=hint, multiline=True, w=360, withinPortal=True,
        events={"hover": True, "focus": True, "touch": True},
    )


def _approach_bar(
    buttons: list[tuple[str, str]],
    note: str,
    problems: list[str] | None = None,
    hints: dict[str, str] | None = None,
) -> dmc.Box:
    hints = hints or {}
    shown = [
        _with_hint(
            parts.choice_button(
                label, {"type": CHOICE_TYPE, "index": number}, approach_button_kind(key)
            ),
            hints.get(label, ""),
        )
        for number, (key, label) in enumerate(buttons)
    ]
    return dmc.Box(
        [
            dmc.Group([_lock(), dmc.Text(note, size="xs", fw=600)]),
            *[
                dmc.Text(problem, size="xs", c="red", className="da-failed-problem")
                for problem in problems or []
            ],
            dmc.Group(shown, mt="xs", mb="xs"),
        ],
        style=da_styles.CHOICES_BAR,
    )


def left_out_line(count: int) -> str:
    """G12 P1: the amber line when saved hits or findings could not be read."""
    if count == 1:
        return "1 saved search result could not be read and was left out"
    return f"{count} saved search results could not be read and were left out"


def _discovery_panel(view: DiscoveryView) -> list:
    result = view.result
    record = view.record
    parts_list: list = [
        dmc.Text(
            f"Input: request {view.request.request_id}, record version {record.version}",
            size="xs",
            c=da_styles.MUTED,
            id="da-discovery-input",
        ),
        parts.search_rows(),
        map_link(),  # read only map for every developer (Upgrade G, G4c)
    ]
    if result is None:
        # SEARCHING with no saved round: the app stopped mid-round (spec section 2).
        parts_list.append(
            dmc.Alert(
                "A search round did not finish. Press Search again to start it over.",
                color="orange",
                variant="light",
                id="da-outcome-banner",
            )
        )
        return parts_list
    if view.search_again_offered:  # Fix G7 D2
        parts_list.append(
            dmc.Alert(
                INDEX_NOW_AVAILABLE_LINE, color="orange", variant="light", id="da-index-now-banner"
            )
        )
    if result.search_provider == "fake":
        parts_list.append(
            dmc.Alert(FAKE_INDEX_NOTICE, color="violet", variant="light", id="da-fake-index-banner")
        )
    if result.left_out:  # G12 P1: old saved rows the reader had to skip
        parts_list.append(
            dmc.Alert(left_out_line(result.left_out), color="orange", variant="light",
                      id="da-left-out-banner")
        )
    outcome = outcome_status(result.findings)
    parts_list.append(parts.outcome_banner(outcome))
    if view.request.status == STATUS_DISCOVERY_CONFIRMED:
        parts_list.append(
            dmc.Alert("Discovery confirmed.", color="green", variant="light", id="da-state-banner")
        )
    if view.request.status == STATUS_ESCALATION:
        parts_list.append(
            dmc.Alert(view.open_item, color="red", variant="light", id="da-state-banner")
        )
    if result.summary_source == "fallback" and result.hits:
        parts_list.append(parts.fallback_banner())
    hits_by_id = {hit.hit_id: hit for hit in result.hits}
    named = next((hit.capability for hit in result.hits if hit.capability), "")
    if named:  # fix 11-1: say which capability the searches went to first
        parts_list.append(
            dmc.Text(f"Searched first in capability: {named}", size="xs", c=da_styles.MUTED)
        )
    parts_list += [parts.finding_card(finding, hits_by_id) for finding in result.findings]
    if not result.findings:
        parts_list.append(dmc.Text("No findings in this round.", style=da_styles.EMPTY_TEXT))
    if result.limitations:
        parts_list.append(parts.limitations_card(result.limitations))
    parts_list.append(parts.round_label(view.rounds_used, view.max_rounds))
    return parts_list


def discover_buttons(view: DiscoveryView) -> list[tuple[str, str]]:
    """The Discover choice buttons as (key, label) pairs, in screen order.

    The button id holds the position (P19); the callback calls this again to turn a position
    back into a key, so the screen and the callback cannot disagree.
    """
    status = view.request.status
    if status in (STATUS_CONFIRMED, STATUS_SEARCHING):
        label = TRY_DISCOVERY_OPTION if status == STATUS_CONFIRMED else SEARCH_AGAIN_OPTION
        return [(START_KEY, label)]
    if status in (STATUS_SIMILAR_FOUND, STATUS_NO_MATCH):
        keys = {CONFIRM_OPTION: CONFIRM_KEY, ESCALATE_OPTION: ESCALATE_KEY}
        found = [(keys[option], option) for option in view.choices if option in keys]
        # Fix G7 D1: the index came after this round, so a new round may find reuse.
        return [*found, (START_KEY, SEARCH_AGAIN_OPTION)] if view.search_again_offered else found
    return []


def _discover_composer(view: DiscoveryView, refine: RefineBox | None = None) -> dmc.Box:
    """The bottom of the chat in Discover. The text box, Send and Skip always exist (the
    callbacks name them). Send is the hint button while a hint can be given. In a Refine
    lane the Refine buttons replace the Discover ones; the hint box follows the Refine bar."""
    status = view.request.status
    # F4: in a lane the Refine bar says whether the hint box is open (the Phase 3 round cap).
    can_hint = view.can_hint if refine is None else refine.text_open
    # G28: the criterion editor (Refine requirement box) has its own prompt and Send word
    editing = refine is not None and refine.step in (STEP_REQ_REVISE, STEP_REQ_CHECKPOINT)
    controls = dmc.Box(
        [
            dmc.Textarea(
                id=TEXT_ID,
                label=None if editing else HINT_QUESTION if can_hint else None,
                placeholder=refine.placeholder
                if editing
                else "Type your hint..." if can_hint else "",
                value=refine.prefill if editing and refine.prefill else None,
                disabled=not can_hint,
                autosize=True,
                minRows=2,
                maxRows=4,
                inputProps={"maxLength": MAX_MESSAGE_LENGTH},
            ),
            dmc.Group(
                [
                    dmc.Button("Skip", id=SKIP_ID, style={"display": "none"}),
                    dmc.Button(
                        refine.send_label if editing else HINT_OPTION,
                        id=SEND_ID,
                        variant="light",
                        disabled=not can_hint,
                        style={} if can_hint else {"display": "none"},
                    ),
                ],
                justify="flex-end",
                mt="xs",
            ),
        ],
        style=da_styles.COMPOSER if can_hint else {"display": "none"},
    )
    buttons = discover_buttons(view)
    if refine is not None:
        shown = refine_buttons(refine)
        bar = dmc.Box(
            [
                dmc.Group([_lock(), dmc.Text(refine.note, size="xs", fw=600)]),
                dmc.Group(shown, mt="xs", mb="xs"),
            ],
            style=da_styles.CHOICES_BAR,
        )
        return dmc.Box([bar, controls])
    if status in (STATUS_CONFIRMED, STATUS_SEARCHING):
        note = (
            f"Discovery did not start. Press {buttons[0][1]} to search approved sources"
            if status == STATUS_CONFIRMED
            else f"Press {buttons[0][1]} to search approved sources"
        )
        return dmc.Box([_discover_bar(buttons, note), controls])
    if status in (STATUS_SIMILAR_FOUND, STATUS_NO_MATCH):
        note = view.cap_message or "Choose an option to continue"
        return dmc.Box([_discover_bar(buttons, note), controls])
    # Confirmed or escalated: nothing more to do in this phase.
    done = dmc.Box(
        [
            dmc.Button("Proceed to Approach", disabled=True)
            if status == STATUS_DISCOVERY_CONFIRMED
            else dmc.Text(view.open_item, size="sm"),
        ],
        style=da_styles.CHOICES_BAR,
        pb="xs",
    )
    return dmc.Box([done, controls])


def _discover_bar(buttons: list[tuple[str, str]], note: str) -> dmc.Box:
    """The choice buttons as (key, label) pairs. The first one is the main action."""
    shown = [
        parts.choice_button(
            label,
            {"type": CHOICE_TYPE, "index": number},
            parts.SECONDARY
            if key == ESCALATE_KEY
            else (parts.PRIMARY if number == 0 else parts.NORMAL),
        )
        for number, (key, label) in enumerate(buttons)
    ]
    return dmc.Box(
        [
            dmc.Group([_lock(), dmc.Text(note, size="xs", fw=600)]),
            dmc.Group(shown, mt="xs", mb="xs"),
        ],
        style=da_styles.CHOICES_BAR,
    )


# --- The composer: text, locked choices, waiting, done ---


def _composer(
    mode: str,
    choices: list[str],
    can_skip: bool,
    prompt: str,
    custom_allowed: bool = False,
    send_label: str = "Send",
    typing_prompt: str = "",
    open_questions: int = 0,
    help_only: bool = False,
) -> dmc.Box:
    """The bottom of the chat. The text box, Send and Skip always exist (the callbacks name
    them); the mode decides which ones can be used. At a decision the buttons stay and the text
    box opens too, for "Other, type here" (W3). At the checkpoint the box is open too and Send is
    "Correct something" (send_label, typing_prompt: Phase 6 fixes, section 2)."""
    text_open = mode == "text" or custom_allowed or bool(typing_prompt)
    paused = {
        "form": FORM_COMPOSER_TEXT,
        "choices": "Text input is paused until you choose",
        "waiting": prompt,
        "done": "This request is confirmed. It cannot be changed in this phase.",
        "stopped": "This request was stopped by the safety check. Only Admin can release it.",
    }.get(mode, "")
    controls = dmc.Box(
        [
            dmc.Textarea(
                id=TEXT_ID,
                placeholder=(
                    send_hint(open_questions)
                    if open_questions
                    else typing_prompt
                    if typing_prompt
                    else OTHER_PLACEHOLDER
                    if custom_allowed
                    else "Type your message..."
                    if text_open
                    else paused
                ),
                disabled=not text_open,
                autosize=True,
                minRows=2,
                maxRows=6,
                inputProps={"maxLength": MAX_MESSAGE_LENGTH},
            ),
            dmc.Group(
                [
                    dmc.Button(
                        "Skip",
                        id=SKIP_ID,
                        variant="default",
                        style={} if can_skip else {"display": "none"},
                    ),
                    off_hint(  # G13 U1: a closed Send says why
                        dmc.Button(
                            send_label,
                            id=SEND_ID,
                            disabled=not text_open or bool(open_questions),
                            leftSection=DashIconify(icon="tabler:send", width=16),
                        ),
                        off_line("Send", QUESTIONS_OPEN if open_questions else CHOOSE_FIRST),
                    ),
                ],
                justify="flex-end",
                mt="xs",
            ),
        ],
        style=da_styles.COMPOSER,
    )
    # G12 Q4: while questions are open the popup's reopen button sits above the buttons.
    reopen = [reopen_button(open_questions)] if open_questions else []
    if mode == "choices" or choices:  # the decision limit has buttons but a paused text box
        return dmc.Box([*reopen, _choices_bar(choices, help_only), controls])
    return dmc.Box([*reopen, controls]) if reopen else controls


def _form() -> dmc.Box:
    """The 4-box form: the 4 mandatory questions in their wording, then the optional area (it may
    stay empty), one Submit. A failing box shows its message on the line under it."""
    boxes = [_form_box(number, f"{number}. {title}") for number, title in FORM_BOXES]
    boxes.append(_form_box(FORM_OPTIONAL_BOX, OPTIONAL_QUESTION, FORM_OPTIONAL_HINT))
    return dmc.Paper(
        [
            *boxes,
            dmc.Group(
                dmc.Button(
                    FORM_SUBMIT_LABEL,
                    id={"type": FORM_SUBMIT_TYPE, "index": 0},
                    leftSection=DashIconify(icon="tabler:send", width=16),
                ),
                justify="flex-end",
            ),
        ],
        withBorder=True,
        radius="md",
        p="sm",
        id="da-form",
    )


def _form_box(number: int, label: str, description: str | None = None) -> dmc.Box:
    return dmc.Box(
        [
            dmc.Textarea(
                id={"type": FORM_BOX_TYPE, "index": number},
                label=label,
                description=description,
                autosize=True,
                minRows=2,
                maxRows=6,
                inputProps={"maxLength": MAX_MESSAGE_LENGTH},
            ),
            dmc.Text(
                "",
                id={"type": FORM_ERROR_TYPE, "index": number},
                c="red",
                size="xs",
                **{"aria-live": "assertive"},
            ),
        ],
        mb="sm",
    )


def _choices_bar(choices: list[str], help_only: bool = False) -> dmc.Box:
    # The id holds the position, not the text: AI-written options can hold curly quotes, long
    # dashes, accents or emoji, which are not safe inside a component id. The callback looks the
    # text up again from the saved request (P19).
    buttons = [
        parts.choice_button(
            option,
            {"type": CHOICE_TYPE, "index": index},
            parts.SECONDARY
            if option == HELP_OPTION
            else (parts.PRIMARY if option == PROCEED_OPTION else parts.NORMAL),
        )
        for index, option in enumerate(choices)  # the index stays the real position (P19)
        if not help_only or option == HELP_OPTION
    ]
    return dmc.Box(
        [
            dmc.Group([_lock(), dmc.Text("Choose an option to continue", size="xs", fw=600)]),
            dmc.Group(buttons, mt="xs", mb="xs"),
        ],
        style=da_styles.CHOICES_BAR,
    )


# --- The Summary tab ---


def _assumption_lines(record) -> list[str]:
    """Proceed assumptions carry the number of their "Edit assumption N" button (P34)."""
    lines, number = [], 0
    for a in record.assumptions:
        if a.basis == ASSUME_BASIS:
            number += 1
            lines.append(f"Assumption {number}: {a.text} (basis: {a.basis})")
        else:
            lines.append(f"{a.text} (basis: {a.basis})")
    return lines


def _summary_panel(view: UnderstandView | None) -> list:
    """The live summary. Fields changed by the last answer are highlighted. A field the screen
    does not show yet says "Waiting for your answer" (W5); the record already holds its value."""
    record = view.record if view else None
    shown = set(view.visible_fields) if view else set(ALWAYS_VISIBLE)
    changed = set(view.changed_fields) & shown if view else set()
    text = view.progress_text if view else "0 of 4 mandatory questions answered"
    answered = view.answered_count if view else 0
    warn = text.startswith("Clarification required")

    def value(name: str) -> str:
        return getattr(record, name) if record and name in shown else ""

    def items(name: str) -> list:
        return list(getattr(record, name)) if record and name in shown else []

    def empty(name: str, text: str) -> str:
        return text if name in shown else EMPTY_TEXT

    assumptions = _assumption_lines(record) if record and "assumptions" in shown else []
    criteria = list(record.acceptance_criteria) if record and "acceptance_criteria" in shown else []
    follows = view.request.follows_request_id if view else None
    return [
        *([dmc.Text(f"Follows {follows}", size="sm", fw=600, id="da-follows")] if follows else []),
        parts.progress_segments(answered, text, warn),
        parts.panel_section(
            "Requirement summary",
            [
                _text_field("Objective", value("objective"), "objective" in changed),
                _text_field("Reason", value("reason"), "reason" in changed),
                _text_field(
                    "Current behaviour", value("current_behaviour"), "current_behaviour" in changed
                ),
                _text_field(
                    "Expected behaviour",
                    value("expected_behaviour"),
                    "expected_behaviour" in changed,
                ),
            ],
        ),
        parts.panel_section(
            CRITERIA_TITLE,
            [
                _criteria_field(
                    criteria,
                    "acceptance_criteria" in changed,
                    empty("acceptance_criteria", CRITERIA_EMPTY),
                )
            ],
        ),
        parts.panel_section(
            "Scope",
            [
                _list_field("In scope", items("in_scope"), "in_scope" in changed, "tabler:check"),
                _list_field(
                    "Out of scope", items("out_of_scope"), "out_of_scope" in changed, "tabler:ban"
                ),
            ],
        ),
        parts.panel_section(
            "Inputs and outputs",
            [
                _text_field("Input", value("inputs"), "inputs" in changed),
                _text_field("Output", value("outputs"), "outputs" in changed),
            ],
        ),
        parts.panel_section(
            "Functional flow",
            [
                _list_field(
                    None,
                    items("functional_flow"),
                    "functional_flow" in changed,
                    numbered=True,
                    empty=empty("functional_flow", "Appears once the expected behaviour is clear"),
                )
            ],
        ),
        parts.panel_section(
            "Assumptions",
            [
                _list_field(
                    None,
                    assumptions,
                    "assumptions" in changed,
                    "tabler:bookmark",
                    empty="None. Assumptions are always labelled here.",
                )
            ],
        ),
        parts.panel_section(
            "Open items",
            [
                _list_field(
                    None,
                    items("open_items"),
                    "open_items" in changed,
                    "tabler:alert-triangle",
                    empty="No open items",
                )
            ],
        ),
        *(  # G13 L5: advice that never blocks Confirm
            [
                parts.panel_section(
                    "Rule notes",
                    [_list_field(None, list(record.rule_notes), False, "tabler:info-circle")],
                )
            ]
            if record and record.rule_notes
            else []
        ),
        parts.panel_section(
            "References",
            [
                _list_field(
                    None,
                    items("references"),
                    "references" in changed,
                    "tabler:paperclip",
                    empty=empty("references", "None provided (optional)"),
                )
            ],
        ),
        *(  # G10 A6: only when advice was switched or kept
            [parts.panel_section(ADVICE_TITLE, [_list_field(None, list(record.advice_notes),
                                 False, "tabler:bulb")])]  # fmt: skip
            if record and record.advice_notes
            else []
        ),
        *(
            [dmc.Text(view.rule_check_note, size="xs", c=da_styles.MUTED, id="da-rule-check-note",
                      style={"whiteSpace": "pre-line"})]  # the note holds line breaks
            if view and view.rule_check_note
            else []
        ),
    ]


def _criteria_field(
    criteria: list[AcceptanceCriterion], changed: bool, empty: str
) -> dmc.Box:
    """One line each: the ID as a small badge, an asterisk after it on negative (failure)
    criteria, then Given / when / then in words. A muted legend explains the asterisk."""
    if not criteria:
        return _field_box([_empty(empty)], changed)
    lines = [dmc.Text(CRITERIA_LEGEND, size="xs", c=da_styles.MUTED, id="da-criteria-legend")]
    for criterion in criteria:
        sentence = f"Given {criterion.given}, when {criterion.when}, then {criterion.then}."
        lines.append(
            dmc.Group(
                [
                    dmc.Badge(
                        criterion.id,
                        size="sm",
                        variant="light",
                        color="blue",
                        style=ID_BADGE_STYLE,
                        styles=ID_BADGE_STYLES,
                    ),
                    _negative_mark() if criterion.kind == "failure" else None,
                    dmc.Text(sentence, size="sm"),
                ],
                gap=6,
                wrap="nowrap",
                align="flex-start",
            )
        )
    return _field_box(lines, changed)


def _negative_mark() -> dmc.Tooltip:
    """The asterisk after the ID of a negative scenario: hover text and aria-label."""
    mark = dmc.Text(
        NEGATIVE_MARK, size="sm", fw=700, **{"aria-label": NEGATIVE_LABEL}
    )
    return dmc.Tooltip(mark, label=NEGATIVE_LABEL)


def _field_box(children: list, changed: bool) -> dmc.Box:
    return dmc.Box(children, style=da_styles.FIELD_CHANGED if changed else da_styles.FIELD)


def _label(label: str | None):
    return dmc.Text(label, size="xs", fw=600, c=da_styles.MUTED) if label else None


def _empty(text: str) -> dmc.Text:
    return dmc.Text(text, style=da_styles.EMPTY_TEXT)


def _text_field(label: str, value: str, changed: bool) -> dmc.Box:
    body = dmc.Text(value, size="sm") if value else _empty(EMPTY_TEXT)
    return _field_box([_label(label), body], changed)


def _list_field(
    label: str | None,
    items: list[str],
    changed: bool,
    icon: str = "",
    numbered: bool = False,
    empty: str = EMPTY_TEXT,
) -> dmc.Box:
    if not items:
        return _field_box([_label(label), _empty(empty)], changed)
    lines = []
    for number, item in enumerate(items, start=1):
        marker = (
            dmc.Text(f"{number}.", size="sm", c=da_styles.MUTED)
            if numbered
            else DashIconify(icon=icon, width=16, color=da_styles.MUTED)
        )
        lines.append(dmc.Group([marker, dmc.Text(item, size="sm")], gap=6, wrap="nowrap"))
    return _field_box([_label(label), *lines], changed)
