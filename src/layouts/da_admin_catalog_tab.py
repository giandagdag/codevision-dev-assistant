"""Capability catalog tab: the table, the Unassigned queue cards and their dialogs."""

from contextvars import ContextVar

import dash_mantine_components as dmc
from dash import html
from dash_iconify import DashIconify

from agents.da_admin_forms import capability_rows
from agents.da_admin_index import index_dir, read_health
from agents.da_admin_job import read_status, step_title
from agents.da_admin_list import load_admin_list
from agents.da_admin_modules import (
    SHOWN_MODULES,
    matches_search,
    module_chips,
    module_paths,
    modules_by_capability,
    share_counts,
)
from agents.da_admin_overview import REVIEW_QUEUE_FILTER
from agents.da_admin_rebuild import running_since
from agents.da_admin_review import (
    ReviewFilter,
    bulk_plan,
    filter_advice,
    filter_ai_cards,
    filter_requests,
    filter_suggestions,
    top_folders,
)
from agents.da_admin_starter import starter_at_work
from agents.da_admin_tag_store import last_tagged, read_tags
from agents.da_advice_decisions import card_id
from agents.da_advice_suggestions import SUGGESTION_TITLE
from agents.da_agent_items import count_agents
from agents.da_capability_suggest_job import BUTTON as SUGGEST_BUTTON
from configs.da_config import load_settings
from layouts.da_admin_agents_view import agents_pane
from layouts.da_admin_arch_bar import arch_report_bar
from layouts.da_admin_card import admin_card
from layouts.da_admin_catalog_meaning import CAP_MEANING_ID, SEARCH_PLACEHOLDER
from layouts.da_admin_catalog_panels import modules_modal, patterns_panel
from layouts.da_admin_common import (
    PATTERNS,
    TAB_CAPABILITY,
    TAB_REPO,
    _draft,
    goto_id,
    list_table,
    pat_id,
    version_pill,
)
from layouts.da_admin_job_bar import current_bar, locked
from layouts.da_admin_queue_ids import (  # noqa: F401  (other modules import these from here)
    CAT_PANE_AGENTS,
    CAT_PANE_CAPS,
    CAT_PANE_QUEUE,
    CAT_VIEW_ID,
    Q_ADV_ACCEPT,
    Q_ADV_DISMISS,
    Q_AI_ALL,
    Q_AI_ALL_DO,
    Q_AI_APPROVE,
    Q_AI_ASSIGN,
    Q_AI_REJECT,
    Q_AI_RETRY,
    Q_ALSO_ADD,
    Q_ALSO_REJECT,
    Q_APPLY,
    Q_APPLY_PATTERN,
    Q_APPROVE,
    Q_CANCEL,
    Q_CONFIRM,
    Q_FIND,
    Q_HIDE_RESOLVED,
    Q_MOVE,
    Q_NEW,
    Q_RECHECK,
    Q_REJECT,
    Q_SG_ASSIGN,
    Q_SG_OPEN,
    Q_SG_REJECT,
    Q_SG_REMOVE,
    Q_SG_SAVE,
    Q_SHOW_RESOLVED,
    Q_SUGGEST,
    QUEUE_BLOCK_ID,
    QUEUE_BUTTON_TYPE,
    QUEUE_NOTE_TYPE,
    QUEUE_PICK_TYPE,
    RQ_SEL_TYPE,
    VIEW_AGENTS,
    VIEW_CAPS,
    VIEW_QUEUE,
    queue_button_id,
)
from layouts.da_admin_review_view import bulk_bar, bulk_confirm, review_pane
from layouts.da_admin_starter_card import starter_card
from layouts.da_admin_tag_history_panel import tag_history_panel
from layouts.da_capability_map_view import map_link
from layouts.da_tagger_try_panel import tagger_try_panel
from pydantic_classes.da_rulebook_models import RulebookVersion
from styles import da_admin_styles as admin_styles
from styles import da_styles
from web.da_web_components import format_singapore_date, format_singapore_time

# --- Capability catalog and the Unassigned queue (Phase 11b) ---

MISSING_CHIP_LABEL = "Show: Missing backup"  # Fix G9 S3
FIND_BUTTON = "Find unassigned related programs"  # Fix G11 F1, renamed by Fix G14 I9
FIND_OPEN_QUEUE = "Open the Review queue"
FIND_HINT_TYPE = "adm-find-hint"  # the span round each Find button; its title names the job
# {"capability", "line", "cards"} while one click's redraw is built (Fix G14 I7); None otherwise
FIND_RESULT: ContextVar[dict | None] = ContextVar("find_result", default=None)
CATALOG_TABLE = "capabilities"
CATALOG_COLUMNS = ("name", "description", "named_senior", "backup_senior", "kind", "path_patterns")
CAPABILITY_KINDS = ("Business", "Shared foundation")
# Fix G4 L1: fixed column widths and one input height, so every row lines up.
CATALOG_WIDTHS = {
    "name": "16%",
    "description": "24%",
    "named_senior": "12%",
    "backup_senior": "12%",
    "kind": "12%",
    "path_patterns": "12%",
    "actions": "12%",
}
CATALOG_INPUT_HEIGHT = "56px"  # two lines of the xs text
SG_FIELDS = ("name", "desc", "named", "backup")  # dialog inputs: the id's uid is "<name>|<field>"
NO_CAPABILITIES = "No capabilities yet. Add one, or run an index build and let the AI suggest them."
REJECT = "Reject"  # Fix G6 words: constants so labels live in one place
ALSO_ADD = "Add"
ALSO_TITLE = "Also add {path} to {capability}?"
ADVICE_ACCEPT, ADVICE_DISMISS = "Accept", "Dismiss"  # Fix G10 R4
ADVICE_FIELDS = (("when", "When"), ("suggest", "Suggest"), ("why", "Why"),
                 ("trade_off", "Trade-off"))  # fmt: skip
