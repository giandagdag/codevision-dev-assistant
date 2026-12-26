"""Repository and index tab: connection, refresh, exclusions, folders, index health."""

from datetime import datetime

import dash_mantine_components as dmc

from agents import da_admin_job as job
from agents.da_admin_index import read_health, recent_runs
from agents.da_admin_labels import label as field_label
from agents.da_admin_overview import READING_PYTHON
from agents.da_admin_rebuild import running_since
from agents.da_admin_starter import starter_at_work
from agents.da_sandbox_try import BASIC, NOT_WORKING, SANDBOX_LOCK, TRYING
from layouts.da_admin_build_tab import _number_field
from layouts.da_admin_card import admin_card, card_grid
from layouts.da_admin_common import (
    TAB_REPO,
    TEXT_COLUMN,
    _draft,
    _text_rows,
    list_table,
    version_pill,
    word_chips,
)
from layouts.da_admin_index_panels import (
    REFRESH_MODES,
    fixed_skip_rows,
    health_tiles,
    index_pill,
    rebuild_controls,
    recent_refreshes,
    refresh_tiles,
)
from layouts.da_admin_starter_card import scope_alert
from pydantic_classes.da_rulebook_models import Policy, RulebookVersion

# --- Repository and index (Phase 11c, spec 11) ---

REPO_LIST_TABLES = (
    ("allowed_folders", "Allowed folders"),
    ("workspace_markers", "Workspace markers"),
)
REPO_PATTERN = "new_file_name_pattern"
REPO_SIZE = "workspace_max_file_kb"


def repo_view(
    version: RulebookVersion,
    server: list[tuple[str, str]] | None,
    editable: bool = False,
    draft: dict | None = None,
    active: bool = True,
    ask_rebuild: bool = False,
):
    """Read-only server settings, then the four editable fields. `server` is (name, shown value)."""
    policy = version.rulebook.policy
    settings_lines = [_setting_line(name, value) for name, value in (server or [])]
    if server is not None:
        settings_lines.append(_sandbox_lock_line())
    pattern = _draft(draft, REPO_PATTERN, policy.new_file_name_pattern)
    if editable:
        pattern_widget = dmc.TextInput(
            label="New file name pattern (a regular expression)",
            value=pattern,
            id={"type": "adm-field", "tab": TAB_REPO, "name": REPO_PATTERN},
            size="xs",
        )
    else:
        pattern_widget = dmc.Text(f"New file name pattern: {pattern}", size="sm")
    health = read_health()
    runs = recent_runs()
    started = running_since()
    main = [
        admin_card(
            "Connection",
            _connection(policy, editable, draft, version.rulebook),
            "🔗",
            actions=version_pill(version, active),
        ),
        admin_card(
            "Refresh",
            refresh_tiles(
                _draft(draft, "index_refresh_mode", policy.index_refresh_mode),
                _draft(draft, "index_nightly_time", policy.index_nightly_time),
            ),
            "⟳",
        ),
        admin_card(
            "Exclusions",
            dmc.Stack(
                [
                    fixed_skip_rows(),
                    list_table(
                        TAB_REPO,
                        "index_exclusions",
                        EXCLUSION_COLUMNS,
                        _draft(draft, "index_exclusions", _exclusion_rows(policy)),
                        editable,
                        kinds={"kind": list(EXCLUSION_KINDS)},
                    ),
                ]
            ),
            "⊘",
        ),
        admin_card(
            "Allowed folders and markers",
            dmc.Stack(
                [
                    dmc.Stack(
                        [
                            dmc.Text(title, size="xs", c="dimmed"),
                            _repo_list(t, policy, editable, draft),
                        ],
                        gap=2,
                    )
                    for t, title in REPO_LIST_TABLES
                ]
            ),
            "📁",
        ),
        admin_card(
            "New files",
            dmc.Stack(
                [
                    pattern_widget,
                    dmc.Text("Largest file the laptop scan reads", size="xs", c="dimmed"),
                    _number_field(policy, REPO_SIZE, editable, draft, TAB_REPO),
                ]
            ),
            "＋",
        ),
        admin_card(
            "Server settings",
            dmc.Accordion(
                [
                    dmc.AccordionItem(
                        [
                            dmc.AccordionControl("Read only, set in .env"),
                            dmc.AccordionPanel(dmc.Stack(settings_lines, gap=2)),
                        ],
                        value="server",
                    )
                ],
                value=None,  # collapsed
            ),
            "⚙",
        ),
    ]
    side = [
        admin_card(
            "Index job",
            dmc.Stack(
                [
                    index_pill(health, datetime.now()),
                    rebuild_controls(started, runs, ask_rebuild, job.read_status()),
                    dmc.Text("Index health", fw=600, size="sm"),
                    *_not_used_alert(server),
                    health_tiles(health),
                    dmc.Text("Recent refreshes", fw=600, size="sm"),
                    recent_refreshes(runs),
                ]
            ),
            "▶",
        )
    ]
    return card_grid(main, side)  # spec 4: cards on the left, the index job on the right


