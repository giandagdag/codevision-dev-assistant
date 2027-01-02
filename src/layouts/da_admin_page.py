"""What is on the Admin console screen (Phase 11a): the 8 tabs, the read views and the edit forms.

Presentation only (rule R12), like a display file (DDS) in RPG: it says where each field goes, not
what it means. Rules about what is allowed live in the Phase 1 models and in
agents/da_admin_forms.py.

Ids the callbacks read back (all dictionaries, CodeVision's habit for repeated components):
  adm-field  one value per plain input   {"type","tab","name"}
  adm-switch one per trigger switch      {"type","tab","name"}
  adm-cell   one per table cell          {"type","tab","table","row","col"}
  adm-add / adm-remove  table buttons    {"type","tab","table","index"}
  adm-act    Edit, Save, Cancel, Reload  {"type","tab","action"}
"""

import dash_mantine_components as dmc
from dash import dcc, html
from dash_iconify import DashIconify

from agents.da_admin_forms import rule_counter_text
from agents.da_admin_modules import module_paths
from agents.da_admin_sonar import SAMPLE_BANNER, load_snapshot, sample_with_mapping, source_pill
from agents.da_admin_watch import IDLE_MS, START_STATE
from agents.da_installed_packages import installed_if_known
from agents.da_sonar_client import NOT_CONNECTED, sonar_configured
from configs.da_config import load_settings
from layouts.da_admin_arch_bar import arch_report_bar
from layouts.da_admin_build_tab import (  # noqa: F401 (callbacks and tests import these)
    NUMBER_LABELS,
    SEVERITY_HANDOFF,
    TEST_FACTS,
    TRIGGER_LABELS,
    ZONE_COLUMNS,
    _model_field,
    _number_field,
    _number_fields,
    _severity_table,
    _tests_card,
    _triggers,
    build_view,
)
from layouts.da_admin_card import TAB_PURPOSE, admin_card, card_grid, page_title
from layouts.da_admin_catalog_tab import (  # noqa: F401 (callbacks and tests import these)
    CAP_LIST_ID,
    CAP_MISSING_ID,
    CAP_SEARCH_ID,
    CATALOG_COLUMNS,
    CATALOG_HINT,
    CATALOG_TABLE,
    MODULE_COLUMNS,
    MODULE_TABLE,
    Q_APPLY,
    Q_APPLY_PATTERN,
    Q_APPROVE,
    Q_CANCEL,
    Q_CONFIRM,
    Q_HIDE_RESOLVED,
    Q_MOVE,
    Q_NEW,
    Q_REJECT,
    Q_SHOW_RESOLVED,
    QUEUE_BLOCK_ID,
    QUEUE_BUTTON_TYPE,
    QUEUE_NOTE_TYPE,
    QUEUE_PICK_TYPE,
    _pattern_dialog,
    _person,
    _queue_card,
    _resolved_table,
    _waiting_text,
    catalog_list,
    catalog_view,
    queue_block,
    queue_button_id,
)
from layouts.da_admin_coding_tab import (
    NOTES_TITLE,
    golden_cards,
    installed_card,
    library_chips,
    rule_panel_div,
)
from layouts.da_admin_common import (  # noqa: F401 (some are re-exported for the callbacks)
    ADMIN_TABS,
    CODE_COLUMNS,
    GOTO_TYPE,
    HEADER_VERSION_ID,
    MOVE_TYPE,
    READONLY,
    SEVERITY_WORDS,
    TAB_BUILD,
    TAB_CAPABILITY,
    TAB_CHARTER,
    TAB_CODING,
    TAB_HISTORY,
    TAB_OVERVIEW,
    TAB_REPO,
    TAB_SCORECARD,
    TAB_UI,
    TAB_USERS,
    TEXT_COLUMN,
    _cell_text,
    _draft,
    _plain,
    _table_row,
    _text_rows,
    act_id,
    aligned_row,
    body_id,
    full_row,
    header_version,
    list_table,
    two_columns,
    version_pill,
    word_chips,
)
from layouts.da_admin_draft import (  # noqa: F401 (callbacks and tests import these)
    ACTION_PUBLISH_NOW,
    BANNER_NEWS_ID,
    CHECK_IMPACT_LABEL,
    CLICK_OPEN_ID,
    DRAFT_MARK,
    EDIT_BAR_DRAFT_TEXT,
    FIND_PATTERN_HINT,
    IMPACT_FILE_ID,
    PUBLISH_NOW_LABEL,
)
from layouts.da_admin_history_tab import (  # noqa: F401 (callbacks import these)
    HIST_CANCEL,
    HIST_CONFIRM,
    HIST_PICK_TYPE,
    HIST_RESTORE,
    HIST_TYPE,
    HIST_UNDO,
    HIST_UNDO_OK,
    HIST_VIEW,
    SUMMARY_DOWNLOAD_TYPE,
    hist_id,
    history_view,
    pick_id,
)
from layouts.da_admin_overview_tab import (  # noqa: F401 (callbacks import these)
    HEALTH_ID,
    WINDOW_ID,
    _attention_list,
    health_numbers,
    overview_view,
)
from layouts.da_admin_repo_tab import (  # noqa: F401 (callbacks and tests import these)
    EXCLUSION_COLUMNS,
    EXCLUSION_KINDS,
    REPO_LIST_TABLES,
    REPO_PATTERN,
    REPO_SIZE,
    _connection,
    _exclusion_rows,
    _repo_list,
    repo_view,
)
from layouts.da_admin_scorecard_tab import scorecard_shell
from layouts.da_admin_ui_standards import brand_panel, convention_rows
from layouts.da_admin_users_tab import users_shell
from layouts.da_no_access import no_access_card
from pydantic_classes.da_rulebook_models import (
    PROGRAM_TYPES,
    SONAR_SEVERITY_KEYS,
    Charter,
    Policy,
    RulebookVersion,
    check_charter_size,
)
from styles import da_admin_styles as admin_styles
from styles import da_styles
from web.da_charter_map_route import map_url

