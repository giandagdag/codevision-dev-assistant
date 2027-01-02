"""What the rule draft buttons do (Upgrade H: Check impact, Publish, Discard). Thin: the work is in
agents/da_admin_forms.py (checks and draft), agents/da_rule_publish.py and agents/da_rule_draft.py.

`content` is the page's own `_content` function, handed in so this file never imports the page
callbacks (they import this file).
"""

from dash import dcc, no_update
from dash.exceptions import PreventUpdate
from pydantic import ValidationError

from agents import da_admin_job as job
from agents.da_admin_diff import open_request_lines
from agents.da_admin_forms import (
    RESULT_ASK_REPLACE,
    RESULT_DRAFTED,
    RESULT_PROBLEMS,
    RESULT_SAVED,
    RESULT_STALE,
    check_impact_from_form,
)
from agents.da_current_user import NotAdmin, NotSignedIn, acting_id, require_admin
from agents.da_rule_draft import (
    STATE_OPEN,
    discard_draft,
    draft_report_state,
    draft_rulebook,
    read_draft,
)
from agents.da_rule_impact_job import check_stall, pdf_download_data, start_report
from agents.da_rule_publish import (
    ASK_WITHOUT_REPORT,
    KIND_ASK,
    KIND_PUBLISHED,
    KIND_STALE,
    publish_draft,
)
from agents.da_rule_publish_now import RESULT_ASK_PUBLISH_NOW, publish_now
from db_table_functions.db_tbl_da_rulebook import get_active_version, get_version
from layouts.da_admin_draft import (
    ACTION_DISCARD,
    ACTION_PUBLISH,
    ACTION_PUBLISH_ANYWAY,
    ACTION_PUBLISH_NOW,
    ACTION_PUBLISH_NOW_YES,
    ACTION_REPLACE,
    ACTION_RUN_REPORT,
    DISCARDED,
    DRAFT_SAVED,
    PUBLISH_NOW_LABEL,
    REPLACE_LABEL,
    ask_notice,
    banner_state,
    draft_banner,
)
from layouts.da_admin_page import message_notice, problem_notice, saved_notice

DRAFT_ACTIONS = (
    ACTION_PUBLISH, ACTION_PUBLISH_ANYWAY, ACTION_DISCARD, ACTION_REPLACE, ACTION_RUN_REPORT,
    ACTION_PUBLISH_NOW, ACTION_PUBLISH_NOW_YES,
)
PUBLISH_ANYWAY_LABEL = "Publish without a report"


def check_impact(settings, tab, form, note, base_version, active, content, replace=False):
    """Check impact: the Save checks, then a draft. Returns (tab content, still editing)."""
    require_admin(settings)
    base_number = base_version or active.version_number
    result = check_impact_from_form(
        settings.db_path, tab, form, base_number, acting_id(settings), note, replace=replace
    )
    if result.kind == RESULT_DRAFTED:
        start_report(settings, acting_id(settings))  # H-16: waits, with a reason, if a job runs
        notice = message_notice(DRAFT_SAVED.format(base=base_number), color="green")
        return content(settings, tab, active, notice=[notice]), False
    if result.kind == RESULT_ASK_REPLACE:
        notice = ask_notice(tab, result.message, ACTION_REPLACE, REPLACE_LABEL)
    elif result.kind == RESULT_PROBLEMS:
        notice = problem_notice(result.problems)
    elif result.kind == RESULT_STALE:
        notice = message_notice(result.message, reload_tab=tab, newest=result.newest_version)
    else:
        notice = message_notice(result.message)
    base = get_version(settings.db_path, base_number) or active
    is_active = base.version_number == active.version_number
    return content(
        settings, tab, base, editable=True, draft=form, notice=[notice], active=is_active
    ), True


def draft_action(settings, tab, name, form, note, base_version, active, content):
    """One click on the banner or on a question. Returns (tab content, still editing)."""
    require_admin(settings)
    if name in (ACTION_PUBLISH_NOW, ACTION_PUBLISH_NOW_YES):
        return _publish_now(settings, tab, name, form, note, base_version, active, content)
    if name == ACTION_REPLACE:
        return check_impact(settings, tab, form, note, base_version, active, content, True)
    if name == ACTION_RUN_REPORT:  # H-16: the report that waited, or one that failed or stopped
        start_report(settings, acting_id(settings))
        return content(settings, tab, active), False
    if name == ACTION_DISCARD:
        discard_draft(settings.db_path, acting_id(settings))
        return content(settings, tab, active, notice=[message_notice(DISCARDED)]), False
    check_stall(settings.db_path)  # I5: a dead job must not read as "still running"
    draft = read_draft(settings.db_path)
    report = draft_report_state(draft)
    result = publish_draft(
        settings.db_path, acting_id(settings), report, name == ACTION_PUBLISH_ANYWAY
    )
    if result.kind == KIND_PUBLISHED:
        saved = get_active_version(settings.db_path)
        lines = open_request_lines(settings.db_path, saved.version_number)
        notice = saved_notice(saved.version_number, [], lines)
        return content(settings, tab, saved, notice=[notice]), False
    if result.kind == KIND_ASK:
        notice = ask_notice(tab, ASK_WITHOUT_REPORT, ACTION_PUBLISH_ANYWAY, PUBLISH_ANYWAY_LABEL)
    else:  # refused or out of date: the plain words
        color = "yellow" if result.kind == KIND_STALE else "red"
        notice = message_notice(result.message, color=color)
    return content(settings, tab, get_active_version(settings.db_path), notice=[notice]), False