ADVICE_REASON = "Reason for dismissing (optional)"
REMOVE_FROM_SUGGESTION = "Remove from this suggestion"
CREATE_AND_ASSIGN = "Create and assign"
CATALOG_HINT = (
    "First match wins: a file goes to the first capability in this list whose pattern matches. "
    "Use Move up and Move down to change the order."
)


def catalog_view(
    version: RulebookVersion,
    editable: bool = False,
    draft: dict | None = None,
    active: bool = True,
    queue: dict | None = None,
    modules: list[str] | None = None,
    missing_backup: bool = False,
    panel: dict | None = None,
    admins: tuple | None = None,
):
    """The catalog table (editable) with the Unassigned queue under it (read view only).
    `modules` is every indexed path (da_admin_modules.module_paths). `panel` opens the patterns
    side panel ({"kind": "patterns", "index": n}) or the pop-up ({"kind": "modules"}).
    `admins` is the Admin list people (LAN ID, name); None reads the file now (G29 A-8)."""
    policy = version.rulebook.policy
    rows = _draft(draft, CATALOG_TABLE, capability_rows(policy))
    paths = modules or []
    if editable:
        admins = _admins(admins)
        senior_kinds = {
            col: senior_options(admins, [r.get(col, "") for r in rows]) for col in SENIOR_COLUMNS
        }
        table = html.Div(
            [
                list_table(
                    TAB_CAPABILITY,
                    CATALOG_TABLE,
                    CATALOG_COLUMNS,
                    rows,
                    editable,
                    movable=True,
                    kinds={
                        "path_patterns": PATTERNS, "kind": list(CAPABILITY_KINDS), **senior_kinds,
                    },
                    widths=CATALOG_WIDTHS,
                    input_height=CATALOG_INPUT_HEIGHT,
                    add_label="+ Add capability",
                ),
                dmc.Button(
                    "Browse modules...",
                    id=pat_id(TAB_CAPABILITY, "openmods"),
                    leftSection=DashIconify(icon="tabler:list", width=16),
                    variant="default",
                    size="xs",
                    mt="xs",
                ),
                *_open_panel(panel, rows, policy.capabilities, paths),
            ]
        )
    else:
        table = html.Div(
            [
                tagged_header(),
                dmc.Group(
                    [
                        dmc.TextInput(
                            id=CAP_SEARCH_ID,
                            placeholder=SEARCH_PLACEHOLDER,
                            debounce=True,  # Enter, not per key: meaning search calls the embedder
                            size="xs",
                            w=380,
                        ),
                        dmc.Chip(MISSING_CHIP_LABEL, id=CAP_MISSING_ID, checked=missing_backup),
                    ],
                    justify="space-between",  # G9 S3: the chip sits at the far right end
                    mb="xs",
                ),
                html.Div(id=CAP_MEANING_ID),
                html.Div(
                    catalog_list(policy.capabilities, paths, "", missing_backup, admins),
                    id=CAP_LIST_ID,
                ),
            ]
        )
    catalog = admin_card(
        "Capabilities",
        html.Div(
            [
                dmc.Text(CATALOG_HINT, size="xs", c=da_styles.MUTED, mb="xs"),
                map_link(),
                *([] if editable else [arch_report_bar("catalog")]),
                table,
            ]
        ),
        "🧩",
        count=len(rows),
        actions=version_pill(version, active),
    )
    names = [c.name for c in policy.capabilities]
    starter = None if editable else starter_card(starter_at_work(version.rulebook))
    queue = queue or {}
    view = (queue.get("review") or {}).get("view") or VIEW_CAPS
    shown, hidden = {}, {"display": "none"}
    return html.Div(
        [
            dmc.SegmentedControl(
                id=CAT_VIEW_ID,
                data=view_options(queue, count_agents(index_dir(), policy)),
                value=view,
                mb="sm",
            ),
            html.Div(
                [
                    current_bar("catalog"),
                    *suggest_button(queue, editable),
                    html.Div(
                        [*([starter] if starter is not None else []), catalog],
                        style=admin_styles.CARD_STACK,
                    ),
                ],
                id=CAT_PANE_CAPS,
                style=shown if view == VIEW_CAPS else hidden,
            ),
            html.Div(
                [current_bar("queue"), queue_block(queue, names, disabled=editable)],
                id=CAT_PANE_QUEUE,
                style=shown if view == VIEW_QUEUE else hidden,
            ),
            # Fix G38: filled only when the view is open, like a tab since Fix G37
            html.Div(
                agents_pane(policy, paths) if view == VIEW_AGENTS else [],
                id=CAT_PANE_AGENTS,
                style=shown if view == VIEW_AGENTS else hidden,
            ),
        ]
    )