ADMIN_PATH = "/admin"
ADMIN_CONTENT_ID = "da-admin-content"
ADMIN_TABS_ID = "da-admin-tabs"

EDITABLE_TABS = (TAB_CHARTER, TAB_REPO, TAB_CAPABILITY, TAB_UI, TAB_CODING, TAB_BUILD)

CHARTER_LISTS: tuple[tuple[str, str], ...] = (
    ("in_scope", "In scope"),
    ("out_of_scope", "Out of scope"),
    ("architecture_principles", "Architecture principles"),
    ("constraints", "Constraints"),
)

GLOSSARY_COLUMNS = ("term", "meaning")
ACTION_EDIT = "edit"
ACTION_SAVE = "save"
ACTION_CANCEL = "cancel"
ACTION_RELOAD = "reload"
NOTE_ID_NAME = "note"
BASE_STORE_TYPE = "adm-base"
DATA_VERSION_ID = "admin-data-version"  # Fix G5 N1: goes up when a job ends
WATCH_ID = "adm-job-watch"
# Fix G37 B2: the box in the body of a tab that is not built yet. Whatever is drawn there later
# replaces it, so the boxes still on the page are exactly the tabs that wait.
OPENING_TYPE = "adm-opening"
OPENING_TEXT = "Opening..."
# Fix G37 B8: the name of the last clicked link to a tab, so the tab is built on the right view.
GOTO_STORE_ID = "adm-goto-last"


def tab_button_id(tab: str) -> dict:
    return {"type": "adm-tab", "tab": tab}


def admin_page(
    version: RulebookVersion,
    history_rows=(),
    cited: dict[str, int] | None = None,
    queue: dict | None = None,
    overview=None,
    report=None,
    server: list[tuple[str, str]] | None = None,
    fires: dict[str, int] | None = None,
    tab: str = TAB_OVERVIEW,
    only: str | None = None,
    draft_view: dict | None = None,
) -> html.Div:
    """The console: 10 tabs, Overview first.
    `overview` and `report` (Phase 11c) fill the Overview tab; without them it says so.
    `tab` is the tab the address asked for (Fix G5 N5). With `only`, just that tab is built and the
    others say "Opening..." until their first click (Fix G37 B2); without it every tab is built.
    `draft_view` is the banner of an open rule draft for the tab `only` (Fix G52 D1)."""
    return html.Div(
        [
            dcc.Store(id=GOTO_STORE_ID),
            dcc.Store(id=DATA_VERSION_ID, data=START_STATE),
            dcc.Download(id=IMPACT_FILE_ID),
            dcc.Interval(id=WATCH_ID, interval=IDLE_MS),
            dcc.Store(id=BANNER_NEWS_ID),
            dcc.Store(id=CLICK_OPEN_ID, data=False),
            dmc.Group(
                [
                    dmc.Title("Admin console", order=3, c=da_styles.NAVY),
                    header_version(version),
                ],
                justify="space-between",
                align="center",
            ),
            dmc.Tabs(
                [
                    dmc.TabsList(
                        [
                            dmc.TabsTab(label, value=tab, id=tab_button_id(tab))
                            for tab, label, _ in ADMIN_TABS
                        ]
                    ),
                    *[
                        dmc.TabsPanel(
                            _tab_body(
                                tab,
                                version,
                                history_rows,
                                cited,
                                queue,
                                overview,
                                report,
                                server,
                                fires,
                                waiting=only not in (None, tab),
                                draft_view=draft_view,
                            ),
                            value=tab,
                            pt="md",
                        )
                        for tab, _, _ in ADMIN_TABS
                    ],
                ],
                id=ADMIN_TABS_ID,
                value=tab,
            ),
        ],
        style=da_styles.PAGE,
    )


