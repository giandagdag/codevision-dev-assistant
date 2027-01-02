"""The Admin Overview in plain code (Phase 11c, spec sections 4 and 5): one row per rulebook area,
the "Needs attention" list, and when each area last changed. No AI, nothing is written.

Like a status panel on an AS400 menu: it reads the active rulebook and a few tables, and says in
plain words what an Admin should look at. A line is `info` (amber) or `red`. An area with no line
pointing at it is green.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from agents.da_account_cards import pending_count
from agents.da_admin_catalog import queue_rows
from agents.da_admin_diff import (
    AREA_BUILD,
    AREA_CATALOG,
    AREA_CHARTER,
    AREA_CODING,
    AREA_REPOSITORY,
    AREA_UI,
    TimelineRow,
    build_timeline,
)
from agents.da_admin_forms import capabilities_without_backup
from agents.da_admin_list import load_admin_list
from agents.da_admin_starter import starter_at_work
from agents.da_admin_suggestions import suggestions
from agents.da_admin_tag_cards import ai_cards
from agents.da_llm_client import sampling_for
from agents.da_models_seen import models_seen, scorecard_dir
from agents.da_safety_release import TITLE, StoppedRequest, list_stopped
from agents.da_sandbox_python import python_if_known, test_python
from agents.da_scorecard_store import newest_complete
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_build import ensure_build_tables
from db_table_functions.db_tbl_da_escalation import list_escalations
from db_table_functions.db_tbl_da_rulebook import get_active_version
from pydantic_classes.da_escalation_models import UNASSIGNED, EscalationRow
from pydantic_classes.da_rulebook_models import (
    MAX_JUDGEMENT_RULES,
    RETIRED_POLICY_FIELDS,
    Rulebook,
    RulebookVersion,
    check_charter_size,
)
from web.da_web_components import format_singapore_date

# The six areas on the Overview, in tab order (tabs 2 to 7 of the console).
AREA_ORDER = (AREA_CHARTER, AREA_REPOSITORY, AREA_CATALOG, AREA_UI, AREA_CODING, AREA_BUILD)

LEVEL_INFO = "info"
LEVEL_RED = "red"
STATUS_GREEN = "green"
STATUS_AMBER = "amber"
STATUS_RED = "red"
NOTHING_TO_DO = "Nothing needs attention."
NEVER_CHANGED = "not changed since v1"
MISSING_BACKUP_FILTER = "missing_backup"
REVIEW_QUEUE_FILTER = "review_queue"  # the jump button opens the Review queue view (Fix G4 L7)
AREA_USERS = "Users"  # fix G29 A-10: the label of the Users tab
AREA_SCORECARD = "AI scorecard"  # fix G41 C7: the label of its tab
PENDING_FILTER = "pending"  # opens the Users tab on the Pending chip once the address can say so


@dataclass(frozen=True)
class AttentionItem:
    area: str
    level: str  # LEVEL_INFO or LEVEL_RED
    text: str
    # Names a catalog filter the jump button should open (step 8 reads it); "" for none.
    filter: str = ""
    # Fix G5: a request the safety check stopped. The layout draws a Release panel for it.
    request_id: str = ""
    detail: str = ""


@dataclass(frozen=True)
class AreaRow:
    area: str
    summary: str
    status: str  # green, amber or red
    last_changed: str  # "v3 by admin-0001 on 02 Nov 2026" or NEVER_CHANGED


@dataclass(frozen=True)
class Overview:
    version: RulebookVersion
    areas: list[AreaRow]
    attention: list[AttentionItem]


def build_overview(settings, now: datetime | None = None) -> Overview | None:
    """Everything the Overview draws, from the active version and the open Unassigned queue.
    None when no rulebook has been published yet."""
    active = get_active_version(settings.db_path)
    if active is None:
        return None
    waiting = [row.waiting_since for row in queue_rows(settings)]
    overview = overview_from(
        active, waiting, build_timeline(settings.db_path), now, open_escalations(settings),
        len(ai_cards()) + len(suggestions()), len(starter_at_work(active.rulebook)),
        list_stopped(settings),
    )
    # Appended here, not in attention_items: that function's exact-list tests stay as they are
    overview.attention.extend(account_items(settings, active.rulebook.policy))
    overview.attention.extend(scorecard_items(settings))
    return overview


def account_items(settings, policy) -> list[AttentionItem]:
    """G29 A-10: two info rows, each only when its count is above 0. Reads the accounts and the
    Admin list when the Overview draws (never on a click, D3b)."""
    items = []
    waiting = pending_count(settings)
    if waiting:
        noun = "account request" if waiting == 1 else "account requests"
        items.append(AttentionItem(AREA_USERS, LEVEL_INFO, f"{waiting} {noun} to approve.",
                                   PENDING_FILTER))  # fmt: skip
    admins = load_admin_list(settings).lan_ids
    def not_admin(name: str) -> bool:
        return bool(name.strip()) and name.strip().upper() not in admins

    need = sum(
        1 for c in policy.capabilities if not_admin(c.named_senior) or not_admin(c.backup_senior)
    )
    if need:
        noun = "capability needs" if need == 1 else "capabilities need"
        items.append(AttentionItem(AREA_CATALOG, LEVEL_INFO, f"{need} {noun} an Admin senior."))
    return items


def scorecard_items(settings) -> list[AttentionItem]:
    """G41 C7: the AI server names another model than in the newest complete scorecard. Only roles
    that were measured there count. No complete scorecard yet: no line."""
    folder = scorecard_dir(settings.db_path)
    measured = newest_complete(folder)
    if measured is None:
        return []
    seen = models_seen(folder)
    changes = {  # two roles with the same change are one line
        (old, seen[role]): None
        for role, old in sorted(measured.models.items())
        if seen.get(role, old) != old
    }
    return [
        AttentionItem(AREA_SCORECARD, LEVEL_INFO,
                      f"The AI model changed since the last scorecard: {old} to {new}.")
        for old, new in changes
    ]  # fmt: skip


def open_escalations(settings) -> list[EscalationRow]:
    """The open escalation rows (Phase 10), read only. Empty on a database that has none yet."""
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)  # makes the escalations table too
        return [row for row in list_escalations(conn) if row.outcome == "open"]


def overview_from(
    version: RulebookVersion,
    waiting_since: list[datetime | None],
    timeline: list[TimelineRow],
    now: datetime | None = None,
    escalations: list[EscalationRow] | None = None,
    ai_proposals: int = 0,
    starter_items: int = 0,
    stopped: list[StoppedRequest] | None = None,
) -> Overview:
    """The pure part: given the version, the open queue's ages and the timeline, no database."""
    rulebook = version.rulebook
    # Fix G5: stopped requests come first, they block a developer right now.
    items = [
        AttentionItem(AREA_BUILD, LEVEL_RED, TITLE, request_id=row.request_id,
                      detail=f"{row.text}\nReason: {row.reason}")
        for row in stopped or []
    ]
    items += attention_items(rulebook, waiting_since, now)
    if starter_items:  # Fix G4 C2: home starter data still in the work catalog
        noun = "item" if starter_items == 1 else "items"
        text = f"Starter items in the catalog: {starter_items} made-up {noun} to remove."
        items.append(AttentionItem(AREA_CATALOG, LEVEL_INFO, text))
    if ai_proposals:  # fix 11-2: the AI scan's open cards
        noun = "proposal" if ai_proposals == 1 else "proposals"
        text = f"{ai_proposals} AI {noun} to review (Capability catalog tab)."
        items.append(AttentionItem(AREA_CATALOG, LEVEL_INFO, text, REVIEW_QUEUE_FILTER))
    items += escalation_items(escalations or [], rulebook.policy.admin_unassigned_stale_days, now)
    summaries = area_summaries(rulebook, len(waiting_since))
    changed = last_changed(timeline)
    areas = [
        AreaRow(area, summaries[area], area_status(items, area), changed.get(area, NEVER_CHANGED))
        for area in AREA_ORDER
    ]
    return Overview(version, areas, items)