PYTHON_LINE_ID = "adm-tests-run-with"


def setting_text(name: str, value: str) -> str:
    return f"{field_label(name)}: {value}"


def _setting_line(name: str, value: str):
    # Only a version that is not known yet gets the id: its callback fills the line (Fix G37 C3).
    extra = {"id": PYTHON_LINE_ID} if value == READING_PYTHON else {}
    return dmc.Text(setting_text(name, value), size="sm", **extra)


SANDBOX_LOCK_ID = "adm-sandbox-lock"


def _sandbox_lock_line():
    """Fix G39 C1: always drawn without the answer; its callback fills it, so the tab never waits
    for the try."""
    return dmc.Text(setting_text(SANDBOX_LOCK, TRYING), size="sm", id=SANDBOX_LOCK_ID)


def sandbox_lock_colour(state: str) -> str:
    """Red: tests are not safe to run here. Orange: a server without the full lock. A Windows
    laptop has the basic lock only, so there it is no warning. "inherit" is the plain colour of
    the card: the page cannot draw a colour that a callback sets to None."""
    if state.startswith(NOT_WORKING):
        return "red"
    return "orange" if state == BASIC else "inherit"


NOT_USED_LINE = (
    "Discover is not using this index. Set the search provider to codevision in the "
    "server settings and restart."
)


def _not_used_alert(server: list[tuple[str, str]] | None) -> list:
    """G7 D3: one amber line when the server's search provider is not the CodeVision index."""
    provider = dict(server or []).get("DA_SEARCH_PROVIDER")
    if provider is None or provider == "codevision":
        return []
    return [dmc.Alert(NOT_USED_LINE, color="yellow", variant="light", id="adm-index-not-used")]


def _repo_list(table: str, policy: Policy, editable: bool, draft: dict | None):
    """Allowed folders and markers: chips to read, a table to edit."""
    words = _draft(draft, table, getattr(policy, table))
    if not editable:
        return word_chips(words)
    return list_table(TAB_REPO, table, (TEXT_COLUMN,), _text_rows(words), True)


EXCLUSION_COLUMNS = ("pattern", "reason", "kind")
EXCLUSION_KINDS = ("Config", "Build", "Scratch")


def _exclusion_rows(policy: Policy) -> list[dict]:
    return [e.model_dump() for e in policy.index_exclusions]


def _connection(policy: Policy, editable: bool, draft: dict | None, rulebook=None):
    scope = _draft(draft, "index_folder_scope", policy.index_folder_scope)
    show = rulebook is not None and not editable
    alert = scope_alert(starter_at_work(rulebook)) if show else None
    lines = [
        *([alert] if alert is not None else []),
        dmc.Text(f"Bitbucket repository: {policy.index_repo or '(not set)'}", size="sm"),
        dmc.Text(f"Branch indexed: {policy.index_branch} 🔒", size="sm"),
    ]
    if editable:
        lines.append(
            dmc.TextInput(
                label="Folder scope (empty = the server's default source folder)",
                value=scope,
                id={"type": "adm-field", "tab": TAB_REPO, "name": "index_folder_scope"},
                size="xs",
            )
        )
        lines.append(
            dmc.Select(
                label="Refresh",
                data=[
                    {"value": k, "label": t, "disabled": k == "merge"} for k, t, _ in REFRESH_MODES
                ],
                value=_draft(draft, "index_refresh_mode", policy.index_refresh_mode),
                id={"type": "adm-field", "tab": TAB_REPO, "name": "index_refresh_mode"},
                size="xs",
            )
        )
        lines.append(
            dmc.TextInput(
                label="Nightly time (Singapore time, 24-hour HH:MM)",
                value=_draft(draft, "index_nightly_time", policy.index_nightly_time),
                id={"type": "adm-field", "tab": TAB_REPO, "name": "index_nightly_time"},
                size="xs",
            )
        )
    else:
        lines.append(
            dmc.Group([dmc.Text("Folder scope:", size="sm"), dmc.Code(scope or "(default)")], gap=4)
        )
    return dmc.Stack(lines, gap=2)