def refusal_page(address: str = "") -> html.Div:
    """Shown to anyone who is not an Admin (11-2, G29 W-7). No rulebook data is on it."""
    return no_access_card(address)


version_line = version_pill  # the old name (AF-3) still works


def _tab_body(
    tab: str,
    version: RulebookVersion,
    rows=(),
    cited=None,
    queue=None,
    overview=None,
    report=None,
    server=None,
    fires=None,
    waiting: bool = False,
    draft_view: dict | None = None,
):
    """The page title (V1) over the tab body; the title stays outside the body div, so the
    callbacks that redraw the body never touch it. `waiting`: the tab is not built yet."""
    name = next(label for tab_id, label, _ in ADMIN_TABS if tab_id == tab)
    if waiting:
        body = html.Div(_opening_box(tab), id=body_id(tab))
    else:
        body = _tab_content_body(
            tab, version, rows, cited, queue, overview, report, server, fires,
            draft_view=draft_view,
        )  # fmt: skip
    return html.Div([page_title(name, TAB_PURPOSE[tab]), body])


def _opening_box(tab: str):
    return dmc.Text(OPENING_TEXT, id={"type": OPENING_TYPE, "tab": tab}, c=da_styles.MUTED)


def _tab_content_body(
    tab: str,
    version: RulebookVersion,
    rows=(),
    cited=None,
    queue=None,
    overview=None,
    report=None,
    server=None,
    fires=None,
    missing_backup: bool = False,
    draft_view: dict | None = None,
):
    if tab == TAB_OVERVIEW and overview is not None and report is not None:
        return html.Div(overview_view(version, overview, report), id=body_id(TAB_OVERVIEW))
    if tab in EDITABLE_TABS:
        content = tab_content(
            tab, version, cited=cited, queue=queue, server=server, fires=fires,
            missing_backup=missing_backup, **(draft_view or {}),
        )  # fmt: skip
        return html.Div(content, id=body_id(tab))
    if tab == TAB_HISTORY:
        return html.Div(history_view(rows), id=body_id(TAB_HISTORY))
    if tab == TAB_USERS:
        return html.Div(users_shell(), id=body_id(TAB_USERS))
    if tab == TAB_SCORECARD:
        return html.Div(scorecard_shell(), id=body_id(TAB_SCORECARD))
    phase = next(built for name, _, built in ADMIN_TABS if name == tab)
    return dmc.Text(f"Comes in {phase}.", c=da_styles.MUTED)


def tab_content(
    tab: str,
    version: RulebookVersion,
    editable: bool = False,
    draft: dict | None = None,
    notice: list | None = None,
    active: bool = True,
    cited: dict[str, int] | None = None,
    queue: dict | None = None,
    server: list[tuple[str, str]] | None = None,
    modules: list[str] | None = None,
    fires: dict[str, int] | None = None,
    ask_rebuild: bool = False,
    panel: dict | None = None,
    shown_draft: bool = False,
    missing_backup: bool = False,
):
    """One editable tab: notice lines, the view or the form, and the buttons that fit the mode.

    `cited` is {rule_id: count} for the Cited column of the rule tables (read only). `queue` is
    the Unassigned queue data for the Capability catalog tab (see queue_block). `server` is the
    read-only server settings list of the Repository and index tab. `missing_backup` draws the
    Capability catalog with its "Missing backup" chip on."""
    if tab == TAB_REPO:
        body = repo_view(version, server, editable, draft, active, ask_rebuild)
    elif tab in (TAB_UI, TAB_CODING):
        if modules is None and tab == TAB_CODING and editable:  # the golden module picker
            modules = module_paths(version.rulebook.policy.index_folder_scope)
        body = rules_view(
            tab, version, editable, draft, active, cited or {}, fires or {}, modules, shown_draft
        )
    elif tab == TAB_CAPABILITY:
        if modules is None:
            modules = module_paths(version.rulebook.policy.index_folder_scope)
        body = catalog_view(
            version, editable, draft, active, queue, modules, missing_backup, panel
        )
    else:
        if tab == TAB_CHARTER:
            body = charter_view(version, editable, draft, active)
        else:
            body = build_view(version, editable, draft, active, server)
    buttons = _buttons(tab, version, editable)
    if not editable:  # Edit sits top right on its own row: the card grid keeps its width (V4)
        buttons = html.Div(
            buttons,
            style={"display": "flex", "justifyContent": "flex-end", "marginBottom": "8px"},
        )
    return html.Div(
        [
            *(notice or []),
            *([] if editable else [buttons]),
            body,
            *([buttons] if editable else []),
            dcc.Store(id={"type": BASE_STORE_TYPE, "tab": tab}, data=version.version_number),
        ]
    )