def suggest_button(queue: dict, disabled: bool = False) -> list:
    """Fix G6 S4: the Suggest button on the Capabilities view; other jobs grey it."""
    if not queue.get("offer_suggest"):
        return []
    button = dmc.Button(
        SUGGEST_BUTTON, id=queue_button_id(Q_SUGGEST), size="xs", variant="default",
        disabled=disabled, mb="xs",
    )
    return [locked("suggest", button, disabled)]


def view_options(queue: dict, agents: int = 0) -> list[dict]:
    """The three view buttons; the queue one carries the open count and the agents one (G38 B1) the
    number of agents, on and off (the job watcher redraws both)."""
    open_cards = sum(
        len(queue.get(k, ()))
        for k in ("rows", "ai_cards", "suggestions", "also_cards", "advice_suggestions")
    )
    return [
        {"value": VIEW_CAPS, "label": "Capabilities"},
        {"value": VIEW_QUEUE, "label": f"Review queue ({open_cards})"},
        {"value": VIEW_AGENTS, "label": f"Agents ({agents})"},
    ]


def tagged_header():
    """ "Programs last tagged ..., with index build ..." and a link to Repository and index."""
    when, build = last_tagged(), read_health().build_id
    text = (
        f"Programs last tagged {when}, with index build {build or 'unknown'}."
        if when
        else "Programs have not been tagged yet. Tagging runs as step 2 of the index job."
    )
    return dmc.Group(
        [
            dmc.Text(text, size="xs", c=da_styles.MUTED),
            dmc.Button(
                "Repository and index",
                id=goto_id(TAB_REPO, "catalog-index"),
                variant="subtle",
                size="compact-xs",
            ),
        ],
        gap="xs",
        mb="xs",
    )


CAP_SEARCH_ID = "adm-cat-search"
CAP_MISSING_ID = "adm-cat-missing"
CAP_LIST_ID = "adm-cat-list"
MODULE_TABLE = "capmodule"  # the Add module picker: one row, a capability and a path
MODULE_COLUMNS = ("capability", "path")


SENIOR_COLUMNS = ("named_senior", "backup_senior")


def _admins(admins: tuple | None) -> tuple:
    """The Admin list people, read now unless the caller already has them (page draw, D3b)."""
    return load_admin_list(load_settings()).people if admins is None else admins


def senior_options(admins: tuple, saved: list[str]) -> list[dict]:
    """G29 A-8: the Admins as "Full name (LAN ID)". A saved person who is not on the list stays
    as an option marked "(Not an Admin)", so opening the editor and saving never drops them."""
    data = [{"value": lan_id, "label": f"{name} ({lan_id})"} for lan_id, name in admins]
    known = {lan_id for lan_id, _ in admins}
    for value in dict.fromkeys(v.strip() for v in saved if v and v.strip()):
        if value not in known:
            mark = "" if value.upper() in known else " (Not an Admin)"
            data.append({"value": value, "label": value + mark})
    return data