def attention_items(
    rulebook: Rulebook, waiting_since: list[datetime | None], now: datetime | None = None
) -> list[AttentionItem]:
    """The Needs attention list (spec section 4). Empty means nothing to do."""
    policy = rulebook.policy
    items: list[AttentionItem] = []
    items += _charter_items(rulebook)
    items += _rule_count_items(rulebook)
    items += _queue_items(waiting_since, policy.admin_unassigned_stale_days, now)
    items += [
        AttentionItem(
            AREA_CATALOG,
            LEVEL_INFO,
            f"Capability '{name}' has no backup senior.",
            MISSING_BACKUP_FILTER,
        )
        for name in capabilities_without_backup(policy)
    ]
    items += [
        AttentionItem(
            AREA_BUILD, LEVEL_INFO, f"{trigger.name.replace('_', ' ').capitalize()} trigger is off."
        )
        for trigger in policy.escalation_triggers
        if not trigger.on
    ]
    for label, value in (
        ("Generator model", policy.generator_model),
        ("Tester model", policy.tester_model),
        ("Program tagger model", policy.tagger_model),
    ):
        if not value.strip():
            text = f"{label}: uses the server default."
            items.append(AttentionItem(AREA_BUILD, LEVEL_INFO, text))
    items += [
        AttentionItem(
            AREA_BUILD,
            LEVEL_INFO,
            f"Retired field '{name}' is still carried; the next save drops it.",
        )
        for name in carried_retired_fields(rulebook)
    ]
    return items