def _buttons(tab: str, version: RulebookVersion, editable: bool):
    if not editable:
        # Quiet text link with a pen (Gian, 18 Nov): no filled box competing with the content.
        return dmc.Button(
            "Edit",
            id=act_id(tab, ACTION_EDIT),
            variant="subtle",
            size="compact-sm",
            leftSection=DashIconify(icon="tabler:pencil", width=14),
        )
    label = next(name for tab_id, name, _ in ADMIN_TABS if tab_id == tab)
    is_draft_tab = tab in (TAB_UI, TAB_CODING)  # Upgrade H D1: these two tabs make a draft
    bar_text = (
        EDIT_BAR_DRAFT_TEXT if is_draft_tab else "Nothing changes for developers until you save."
    )
    save_label = CHECK_IMPACT_LABEL if is_draft_tab else "Save as new version"
    # The shared edit bar (AF-3): stays at the bottom of the window while the Admin scrolls.
    return dmc.Paper(
        dmc.Stack(
            [
                dmc.Text(
                    f"Editing {label}. {bar_text}",
                    size="sm",
                    fw=600,
                ),
                dmc.TextInput(
                    label="Change note (required)",
                    id={"type": "adm-field", "tab": tab, "name": NOTE_ID_NAME},
                    value="",
                ),
                dmc.Group(
                    [
                        dmc.Button(save_label, id=act_id(tab, ACTION_SAVE)),
                        *(
                            [dmc.Button(
                                PUBLISH_NOW_LABEL, id=act_id(tab, ACTION_PUBLISH_NOW),
                                variant="light",
                            )]
                            if is_draft_tab else []
                        ),
                        dmc.Button("Cancel", id=act_id(tab, ACTION_CANCEL), variant="default"),
                    ]
                ),
            ],
            gap="xs",
        ),
        withBorder=True,
        p="sm",
        mt="md",
        style={"position": "sticky", "bottom": 0, "zIndex": 5},
    )


def problem_notice(problems: list[str]):
    return dmc.Alert(
        [dmc.Text("The rulebook was not saved. Please fix these problems:", size="sm", fw=600)]
        + [dmc.Text(f"- {line}", size="sm") for line in problems],
        color="red",
        mb="sm",
    )


def message_notice(
    message: str,
    color: str = "yellow",
    reload_tab: str | None = None,
    newest: int | None = None,
):
    parts: list = [dmc.Text(message, size="sm")]
    if reload_tab:
        label = f"Reload v{newest}" if newest else "Reload"
        parts.append(dmc.Button(label, id=act_id(reload_tab, ACTION_RELOAD), size="xs", mt="xs"))
    return dmc.Alert(parts, color=color, mb="sm")


def saved_notice(version_number: int, warnings: list[str], open_lines: list[str] | None = None):
    parts = [
        dmc.Text(
            f"Saved as v{version_number}. New requests use it from now; "
            "requests in progress keep their version.",
            size="sm",
            fw=600,
        )
    ]
    parts += [dmc.Text(line, size="sm") for line in open_lines or []]  # G5g: same note as Restore
    parts += [dmc.Text(f"Warning: {line}", size="sm") for line in warnings]
    return dmc.Alert(parts, color="green", mb="sm")



# --- Project charter ---


def charter_view(
    version: RulebookVersion,
    editable: bool = False,
    draft: dict | None = None,
    active: bool = True,
):
    charter = version.rulebook.charter
    purpose = _draft(draft, "purpose", charter.purpose)
    purpose_card = admin_card(
        "Purpose",
        html.Div([_charter_size(charter), _purpose(purpose, editable)]),
        "📜",
        actions=version_line(version, active),
    )
    glossary_card = admin_card(
        "Glossary",
        list_table(
            TAB_CHARTER,
            "glossary",
            GLOSSARY_COLUMNS,
            _draft(draft, "glossary", [entry.model_dump() for entry in charter.glossary]),
            editable,
        ),
        "📖",
    )
    boxes = [_charter_box(charter, draft, editable, *entry) for entry in CHARTER_LISTS]
    # Fix G4 L5: Purpose, two pairs side by side (equal height), Glossary; they stack when narrow.
    return html.Div(
        [
            purpose_card,
            _map_card(version, editable),
            _rules_card(charter, draft, editable),
            _pair(boxes[:2]),
            _pair(boxes[2:]),
            glossary_card,
        ],
        style=admin_styles.CARD_STACK,
    )