def catalog_list(
    capabilities, paths: list[str], search: str = "", missing_backup: bool = False,
    admins: tuple | None = None,
):  # fmt: skip
    """The read-only catalog: one row per capability with its module chips (max 6, then +N more).
    A module claimed by two capabilities shows "×2". Search matches name, description or module.
    A senior who is not on the Admin list gets a "Not an Admin" pill (G29 A-8)."""
    known = {lan_id for lan_id, _ in _admins(admins)}
    by_capability = modules_by_capability(list(capabilities), paths)
    counts = share_counts(by_capability)
    summaries = {p: str(e.get("summary", "")) for p, e in read_tags().items()}  # fix 11-2 tooltips
    rows = []
    for c in capabilities:
        mine = by_capability[c.name]
        if missing_backup and c.backup_senior.strip():
            continue
        if not matches_search(
            c.name, c.description, mine, search, (c.named_senior, c.backup_senior)
        ):
            continue
        labels, more = module_chips(mine, counts, by_capability, c.name)
        chips = [
            _chip(label, summaries.get(path, ""))
            for label, path in zip(labels, mine[:SHOWN_MODULES], strict=False)
        ]
        if more:
            chips.append(dmc.Badge(f"+{more} more", variant="light", tt="none"))
        backup = c.backup_senior.strip() or "none"
        rows.append(
            dmc.TableTr(
                [
                    dmc.TableTd(dmc.Text(c.name, fw=600, size="sm")),
                    dmc.TableTd(dmc.Text(c.description, size="sm")),
                    dmc.TableTd(_senior_cell(c.named_senior, known)),
                    dmc.TableTd(
                        _senior_cell(c.backup_senior, known)
                        if c.backup_senior.strip()
                        else dmc.Badge(
                            backup, variant="light", style=admin_styles.pill_style("amber")
                        )
                    ),
                    dmc.TableTd(
                        dmc.Group(chips or [dmc.Text("none", size="xs")], gap=4),
                        style={"minWidth": "240px"},  # keeps the chips from being clipped
                    ),
                    dmc.TableTd([
                        # a disabled button gets no hover, so the span carries the tooltip (I9)
                        html.Span(
                            dmc.Button(  # Fix G11 F1: plain code, no AI; greyed while a job runs
                                FIND_BUTTON, id=queue_button_id(Q_FIND, cap=c.name),
                                size="compact-xs", variant="subtle",
                                disabled=running_since() is not None,
                            ),
                            id={"type": FIND_HINT_TYPE, "cap": c.name}, title=find_job_text(),
                        ),
                        *_find_slot(c.name),
                    ]),
                ]
            )
        )
    head = dmc.TableThead(
        dmc.TableTr(
            [
                dmc.TableTh(h)
                for h in (
                    "Capability", "Description", "Named senior", "Backup senior", "Modules",
                    "Actions",
                )
            ]
        )
    )
    parts: list = [dmc.Table([head, dmc.TableTbody(rows)])]
    if not rows:
        text = NO_CAPABILITIES if not capabilities else "No capability matches."
        parts.append(dmc.Text(text, style=da_styles.EMPTY_TEXT))
    return html.Div(parts)


def find_job_text() -> str:
    """Fix G14 I7, I9: why the Find button is greyed; empty when no job runs. Also the hint."""
    if running_since() is None:
        return ""
    return f"Another catalog job is running: {step_title(read_status())}."


def _find_slot(capability: str) -> list:
    """Fix G14 I7: the result line of the last Find related click, under that capability's button.
    It is set for the one redraw the click makes, so a later redraw clears it."""
    shown = FIND_RESULT.get()
    if not shown or shown["capability"] != capability:
        return []
    parts: list = [dmc.Text(shown["line"], size="xs", c=da_styles.MUTED)]
    if shown["cards"]:
        parts.append(dmc.Button(
            FIND_OPEN_QUEUE, id=goto_id(TAB_CAPABILITY, f"{REVIEW_QUEUE_FILTER}-find"),
            variant="subtle", size="compact-xs",
        ))
    return parts


def _chip(label: str, summary: str):
    """A module chip; the AI summary (when the scan has one) shows as a tooltip."""
    badge = dmc.Badge(label, variant="outline", tt="none")
    return dmc.Tooltip(badge, label=summary, multiline=True, w=260) if summary else badge


def _senior_cell(name: str, known: set[str]):
    person = _person(name)
    if not name.strip() or name.strip().upper() in known:
        return person
    pill = dmc.Badge("Not an Admin", variant="light", style=admin_styles.pill_style("amber"))
    return dmc.Stack([person, pill], gap=2, align="flex-start")


def _person(name: str):
    """A senior as a small initials circle and the full name (it wraps, never cut off)."""
    initials = "".join(word[0] for word in name.split()[:2]).upper()
    return dmc.Group(
        [dmc.Avatar(initials, size="sm", radius="xl", color="blue"), dmc.Text(name, size="sm")],
        gap="xs",
        wrap="nowrap",
    )


def _open_panel(panel: dict | None, rows: list[dict], capabilities, paths: list[str]) -> list:
    """The side panel or pop-up a click asked for. Rows come from the draft (unsaved names show)."""
    if not panel:
        return []
    if panel["kind"] == "patterns" and 0 <= panel["index"] < len(rows):
        row = rows[panel["index"]]
        return [
            patterns_panel(
                TAB_CAPABILITY, panel["index"], row.get("name", ""), _patterns_text(row), paths,
                panel.get("typed", ""), panel.get("error", ""),
            )  # fmt: skip
        ]
    if panel["kind"] == "modules":
        summaries = {p: str(e.get("summary", "")) for p, e in read_tags().items()}
        # Owners come from the saved catalog (the filter callback cannot see the unsaved draft).
        return [
            modules_modal(
                TAB_CAPABILITY, list(capabilities), paths, summaries, panel.get("target", "")
            )
        ]
    return []


def _patterns_text(row: dict) -> str:
    text = row.get("path_patterns", "")
    return "\n".join(text) if isinstance(text, list) else text


def _waiting_text(row) -> str:
    return format_singapore_date(row.waiting_since) if row.waiting_since else ""