def carried_retired_fields(rulebook: Rulebook) -> list[str]:
    """Retired Policy fields that this version still holds a value for (empty for a fresh seed)."""
    return [name for name in RETIRED_POLICY_FIELDS if getattr(rulebook.policy, name)]


def _charter_items(rulebook: Rulebook) -> list[AttentionItem]:
    size = check_charter_size(rulebook.charter)
    if size.status == "green":
        return []
    level = LEVEL_RED if size.status == "red" else LEVEL_INFO
    return [
        AttentionItem(
            AREA_CHARTER,
            level,
            f"Charter is at {size.percent:.0f}% of its size limit ({size.status}).",
        )
    ]


def _rule_count_items(rulebook: Rulebook) -> list[AttentionItem]:
    count = sum(1 for rule in rulebook.rules if rule.kind == "judgement")
    if count > MAX_JUDGEMENT_RULES:
        text = f"Judgement rules: {count} of {MAX_JUDGEMENT_RULES}, over the cap."
        return [AttentionItem(AREA_CODING, LEVEL_RED, text)]
    if count >= MAX_JUDGEMENT_RULES - 1:
        text = f"Judgement rules: {count} of {MAX_JUDGEMENT_RULES}."
        return [AttentionItem(AREA_CODING, LEVEL_INFO, text)]
    return []


def _queue_items(
    waiting_since: list[datetime | None], stale_days: int, now: datetime | None
) -> list[AttentionItem]:
    if not waiting_since:
        return []
    now = now or datetime.now(UTC)
    many = len(waiting_since) != 1
    items = [
        AttentionItem(
            AREA_CATALOG,
            LEVEL_INFO,
            f"{len(waiting_since)} file{'s' if many else ''} "
            f"{'wait' if many else 'waits'} for a capability (Capability catalog tab).",
        )
    ]
    limit = timedelta(days=stale_days)
    stale = sum(1 for since in waiting_since if since is not None and now - since > limit)
    if stale:
        items.append(
            AttentionItem(
                AREA_CATALOG,
                LEVEL_RED,
                f"{stale} Unassigned file{'s' if stale != 1 else ''} waiting more than "
                f"{stale_days} days.",
            )
        )
    return items


def escalation_items(
    rows: list[EscalationRow], stale_days: int, now: datetime | None = None
) -> list[AttentionItem]:
    """Phase 10 (spec section 13): open escalations with no named senior, and open ones that have
    waited longer than the same stale limit the Unassigned queue uses."""
    now = now or datetime.now(UTC)
    unnamed = sum(1 for row in rows if row.senior_label == UNASSIGNED)
    limit = timedelta(days=stale_days)
    stale = sum(1 for row in rows if row.opened_at is not None and now - row.opened_at > limit)
    items = []
    if unnamed:
        text = f"{unnamed} escalation{'s' if unnamed != 1 else ''} "
        text += "have no named senior." if unnamed != 1 else "has no named senior."
        items.append(AttentionItem(AREA_CATALOG, LEVEL_INFO, text))
    if stale:
        text = f"{stale} escalation{'s' if stale != 1 else ''} open longer than {stale_days} days."
        items.append(AttentionItem(AREA_CATALOG, LEVEL_RED, text))
    return items


