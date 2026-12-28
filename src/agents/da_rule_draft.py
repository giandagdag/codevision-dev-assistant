"""The one rule draft (Upgrade H, D2, D3, D6). Plain code, no AI.

AS400 picture: the draft is a work copy of the rule file. The real rule versions are append-only
(like a journal), so a change waits here, outside the versions table, until Publish.
One draft file sits next to the database. A draft that is replaced, published or discarded is
moved to `da_rule_drafts_closed/`, never deleted.
"""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from agents.da_admin_audit import add_admin_event
from agents.da_admin_scheduler import sgt
from agents.da_safe_replace import replace_file
from pydantic_classes.da_rulebook_models import Rulebook

DRAFT_NAME = "da_rulebook_draft.json"
CLOSED_DIR = "da_rule_drafts_closed"
STATE_OPEN, STATE_PUBLISHED, STATE_DISCARDED, STATE_REPLACED = (
    "open", "published", "discarded", "replaced",
)


class DraftExistsError(Exception):
    """An open draft exists. The message is the question the Admin must answer (D2)."""


def _path(db_path: Path) -> Path:
    return Path(db_path).parent / DRAFT_NAME


def read_draft(db_path: Path) -> dict:
    """The current draft, or an empty dict when there is none or the file is damaged."""
    try:
        draft = json.loads(_path(db_path).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return draft if isinstance(draft, dict) and "rulebook" in draft else {}


def has_open_draft(db_path: Path) -> bool:
    return read_draft(db_path).get("state") == STATE_OPEN


def draft_rulebook(draft: dict) -> Rulebook:
    return Rulebook.model_validate(draft["rulebook"])


def draft_report_state(draft: dict) -> str:
    """"none" until the report job exists (step 11 writes `report_state` into the draft file)."""
    return draft.get("report_state", "none")


def replace_question(draft: dict) -> str:
    when = sgt(datetime.fromisoformat(draft["created_at"])).strftime("%d %b %Y %H:%M")
    return f"Replace the draft by {draft['created_by']} from {when}?"


def is_out_of_date(draft: dict, active_number: int) -> bool:
    is_open = draft.get("state") == STATE_OPEN
    return is_open and draft["base_version"] != active_number


def out_of_date_text(draft: dict, active_number: int) -> str:
    return f"v{active_number} was published after this draft. Discard it and redo your change."


def _write_file(path: Path, draft: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    side = path.with_name(path.name + ".new")
    side.write_text(json.dumps(draft, indent=1), encoding="utf-8")
    replace_file(side, path)  # a reader never sees half a file


def _archive(db_path: Path, draft: dict) -> None:
    closed = Path(db_path).parent / CLOSED_DIR / f"{draft['draft_id']}.json"
    _write_file(closed, draft)


def write_draft(
    db_path: Path,
    rulebook: Rulebook,
    base_version: int,
    tab: str,
    note: str,
    user: str,
    replace: bool = False,
    now: datetime | None = None,
) -> dict:
    """Save the edited rulebook as the one draft. An open draft needs replace=True (D2)."""
    old = read_draft(db_path)
    if old.get("state") == STATE_OPEN and not replace:
        raise DraftExistsError(replace_question(old))
    if old:
        was_open = old["state"] == STATE_OPEN
        _archive(db_path, {**old, "state": STATE_REPLACED if was_open else old["state"]})
    draft = {
        "draft_id": uuid.uuid4().hex[:8],
        "base_version": base_version,
        "tab": tab,
        "rulebook": rulebook.model_dump(mode="json"),
        "note": note,
        "created_by": user,
        "created_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
        "report_id": "",
        "state": STATE_OPEN,
        "published_version": 0,
    }
    _write_file(_path(db_path), draft)
    return draft


def close_draft(db_path: Path, state: str, published_version: int = 0) -> dict:
    """Mark the draft published or discarded. The file stays, with a copy in the closed folder."""
    draft = read_draft(db_path)
    if not draft:
        return {}
    draft = {**draft, "state": state, "published_version": published_version}
    _write_file(_path(db_path), draft)
    _archive(db_path, draft)
    return draft


def set_report_state(
    db_path: Path, state: str, report_id: str = "", reason: str = "", draft_id: str = ""
) -> None:
    """The report job's result on the open draft: waiting, running, ready, failed or stopped.
    With a draft_id, a draft that was replaced meanwhile is left alone (review Must fix 1)."""
    draft = read_draft(db_path)
    if draft.get("state") != STATE_OPEN or (draft_id and draft["draft_id"] != draft_id):
        return
    draft.update(report_state=state, report_reason=reason)
    if report_id:
        draft["report_id"] = report_id
    _write_file(_path(db_path), draft)


def discard_draft(db_path: Path, user: str, audit_dir: Path | None = None) -> bool:
    """D6: mark the open draft discarded and audit it. False when there is no open draft."""
    draft = read_draft(db_path)
    if draft.get("state") != STATE_OPEN:
        return False
    close_draft(db_path, STATE_DISCARDED)
    add_admin_event(
        "rule_draft_discarded", user, f"draft {draft['draft_id']} on v{draft['base_version']}",
        directory=audit_dir,
    )
    return True