RULES_TITLE = "Architecture rules"
RULES_NONE_TEXT = "Not set. An Admin can add layers and components (Edit)."
# table id -> (heading, columns); the ids are the form names of agents/da_admin_forms.ARCH_TABLES.
ARCH_TABLE_VIEW = {
    "arch_layers": ("Layers", ("layer_id", "name", "owns")),
    "arch_components": (
        "Components", ("name", "layer_id", "role", "path_patterns", "capabilities"),
    ),
    "arch_calls": (
        "Allowed calls (anything not listed is not allowed)", ("from_layer", "to_layer"),
    ),
    "arch_gateway": (
        "Gateway rules (calls to an outside system only through one component)",
        ("external", "component"),
    ),
}


def _rules_card(charter: Charter, draft: dict | None, editable: bool):
    """Upgrade I R1, R2: layers, components, calls, gateway rules. Saved with the charter."""
    rules = charter.arch_rules
    saved = {
        "arch_layers": rules.layers,
        "arch_components": rules.components,
        "arch_calls": rules.allowed_calls,
        "arch_gateway": rules.gateway_rules,
    }
    if not editable and not any(saved.values()):
        return admin_card(RULES_TITLE, dmc.Text(RULES_NONE_TEXT, size="sm"), "🧱")
    parts = [] if editable else [arch_report_bar("charter")]
    for table, (heading, columns) in ARCH_TABLE_VIEW.items():
        rows = _draft(draft, table, [item.model_dump() for item in saved[table]])
        parts.append(dmc.Text(heading, size="sm", fw=600, mt="sm"))
        parts.append(list_table(TAB_CHARTER, table, columns, rows, editable))
    return admin_card(RULES_TITLE, html.Div(parts), "🧱")


MAP_TITLE = "Architecture map"
MAP_NONE_TEXT = "No architecture map yet. Admin can upload one in edit mode."
MAP_OPEN_LABEL = "Open full screen"
MAP_FRAME_ID = "da-arch-map-frame"
MAP_UPLOAD_TYPE = "adm-upload"
MAP_UPLOAD_LABEL = "Choose an SVG file (up to 5 MB), then Save"
MAP_REPLACE_LABEL = "Replace the map: choose an SVG file, then Save"
MAP_REMOVE_LABEL = "Remove map"
ACTION_MAP_REMOVE = "mapremove"
# Upload id carries the tab so the charter tab's save callback finds it with the usual pattern.
MAP_UPLOAD_ID = {"type": MAP_UPLOAD_TYPE, "tab": TAB_CHARTER, "name": "arch_map"}


def _map_upload(has_map: bool):
    """Upgrade I M1: upload / Replace / Remove, shown in edit mode only. The file is read when
    Save is pressed, so the one version holds the map with every other change."""
    upload = dcc.Upload(
        dmc.Text(MAP_REPLACE_LABEL if has_map else MAP_UPLOAD_LABEL, size="sm"),
        id=MAP_UPLOAD_ID,
        accept=".svg,image/svg+xml",
        multiple=False,
        # a 5 MB file is about 6.7 MB as base64; the check itself runs in check_svg
        max_size=-1,
        style={
            "border": "1px dashed", "borderRadius": "6px", "padding": "10px", "cursor": "pointer",
        },
    )
    remove = (
        dmc.Button(
            MAP_REMOVE_LABEL, id=act_id(TAB_CHARTER, ACTION_MAP_REMOVE),
            variant="default", color="red", mt="xs",
        )
        if has_map
        else None
    )
    return html.Div([upload, remove] if remove else [upload])


def _map_card(version: RulebookVersion, editable: bool = False):
    """Upgrade I M2, M3, M5: the map in a sandboxed iframe, cut off from the page."""
    charter = version.rulebook.charter
    if not charter.arch_map:
        body = [dmc.Text(MAP_NONE_TEXT, size="sm")]
        if editable:
            body.append(_map_upload(False))
        return admin_card(MAP_TITLE, html.Div(body), "🗺️")
    url = map_url(version.version_number)
    updated = " by ".join(part for part in (charter.arch_map_at, charter.arch_map_by) if part)
    body = html.Div(
        [
            _map_upload(True) if editable else None,
            dmc.Group(
                [
                    dmc.Text(f"Updated {updated}" if updated else "", size="xs", c=da_styles.MUTED),
                    html.A(MAP_OPEN_LABEL, href=url, target="_blank", rel="noopener"),
                ],
                justify="space-between",
            ),
            # No allow-same-origin: the map gets its own empty origin, so it cannot read the page.
            html.Iframe(
                src=url,
                id=MAP_FRAME_ID,
                sandbox="allow-scripts",
                style={"width": "100%", "height": "80vh", "border": "0"},
            ),
        ]
    )
    return admin_card(MAP_TITLE, body, "🗺️")