def area_status(items: list[AttentionItem], area: str) -> str:
    """green: no line for this area. amber: an info line. red: a red line."""
    levels = {item.level for item in items if item.area == area}
    if LEVEL_RED in levels:
        return STATUS_RED
    return STATUS_AMBER if levels else STATUS_GREEN


def area_summaries(rulebook: Rulebook, open_unassigned: int) -> dict[str, str]:
    """One plain line per area, such as "3 capabilities, 2 Unassigned"."""
    policy = rulebook.policy
    charter = rulebook.charter
    judgement = sum(1 for rule in rulebook.rules if rule.kind == "judgement")
    ui_rules = sum(1 for rule in rulebook.rules if rule.kind == "ui_convention")
    off = [t.name for t in policy.escalation_triggers if not t.on]
    return {
        AREA_CHARTER: f"{len(charter.glossary)} glossary terms; "
        f"{check_charter_size(charter).percent:.0f}% of the size limit",
        AREA_REPOSITORY: f"{len(policy.allowed_folders)} allowed folders, "
        f"{len(policy.workspace_markers)} workspace markers",
        AREA_CATALOG: f"{len(policy.capabilities)} capabilities, {open_unassigned} Unassigned",
        AREA_UI: f"{ui_rules} UI conventions",
        AREA_CODING: f"{judgement} judgement rules (of {MAX_JUDGEMENT_RULES}), "
        f"{len(policy.approved_libraries)} approved libraries",
        AREA_BUILD: f"max {policy.build_max_rounds} fix rounds, "
        f"{len(policy.escalation_triggers) - len(off)} of {len(policy.escalation_triggers)} "
        f"triggers on, {len(policy.flag_review_zones)} zones",
    }


TESTS_RUN_WITH = "Tests run with"
READING_PYTHON = "Reading the Python version..."


def tests_run_with(settings, wait: bool = True) -> str:
    """Fix G3: the Python the sandbox will use and its version, or why it cannot be used. Without
    `wait`, a version that is not known yet gives READING_PYTHON (Fix G37 C3)."""
    python = test_python(settings) if wait else python_if_known(settings)
    return READING_PYTHON if python is None else python.error or python.label


THINKING_LABEL = "AI thinks before answering"


def _thinking_text(settings) -> str:
    """Fix G4 T9: the thinking switch and the sampling values in plain words (no DA_ names)."""
    temperature, top_p, _ = sampling_for(settings)
    word = {"off": "off", "on": "on"}.get(settings.onprem_thinking, "server default")
    return f"{word}; temperature {temperature}, top_p {top_p}"


def server_settings_view(settings, wait: bool = True) -> list[tuple[str, str]]:
    """The read-only "Server settings" block of Repository and index (spec 11): .env name and the
    value to show. The folder is only "set" or "not set": no path, no key, no secret.
    `wait`: see tests_run_with."""
    return [
        ("DA_SEARCH_PROVIDER", str(settings.search_provider)),
        ("DA_SEARCH_TOP_K", str(settings.search_top_k)),
        ("DA_DISCOVERY_MAX_ROUNDS", str(settings.discovery_max_rounds)),
        ("DA_MAIN_SOURCE", str(settings.main_source)),
        ("DA_SANDBOX_SOURCE_DIR", "set" if settings.sandbox_source_dir else "not set"),
        ("DA_CODEVISION_SRC", "set" if settings.codevision_src else "not set"),
        ("DA_CODEVISION_PYTHON", "set" if settings.codevision_python else "not set"),
        (TESTS_RUN_WITH, tests_run_with(settings, wait)),
        (THINKING_LABEL, _thinking_text(settings)),
        # URL and token are only "set" / "not set": never the value
        ("DA_SONAR_URL", "set" if settings.sonar_url else "not set"),
        ("DA_SONAR_TOKEN", "set" if settings.sonar_token else "not set"),
        ("DA_SONAR_PROFILE", settings.sonar_profile or "default profile"),
        ("DA_SONAR_LANGUAGE", settings.sonar_language),
    ]


def last_changed(timeline: list[TimelineRow]) -> dict[str, str]:
    """For each area, the newest version that touched it (timeline rows are newest first)."""
    found: dict[str, str] = {}
    for row in timeline:
        for area in row.areas:
            found.setdefault(
                area,
                f"v{row.version_number} by {row.saved_by} on {format_singapore_date(row.saved_at)}",
            )
    return found