def queue_block(queue: dict | None, capability_names: list[str], disabled: bool = False):
    """Open Unassigned files, what each would match today, and the buttons to resolve them.

    `queue` is {"rows": [QueueRow], "resolved": [UnassignedFile] or None, "dialog": dict or None,
    "notice": [component]}. While the catalog is edited the buttons are disabled (one change at
    a time)."""
    queue = queue or {"rows": [], "resolved": None, "dialog": None, "notice": []}
    rows = queue["rows"]
    ai_cards = queue.get("ai_cards", [])
    suggested = queue.get("suggestions", [])
    review = queue.get("review") or {}
    rf = review.get("filter") or ReviewFilter()
    selected = review.get("selected", [])
    above: list = [*queue.get("notice", [])]
    if queue.get("dialog"):
        above.append(_pattern_dialog(queue["dialog"]))
    above.extend(_ai_confirm_box(ai_cards, queue.get("ai_confirm"), disabled))
    if review.get("bulk"):
        bulk = review["bulk"]
        above.append(bulk_confirm(bulk["kind"], bulk_plan(selected, ai_cards), len(selected),
                                  bulk.get("target", "")))
    above.extend(_also_cards(queue.get("also_cards", []), disabled))
    if any(not c.capability for c in ai_cards):
        above.append(
            locked(
                "recheck",
                dmc.Button(
                    "Re-check the No capability fits programs against the new list",
                    id=queue_button_id(Q_RECHECK),
                    size="xs",
                    variant="default",
                    disabled=disabled,
                    mb="xs",
                ),
                disabled,
            )
        )
    items, shown, total = review_items(queue, capability_names, disabled, rf, selected)
    paths = [*(r.path for r in rows), *(c.path for c in ai_cards)]
    parts: list = [
        review_pane(
            rf, top_folders(paths), shown, total, items, above,
            bulk_bar(selected, ai_cards, capability_names, disabled), disabled,
        )
    ]
    if queue.get("resolved") is None:
        parts.append(
            dmc.Button(
                "Show resolved",
                id=queue_button_id(Q_SHOW_RESOLVED),
                variant="default",
                size="xs",
                mt="xs",
                disabled=disabled,
            )
        )
    else:
        parts.append(_resolved_table(queue["resolved"]))
        parts.append(
            dmc.Button(
                "Hide resolved",
                id=queue_button_id(Q_HIDE_RESOLVED),
                variant="default",
                size="xs",
                disabled=disabled,
            )
        )
    parts.append(tagger_try_panel(module_paths()))
    parts.append(tag_history_panel())
    waiting = len(rows) + len(ai_cards) + len(suggested) + len(queue.get("also_cards", []))
    waiting += len(queue.get("advice_suggestions", []))
    return admin_card("Review queue", html.Div(parts), "📥", count=waiting, id=QUEUE_BLOCK_ID)


def also_title(card) -> str:
    return ALSO_TITLE.format(path=card.path, capability=card.capability)


def _also_cards(cards, disabled: bool) -> list:
    """Fix G6 M4: one small card per program the AI thinks belongs in a second capability."""
    return [
        dmc.Paper(
            dmc.Group(
                [
                    dmc.Text(also_title(c), size="sm", fw=600),
                    dmc.Text(c.summary, size="xs", c=da_styles.MUTED),
                    dmc.Button(ALSO_ADD, id=queue_button_id(Q_ALSO_ADD, c.path, c.capability),
                               size="compact-xs", disabled=disabled),
                    dmc.Button(REJECT, id=queue_button_id(Q_ALSO_REJECT, c.path),
                               size="compact-xs", variant="default", disabled=disabled),
                ],
                gap="xs",
            ),
            withBorder=True, p="xs", mb="xs",
        )
        for c in cards
    ]


def review_items(queue: dict, capability_names: list[str], disabled: bool, rf, selected: list):
    """The cards inside the scrolling box after the filter, and (shown, total)."""
    rows = queue["rows"]
    ai_cards = queue.get("ai_cards", [])
    suggested = queue.get("suggestions", [])
    advice_cards = queue.get("advice_suggestions", [])
    open_name = queue.get("suggest_dialog")
    total = len(rows) + len(ai_cards) + len(suggested) + len(advice_cards)
    if not total:
        return [dmc.Text("No Unassigned files are waiting.", style=da_styles.EMPTY_TEXT)], 0, 0
    shown_advice = filter_advice(advice_cards, rf)
    shown_rows = filter_requests(rows, rf)
    shown_suggestions = filter_suggestions(suggested, rf)
    shown_cards = filter_ai_cards(ai_cards, rf)
    items: list = [_advice_card(c, disabled) for c in shown_advice]
    if shown_rows:
        items.append(dmc.Text("From a request", size="xs", fw=600, c=da_styles.MUTED))
        items.extend(_queue_card(r, capability_names, disabled) for r in shown_rows)
    items.extend(
        _suggestion_card(s, capability_names, disabled, card_key(s) == open_name)
        for s in shown_suggestions
    )
    if shown_cards:
        items.append(dmc.Text("From the AI scan", size="xs", fw=600, c=da_styles.MUTED))
    items.extend(
        _ai_card(c, capability_names, disabled, c.path in selected) for c in shown_cards
    )
    shown = len(shown_advice) + len(shown_rows) + len(shown_suggestions) + len(shown_cards)
    return items, shown, total