def _pair(cards: list):
    return html.Div(cards, style=admin_styles.PAIR)


def _purpose(purpose: str, editable: bool):
    if not editable:
        return dmc.Text(purpose, size="sm")
    return dmc.Textarea(
        value=purpose,
        id={"type": "adm-field", "tab": TAB_CHARTER, "name": "purpose"},
        autosize=True,
        minRows=2,
    )


CHARTER_MARKERS = {
    "in_scope": "tick",
    "out_of_scope": "dot",
    "architecture_principles": "number",
    "constraints": "number",
}


def _charter_box(charter: Charter, draft: dict | None, editable: bool, name: str, label: str):
    rows = _text_rows(_draft(draft, name, getattr(charter, name)))
    table = list_table(
        TAB_CHARTER, name, (TEXT_COLUMN,), rows, editable, marker=CHARTER_MARKERS[name]
    )
    return admin_card(label, table, style={"height": "100%", "boxSizing": "border-box"})


def _charter_size(charter: Charter):
    """The size meter: a coloured pill and a bar (green under 80%, amber to 100%, red over)."""
    size = check_charter_size(charter)
    return dmc.Group(
        [
            dmc.Badge(
                f"Charter size: {size.characters} characters ({size.percent:.0f}% of the limit)",
                variant="light",
                style=admin_styles.pill_style(size.status),
            ),
            dmc.Progress(
                value=min(size.percent, 100),
                color=admin_styles.pill_style(size.status)["color"],
                w=160,
            ),
        ],
        my="xs",
    )


# --- UI standards and Coding standards (Phase 11b) ---

RULE_COLUMNS = (
    "rule_id",
    "title",
    "tags",
    "severity",
    "why",
    "good_example",
    "bad_example",
    "find_pattern",
    "source",
)
GOLDEN_COLUMNS = ("title", "program_type", "module_path", "tags", "code", "why")
# Fix G10 A2: design advice rules. Source is kept by plain code, not edited here.
ADVICE_TABLE = "design_advice"
ADVICE_COLUMNS = ("rule_id", "when", "suggest", "why", "trade_off")
ADVICE_TITLE = "Design advice"
ADVICE_NOTE = (
    "Advice the assistant gives when a request names how to do something. "
    "To be checked by plain code too, write When as: output read by program and csv is asked "
    "(who reads it: program, AI search, person or mixed). Remove a row to retire it."
)
# The stored value stays must_fix (the server checks it); the person reads the plain words (AF-2).
SEVERITY_CHOICES = [{"value": key, "label": words} for key, words in SEVERITY_WORDS.items()]


SONAR_REFRESH_BTN = "adm-sonar-refresh-btn"
SONAR_STATUS = "adm-sonar-status"
SONAR_PILL = "adm-sonar-pill"
SONAR_SAMPLE_ID = "adm-sonar-sample"
SONAR_FIELD_PREFIX = "sonar_"  # a field named sonar_MAJOR holds the severity for MAJOR
RULES_TABLE = "rules"
RULE_KIND_OF_TAB = {TAB_UI: "ui_convention", TAB_CODING: "judgement"}
RULE_TITLE_OF_TAB = {TAB_UI: "UI rules", TAB_CODING: "Judgement rules"}
RULE_ID_HINT = (
    "Add row hands out the next rule ID at once. The number stays used up even if you Cancel."
)
CITED_COLUMN = "cited"
BRAND_TABLE = "brand_constants"
BRAND_COLUMNS = ("name", "value", "source")
BRAND_NOTE = "These guide the AI's new screen code. They do not recolour the running app."


def _rule_rows(version: RulebookVersion, kind: str, draft: dict | None) -> list[dict]:
    mine = [r.model_dump() for r in version.rulebook.rules if r.kind == kind]
    return _draft(draft, RULES_TABLE, mine)


def _tags_hint(version: RulebookVersion, kind: str) -> str:
    tags = sorted({tag for r in version.rulebook.rules if r.kind == kind for tag in r.tags})
    return "Tags in use: " + (", ".join(tags) if tags else "none yet") + ". One tag per line."


