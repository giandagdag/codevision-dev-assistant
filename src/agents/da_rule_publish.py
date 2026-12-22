"""Publish the rule draft as a new rulebook version (Upgrade H, D5). Plain code, no AI.

AS400 picture: the draft is the work copy, Publish is the "put into production" step. The same
Admin may publish (no second approver, decided). The version table stays append-only: the link
from a version to its impact report is kept in the draft file, not in the table.
"""

from dataclasses import dataclass
from pathlib import Path

from agents.da_admin_audit import add_admin_event
from agents.da_admin_diff import diff_rulebooks
from agents.da_rule_draft import (
    STATE_OPEN,
    STATE_PUBLISHED,
    close_draft,
    draft_rulebook,
    is_out_of_date,
    read_draft,
)
from agents.da_rule_impact_job import link_published
from db_table_functions.db_tbl_da_rulebook import (
    RulebookError,
    StaleSaveError,
    get_active_version,
    get_version,
    save_new_version,
)

REPORT_READY, REPORT_RUNNING = "ready", "running"
# Anything else (failed, stopped, waiting, none) asks once more before Publish.
KIND_PUBLISHED, KIND_ASK = "published", "ask_without_report"
KIND_REFUSED, KIND_STALE = "refused", "stale"
ASK_WITHOUT_REPORT = "Publish without an impact report?"


@dataclass(frozen=True)
class PublishResult:
    kind: str
    message: str = ""
    version_number: int | None = None


def publish_draft(
    db_path: Path,
    user: str,
    report_state: str,
    confirmed_without_report: bool = False,
    audit_dir: Path | None = None,
) -> PublishResult:
    """Save the open draft as the next version. Never raises for an Admin mistake."""
    draft = read_draft(db_path)
    if not draft:
        return PublishResult(KIND_REFUSED, "There is no rule draft to publish.")
    if draft["state"] != STATE_OPEN:
        return PublishResult(KIND_REFUSED, f"This draft was already {draft['state']}.")
    if report_state == REPORT_RUNNING:
        return PublishResult(KIND_REFUSED, "The impact report is still running.")
    active = get_active_version(db_path)
    stale = active is not None and is_out_of_date(draft, active.version_number)
    if report_state != REPORT_READY and not confirmed_without_report and not stale:
        return PublishResult(KIND_ASK, ASK_WITHOUT_REPORT)
    try:
        saved = save_new_version(
            db_path, draft_rulebook(draft), draft["base_version"], user, draft["note"]
        )
    except StaleSaveError as error:
        return PublishResult(KIND_STALE, str(error))  # same words as a plain Save
    except RulebookError as error:
        return PublishResult(KIND_REFUSED, str(error))
    base = get_version(db_path, draft["base_version"])
    changes = len(diff_rulebooks(base.rulebook, saved.rulebook).paths)
    close_draft(db_path, STATE_PUBLISHED, saved.version_number)
    link_published(db_path, draft["report_id"], saved.version_number)
    add_admin_event(
        "rule_published", user,
        f"v{saved.version_number} from draft {draft['draft_id']}, "
        f"report {draft['report_id'] or 'none'}, {changes} changes",
        directory=audit_dir,
    )
    return PublishResult(KIND_PUBLISHED, version_number=saved.version_number)