def _publish_now(settings, tab, name, form, note, base_version, active, content):
    """Publish now (G14 I1 to I3): ask first, then save one version with no draft or report."""
    require_admin(settings)
    base_number = base_version or active.version_number
    result = publish_now(
        settings.db_path, tab, form, base_number, acting_id(settings), note,
        confirmed=name == ACTION_PUBLISH_NOW_YES,
    )
    if result.kind == RESULT_SAVED:
        saved = get_active_version(settings.db_path)
        lines = open_request_lines(settings.db_path, saved.version_number)
        notice = saved_notice(saved.version_number, result.warnings, lines)
        return content(settings, tab, saved, notice=[notice]), False
    if result.kind == RESULT_ASK_PUBLISH_NOW:
        notice = ask_notice(tab, result.message, ACTION_PUBLISH_NOW_YES, PUBLISH_NOW_LABEL)
    elif result.kind == RESULT_STALE:
        notice = message_notice(result.message, reload_tab=tab, newest=result.newest_version)
    elif result.kind == RESULT_PROBLEMS and result.problems and not result.message:
        notice = problem_notice(result.problems)
    else:
        notice = message_notice(result.message)
    base = get_version(settings.db_path, base_number) or active
    is_active = base.version_number == active.version_number
    return content(
        settings, tab, base, editable=True, draft=form, notice=[notice], active=is_active
    ), True


def impact_download(settings, report_id: str):
    """The dcc.Download data for one saved report, or None when its PDF is gone."""
    require_admin(settings)
    found = pdf_download_data(settings.db_path, report_id or "")
    return dcc.send_bytes(found[0], found[1]) if found else None


def open_draft_for(settings, tab) -> dict:
    """The open draft when it was made on this tab, else an empty dict."""
    require_admin(settings)
    draft = read_draft(settings.db_path)
    return draft if draft.get("state") == STATE_OPEN and draft.get("tab") == tab else {}


def _rules_of(draft: dict):
    """The rulebook in the draft, or None when it does not fit this version of the app."""
    try:
        return draft_rulebook(draft)
    except ValidationError:
        return None


def draft_box(settings, tab, draft: dict):
    """The banner of this open draft, as it is now."""
    newest = get_active_version(settings.db_path).version_number
    state = draft_report_state(draft)
    pdf_ready = state == "ready" and pdf_download_data(settings.db_path, draft["report_id"])
    return draft_banner(
        tab, draft, newest, state, bool(pdf_ready), job.read_status(),
        unreadable=_rules_of(draft) is None,
    )  # fmt: skip


def with_open_draft(settings, tab, version) -> tuple:
    """(the version to draw, what tab_content needs to show the draft). Every way of drawing the
    read view of a tab uses this, so none can forget a waiting draft (Upgrade H D4, Fix G52 D1).
    Without a draft on this tab: the same version and nothing extra."""
    check_stall(settings.db_path)  # Fix G14 I5: a dead job must not read as "running"
    draft = open_draft_for(settings, tab)
    if not draft:
        return version, {}
    notice, rulebook = [draft_box(settings, tab, draft)], _rules_of(draft)
    if rulebook is None:  # the active values, and a banner that says why
        return version, {"notice": notice}
    shown = version.model_copy(update={"rulebook": rulebook})
    return shown, {"notice": notice, "shown_draft": True}


def banner_box_now(settings, tab, drawn: str) -> tuple:
    """(the banner, its state) for a banner box on the page, at one tick of the watcher (Fix G52
    D4). `drawn` is the state that is on the screen. The same state: nothing is drawn again, so the
    buttons never move under the mouse. No open draft on this tab any more: an empty box, because
    Publish and Discard always take the one open draft."""
    try:
        draft = open_draft_for(settings, tab)
    except (NotAdmin, NotSignedIn):  # quiet: an audit line at every tick would fill the audit
        raise PreventUpdate from None
    state = banner_state(draft)
    if state == drawn:
        return no_update, no_update
    return (draft_box(settings, tab, draft).children if draft else []), state