def rules_view(
    tab: str,
    version: RulebookVersion,
    editable: bool = False,
    draft: dict | None = None,
    active: bool = True,
    cited: dict[str, int] | None = None,
    fires: dict[str, int] | None = None,
    modules: list[str] | None = None,
    shown_draft: bool = False,
):
    """UI standards (ui_convention rules) or Coding standards (judgement rules plus lists).
    `shown_draft`: the rows are the rule draft's values (Upgrade H D4), marked "(draft)"."""
    kind = RULE_KIND_OF_TAB[tab]
    cited = cited or {}
    rows = _rule_rows(version, kind, draft)
    columns = RULE_COLUMNS
    if tab == TAB_CODING:
        # Cited is read only and not part of the form: the Tester's kept findings are counted.
        columns = (*RULE_COLUMNS, CITED_COLUMN)
        rows = [{**row, CITED_COLUMN: cited.get(str(row.get("rule_id", "")), 0)} for row in rows]
    pill = version_line(version, active)
    mark = f" {DRAFT_MARK}" if shown_draft else ""
    counter = dmc.Text(
        f"{RULE_TITLE_OF_TAB[tab]}{mark}: {rule_counter_text(kind, len(rows))}", size="sm", fw=600
    )
    tags = dmc.Text(_tags_hint(version, kind), size="xs", c=da_styles.MUTED)
    hint = (
        [
            dmc.Text(RULE_ID_HINT, size="xs", c=da_styles.MUTED),
            dmc.Text(FIND_PATTERN_HINT, size="xs", c=da_styles.MUTED),
        ]
        if editable
        else []
    )
    table = list_table(
        tab,
        RULES_TABLE,
        columns,
        rows,
        editable,
        kinds={"rule_id": READONLY, "severity": SEVERITY_CHOICES},
        static=(CITED_COLUMN,) if tab == TAB_CODING else (),
    )
    if tab == TAB_UI:
        brand_rows = _draft(
            draft, BRAND_TABLE, [c.model_dump() for c in version.rulebook.brand_constants]
        )
        shown_brand = (
            list_table(
                TAB_UI,
                BRAND_TABLE,
                BRAND_COLUMNS,
                brand_rows,
                True,
                kinds={"name": READONLY},
            )
            if editable
            else brand_panel(version.rulebook.brand_constants)
        )
        brand = admin_card(
            "Brand constants",
            html.Div([dmc.Text(BRAND_NOTE, size="xs", c=da_styles.MUTED, mb="xs"), shown_brand]),
            "🎨",
            actions=pill,
        )
        # Read view: the conventions are drawn as rows (not twice as a table).
        shown = table if editable else convention_rows(rows)
        conventions = admin_card("UI conventions", html.Div([counter, shown, tags, *hint]), "📏")
        if not editable:
            return card_grid([brand], [conventions])
        return html.Div([brand, conventions], style=admin_styles.CARD_STACK)
    if editable:  # the edit form is one column of cards
        judgement = admin_card(
            "Judgement rules", html.Div([counter, table, tags, *hint]), "⚖️", actions=pill
        )
        extras = _coding_extras(version, True, draft, modules, pill)
        return html.Div([judgement, *extras], style=admin_styles.CARD_STACK)
    extras = _coding_extras(version, False, draft, modules, pill)
    return html.Div([rule_panel_div(rows, fires or {}), *extras], style=admin_styles.CARD_STACK)