def _advice_card(card, disabled: bool = False):
    """Fix G10 R3 and R4: the drafted rule (every field editable) and how developers reacted."""
    uid = card_id(card.key)
    reasons = [
        dmc.Text(f"Kept because: {r}", size="xs", c=da_styles.MUTED) for r in card.keep_reasons
    ]
    fields = [
        dmc.TextInput(label=label, value=getattr(card, name), size="xs", disabled=disabled,
                      id={"type": QUEUE_NOTE_TYPE, "uid": f"{uid}|{name}"})
        for name, label in ADVICE_FIELDS
    ]  # fmt: skip
    return dmc.Paper(
        [
            dmc.Text(SUGGESTION_TITLE, size="sm", fw=600),
            *fields,
            dmc.Text(
                f"Given {card.given} times in {card.requests} requests (30 days). "
                f"Developers switched {card.switched} times, kept their choice {card.kept} times.",
                size="xs", c=da_styles.MUTED,
            ),
            *reasons,
            dmc.TextInput(label=ADVICE_REASON, value="", size="xs", disabled=disabled,
                          id={"type": QUEUE_NOTE_TYPE, "uid": f"{uid}|reason"}),
            dmc.Group(
                [
                    dmc.Button(ADVICE_ACCEPT, id=queue_button_id(Q_ADV_ACCEPT, uid),
                               size="xs", disabled=disabled),
                    dmc.Button(ADVICE_DISMISS, id=queue_button_id(Q_ADV_DISMISS, uid),
                               size="xs", variant="default", disabled=disabled),
                ],
                mt="xs",
            ),
        ],
        withBorder=True, p="sm", mb="xs",
    )  # fmt: skip


def _queue_card(row, capability_names: list[str], disabled: bool):
    """One Unassigned file as a card (L6): facts on top, the same buttons below."""
    start = row.would_match or row.picked_capability
    return dmc.Paper(
        [
            dmc.Code(row.path),
            dmc.Text(f"Developer's pick: {row.picked_capability}", size="xs", c=da_styles.MUTED),
            dmc.Text(
                f"Request {row.request_id}, waiting since {_waiting_text(row)}",
                size="xs",
                c=da_styles.MUTED,
            ),
            dmc.Text(f"Would match: {row.would_match or '(none)'}", size="xs", c=da_styles.MUTED),
            dmc.Text(f"Suggestion: {row.suggested or '(none)'}", size="xs", fw=600),
            dmc.Text(row.reason, size="xs", style=da_styles.EMPTY_TEXT),
            html.Div(
                dmc.Group(
                    [
                        *(
                            [
                                dmc.Button(
                                    "Approve",
                                    id=queue_button_id(Q_APPROVE, row.unassigned_id, row.suggested),
                                    size="xs",
                                    disabled=disabled,
                                )
                            ]
                            if row.suggested
                            else []
                        ),
                        dmc.Button(
                            "Confirm",
                            id=queue_button_id(Q_CONFIRM, row.unassigned_id),
                            size="xs",
                            disabled=disabled,
                        ),
                        dmc.Select(
                            data=capability_names,
                            value=start if start in capability_names else None,
                            id={"type": QUEUE_PICK_TYPE, "uid": row.unassigned_id},
                            size="xs",
                            w=150,
                            disabled=disabled,
                        ),
                        dmc.Button(
                            "Move to...",
                            id=queue_button_id(Q_MOVE, row.unassigned_id),
                            size="xs",
                            variant="default",
                            disabled=disabled,
                        ),
                        dmc.Button(
                            "New capability",
                            id=queue_button_id(Q_NEW, row.unassigned_id),
                            size="xs",
                            variant="default",
                            disabled=disabled,
                        ),
                        dmc.Button(
                            "Reject",
                            id=queue_button_id(Q_REJECT, row.unassigned_id),
                            size="xs",
                            variant="default",
                            color="red",
                            disabled=disabled,
                        ),
                    ],
                    gap="xs",
                ),
                style={"marginTop": "8px"},
            ),
        ],
        withBorder=True,
        p="sm",
        mb="xs",
    )


def _ai_confirm_box(cards, confirm: dict | None, disabled: bool) -> list:
    """The Approve all button, or its confirm box, when sure proposals exist (above the list).
    A card's path rides in the button id's `uid` (rows from a request use a number there)."""
    sure = [c for c in cards if c.confidence == "high" and c.capability]
    parts: list = []
    if confirm:
        lines = ", ".join(f"{name}: {n}" for name, n in confirm["counts"].items())
        waiting = confirm.get("suggestions", 0)  # S5: suggestions are never approved in bulk
        extra = f". {waiting} new-capability suggestions wait for your review." if waiting else ""
        parts.append(
            dmc.Paper(
                [
                    dmc.Text(
                        f"Approve {sum(confirm['counts'].values())} programs? {lines}{extra}",
                        size="sm",
                    ),
                    dmc.Group(
                        [
                            dmc.Button("Approve all", id=queue_button_id(Q_AI_ALL_DO), size="xs"),
                            dmc.Button(
                                "Cancel", id=queue_button_id(Q_CANCEL), size="xs", variant="default"
                            ),
                        ]
                    ),
                ],
                withBorder=True,
                p="sm",
                mb="xs",
            )
        )
    elif sure:
        parts.append(
            dmc.Button(
                f"Approve all high-confidence ({len(sure)})",
                id=queue_button_id(Q_AI_ALL),
                size="xs",
                disabled=disabled,
            )
        )
    return parts


def _ai_card(card, capability_names: list[str], disabled: bool, checked: bool = False):
    """One AI scan card, compact (L8): line 1 path, arrow, pills and actions; line 2 the summary
    on one line (full text on hover); the AI's reason only under "Why?"."""
    target = card.capability or "No capability fits"
    buttons = []
    if card.capability:  # no Approve when the AI found no fit
        buttons.append(
            dmc.Button(
                "Approve",
                id=queue_button_id(Q_AI_APPROVE, card.path, card.capability),
                size="xs",
                disabled=disabled,
            )
        )
    if card.unreadable:  # R5: the reason is in the card body; Try again tags this one program
        buttons.append(
            dmc.Button(
                "Try again",
                id=queue_button_id(Q_AI_RETRY, card.path),
                size="xs",
                disabled=disabled,
            )
        )
    buttons += [
        dmc.Select(
            data=capability_names,
            value=card.capability if card.capability in capability_names else None,
            id={"type": QUEUE_PICK_TYPE, "uid": card.path},
            size="xs",
            w=150,
            disabled=disabled,
        ),
        dmc.Button(
            "Assign to",
            id=queue_button_id(Q_AI_ASSIGN, card.path),
            size="xs",
            variant="default",
            disabled=disabled,
        ),
        dmc.Button(
            "Reject",
            id=queue_button_id(Q_AI_REJECT, card.path),
            size="xs",
            variant="default",
            color="red",
            disabled=disabled,
        ),
    ]
    return html.Div(
        [
            dmc.Group(
                [
                    dmc.Checkbox(
                        id={"type": RQ_SEL_TYPE, "path": card.path}, checked=checked, size="xs",
                        disabled=disabled,
                    ),
                    dmc.Code(card.path, style=admin_styles.REVIEW_PATH),  # never cut, wraps
                    dmc.Text(f"→ {target}", size="sm", fw=600),
                    dmc.Badge(card.confidence, variant="light", tt="none"),
                    dmc.Group(buttons, gap="xs", ml="auto"),
                ],
                gap="xs",
            ),
            html.Div(card.summary, title=card.summary, style=admin_styles.REVIEW_SUMMARY),
            *(
                [dmc.Text(card.reason, size="xs", style=da_styles.EMPTY_TEXT)]
                if card.unreadable
                else []
            ),
            html.Details(
                [
                    html.Summary("Why?", style={"fontSize": "12px", "cursor": "pointer"}),
                    *_why_lines(card),
                ]
            ),
        ],
        style=admin_styles.REVIEW_ROW,
    )


EVIDENCE_LABEL = "Evidence from the code"  # Fix G11 F9
AI_SAYS_LABEL = "AI says"


def _why_lines(card) -> list:
    """F9: the plain-code evidence and the AI's own reason, each under its label. A card with
    neither split (old data, unreadable) shows its one reason as before."""
    pairs = [(EVIDENCE_LABEL, card.evidence), (AI_SAYS_LABEL, card.ai_reason)]
    shown = [(label, text) for label, text in pairs if text]
    if not shown or card.unreadable:
        return [dmc.Text(card.reason, size="xs", style=da_styles.EMPTY_TEXT)]
    return [
        dmc.Text([dmc.Text(f"{label}: ", span=True, fw=600, size="xs"), text], size="xs",
                 style=da_styles.EMPTY_TEXT)
        for label, text in shown
    ]


LINKS_KEY = "links:"


def card_key(sug) -> str:
    """The button key of a suggestion card. A "from code links" card gets a prefix so it never
    shares an id with a tagger card of the same name or path (Fix G6 review)."""
    return f"{LINKS_KEY}{sug.name}" if sug.from_links else sug.name