def _coding_extras(
    version: RulebookVersion,
    editable: bool,
    draft: dict | None,
    modules: list[str] | None,
    pill=None,
):
    policy = version.rulebook.policy
    golden = _draft(
        draft, "golden_examples", [g.model_dump() for g in version.rulebook.golden_examples]
    )
    approved = _draft(draft, "approved_libraries", policy.approved_libraries)
    blocked = _draft(draft, "blocked_imports", policy.build_blocked_imports)
    # The picker lists the index plus each example's own path (it may have left the index).
    picks = sorted({*(modules or []), *(g.get("module_path", "") for g in golden)} - {""})
    libraries = admin_card(
        NOTES_TITLE,
        list_table(TAB_CODING, "approved_libraries", (TEXT_COLUMN,), _text_rows(approved), True)
        if editable
        else library_chips(approved),
    )
    imports = admin_card(
        "Blocked imports",
        list_table(TAB_CODING, "blocked_imports", (TEXT_COLUMN,), _text_rows(blocked), True)
        if editable
        else library_chips(blocked, blocked=True),
    )
    examples = admin_card(
        "Golden examples (the Generator follows the one that matches the program type)",
        list_table(
            TAB_CODING,
            "golden_examples",
            GOLDEN_COLUMNS,
            golden,
            editable,
            kinds={"program_type": list(PROGRAM_TYPES), "module_path": picks},
        )
        if editable
        else golden_cards(golden),
    )
    advice_rows = _draft(
        draft, ADVICE_TABLE, [r.model_dump() for r in version.rulebook.design_advice]
    )
    advice = admin_card(
        ADVICE_TITLE,
        html.Div(
            [
                dmc.Text(ADVICE_NOTE, size="xs", c=da_styles.MUTED, mb="xs"),
                list_table(
                    TAB_CODING,
                    ADVICE_TABLE,
                    ADVICE_COLUMNS,
                    advice_rows,
                    editable,
                    kinds={"rule_id": READONLY},
                ),
            ]
        ),
        "💡",
    )
    if editable:  # the edit form stays one column of tables
        sonar = admin_card("SonarQube severity map", _sonar_map(policy, True, draft))
        return [libraries, imports, sonar, examples, advice]
    # Read view, as in the demo: two rows of two side-by-side panels, each in its own window.
    chosen = policy.sonar_severity_map
    checks = admin_card(
        "Automatic checks (SonarQube)",
        html.Div(
            [
                dmc.Group(
                    [
                        dmc.Badge("Governed in SonarQube", variant="light", tt="none"),
                        dmc.Badge(
                            source_pill(load_snapshot()),
                            id=SONAR_PILL,
                            variant="outline",
                            tt="none",
                        ),
                        dmc.Button(
                            "Refresh from SonarQube",
                            id=SONAR_REFRESH_BTN,
                            size="xs",
                            disabled=not sonar_configured(load_settings()),
                        ),
                        dmc.Text(
                            "" if sonar_configured(load_settings()) else NOT_CONNECTED,
                            id=SONAR_STATUS,
                            size="xs",
                        ),
                    ]
                ),
                html.Div(sonar_sample_view(chosen), id=SONAR_SAMPLE_ID),
            ]
        ),
        "🔍",
    )
    severity = admin_card("SonarQube severity map", _sonar_lines(chosen, False), "🎚️")
    golden_window = admin_card(
        "Golden examples (the Generator follows the one that matches the program type)",
        golden_cards(golden),
        "⭐",
        actions=pill,
    )
    library_window = admin_card(
        "Libraries",
        dmc.Stack(
            [
                dmc.Text(NOTES_TITLE, fw=600, size="sm"),
                library_chips(approved),
                dmc.Text("Blocked imports", fw=600, size="sm", mt="xs"),
                library_chips(blocked, blocked=True),
            ],
            gap=4,
        ),
        "📦",
    )
    # Libraries and the severity map are short, so they share the right column next to the tall
    # golden examples; the SonarQube table is wide, so it gets the full width underneath.
    installed = installed_card(installed_if_known(load_settings()))
    return [card_grid([golden_window], [library_window, installed, severity]), advice, checks]


def _sonar_map(policy: Policy, editable: bool, draft: dict | None):
    """Edit view: the severity boxes and the sample table in one block."""
    chosen = _draft(draft, "sonar_map", policy.sonar_severity_map)
    return html.Div([_sonar_lines(chosen, editable), sonar_sample_view(chosen)])


def _sonar_lines(chosen: dict, editable: bool):
    lines = []
    for key in SONAR_SEVERITY_KEYS:
        value = chosen.get(key, "")
        if editable:
            lines.append(
                dmc.Select(
                    label=f"SonarQube {key}",
                    data=SEVERITY_CHOICES,
                    value=value or None,
                    id={"type": "adm-field", "tab": TAB_CODING, "name": SONAR_FIELD_PREFIX + key},
                    size="xs",
                    w=220,
                )
            )
        else:
            lines.append(dmc.Text(f"{key}: {_plain(value)}", size="sm"))
    return dmc.Stack(lines, gap=2)


def sonar_sample_view(chosen: dict):
    """The sample checks with the severity each would get under the map."""
    sample = sample_with_mapping(chosen)
    return html.Div(
        [
            dmc.Text(
                SAMPLE_BANNER if load_snapshot() is None else "",
                size="xs",
                c=da_styles.MUTED,
                mt="sm",
            ),
            dmc.Table(
                [
                    dmc.TableThead(
                        dmc.TableTr([dmc.TableTh(h) for h in ("Check", "Name", "Sonar", "Mapped")])
                    ),
                    dmc.TableTbody(
                        [
                            dmc.TableTr(
                                [
                                    dmc.TableTd(dmc.Text(_plain(row[k]), size="xs"))
                                    for k in ("key", "name", "sonar", "mapped")
                                ]
                            )
                            for row in sample
                        ]
                    ),
                ],
                withTableBorder=True,
            ),
        ]
    )