def _suggestion_card(sug, capability_names: list[str], disabled: bool, dialog_open: bool):
    """S4: "New capability suggested: <name>" with its programs. Never created by itself."""
    chips = [
        dmc.Group(
            [
                _chip(path, summary),
                dmc.Button(
                    REMOVE_FROM_SUGGESTION if sug.from_links else "Remove",
                    id=queue_button_id(
                        Q_SG_REMOVE, path, state=LINKS_KEY if sug.from_links else ""
                    ),
                    size="compact-xs",
                    variant="subtle",
                    disabled=disabled,
                ),
            ],
            gap=2,
        )
        for path, summary in sug.modules.items()
    ]
    key = card_key(sug)
    buttons = [
        dmc.Button(
            CREATE_AND_ASSIGN, id=queue_button_id(Q_SG_OPEN, key), size="xs", disabled=disabled
        ),
        dmc.Select(
            data=capability_names,
            value=sug.existing if sug.existing in capability_names else None,
            id={"type": QUEUE_PICK_TYPE, "uid": key},
            size="xs",
            w=150,
            disabled=disabled,
        ),
        dmc.Button(
            "Assign to",
            id=queue_button_id(Q_SG_ASSIGN, key),
            size="xs",
            variant="default",
            disabled=disabled,
        ),
        dmc.Button(
            REJECT,
            id=queue_button_id(Q_SG_REJECT, key),
            size="xs",
            variant="default",
            color="red",
            disabled=disabled,
        ),
    ]
    parts = [
        dmc.Group(
            [
                dmc.Badge(sug.title, variant="light", tt="none"),
                dmc.Text(sug.name, size="sm", fw=600),
                dmc.Badge(sug.confidence, variant="light", tt="none"),
            ],
            gap="xs",
        ),
        dmc.Text(sug.description, size="sm"),
        *([dmc.Text(sug.counts, size="xs", c=da_styles.MUTED)] if sug.counts else []),
        dmc.Group(chips, gap="xs"),
        html.Div(dmc.Group(buttons, gap="xs"), style={"marginTop": "8px"}),
    ]
    if dialog_open:
        parts.append(_suggestion_dialog(sug))
    return dmc.Paper(parts, withBorder=True, p="sm", mb="xs")


def _suggestion_dialog(sug, admins: tuple | None = None):
    """Name and description to edit, senior and backup senior (Admins, empty allowed), then Save."""
    options = senior_options(_admins(admins), [])

    def field(name: str, label: str, value: str = ""):
        return dmc.TextInput(
            label=label,
            value=value,
            size="xs",
            id={"type": QUEUE_NOTE_TYPE, "uid": f"{card_key(sug)}|{name}"},
        )

    def senior(name: str, label: str):
        return dmc.Select(
            label=label, data=options, value=None, size="xs", searchable=True, clearable=True,
            id={"type": QUEUE_NOTE_TYPE, "uid": f"{card_key(sug)}|{name}"},
        )  # fmt: skip

    return dmc.Alert(
        [
            field("name", "Capability name", sug.name),
            field("desc", "Description", sug.description),
            senior("named", "Named senior"),
            senior("backup", "Backup senior (optional)"),
            dmc.Group(
                [
                    dmc.Button(
                        f"Save ({len(sug.modules)} programs)",
                        id=queue_button_id(Q_SG_SAVE, card_key(sug)),
                        size="xs",
                    ),
                    dmc.Button("Cancel", id=queue_button_id(Q_CANCEL), size="xs", variant="subtle"),
                ],
                mt="xs",
            ),
        ],
        color="blue",
        mt="xs",
    )


def _pattern_dialog(dialog: dict):
    """Asked after Confirm or Move: close the row, and (if it helps) also add the path as a
    pattern. dialog: uid, state, capability, path, offer (True when a pattern helps), reason."""
    uid, state, cap = dialog["uid"], dialog["state"], dialog["capability"]
    verb = "Confirm" if state == "confirmed" else f"Move to {cap}"
    parts: list = [
        dmc.Text(f"{verb}: {dialog['path']}", size="sm", fw=600),
        dmc.TextInput(
            label="Change note (needed only if you add the pattern)",
            id={"type": QUEUE_NOTE_TYPE, "uid": uid},
            value="",
        ),
    ]
    buttons = []
    if dialog["offer"]:
        parts.insert(
            1, dmc.Text(f"Also add this path as a pattern to '{cap}'? Next files then match.")
        )
        buttons.append(
            dmc.Button(
                "Add pattern and resolve",
                id=queue_button_id(Q_APPLY_PATTERN, uid, cap, state),
                size="xs",
            )
        )
    else:
        parts.insert(1, dmc.Text(dialog["reason"], size="sm"))
    buttons.append(
        dmc.Button(
            "Resolve without pattern",
            id=queue_button_id(Q_APPLY, uid, cap, state),
            size="xs",
            variant="default",
        )
    )
    buttons.append(
        dmc.Button("Cancel", id=queue_button_id(Q_CANCEL, uid), size="xs", variant="subtle")
    )
    return dmc.Alert([*parts, dmc.Group(buttons, mt="xs")], color="blue", mb="sm")


def _resolved_table(rows):
    if not rows:
        return dmc.Text("Nothing resolved yet.", style=da_styles.EMPTY_TEXT)
    header = ("Path", "State", "By", "When", "Moved to")
    body = []
    for row in rows:
        when = format_singapore_time(row.resolved_at) if row.resolved_at else ""
        values = (row.path, row.state, row.resolved_by, when, row.resolved_capability)
        body.append(dmc.TableTr([dmc.TableTd(dmc.Text(v, size="sm")) for v in values]))
    return dmc.Table(
        [dmc.TableThead(dmc.TableTr([dmc.TableTh(h) for h in header])), dmc.TableTbody(body)],
        withTableBorder=True,
    )
