"""Publish now: save a rule change as a new version at once, with no draft and no impact report
(Fix G14 I1 to I3). Plain code, no AI.

AS400 picture: the fast path to production for a change the Admin does not want to check first.
It refuses the same bad input Save refuses (same helpers), and it never touches the draft files.
"""

from pathlib import Path

from agents.da_admin_audit import add_admin_event
from agents.da_admin_diff import diff_rulebooks
from agents.da_admin_forms import (
    DRAFT_TABS,
    RESULT_PROBLEMS,
    RESULT_REFUSED_NOTE,
    RESULT_SAVED,
    RESULT_STALE,
    SaveResult,
    _edited_rulebook,
    _newest,
    _result_from_refusal,
    _warnings,
)
from agents.da_rule_draft import has_open_draft
from db_table_functions.db_tbl_da_rulebook import (
    RulebookError,
    StaleSaveError,
    check_before_save,
    save_new_version,
)

RESULT_ASK_PUBLISH_NOW = "ask_publish_now"  # message is the confirm text
DRAFT_OPEN_TEXT = "Discard or publish the draft first."
NOTE_SHORT_TEXT = "Write a change note of at least 10 characters."
WRONG_TAB_TEXT = "Publish now is only on UI standards and Coding standards."
CONFIRM_TEXT = (
    "Publish v{number} without an impact report? New requests use it from now; "
    "requests in progress keep their version."
)
MIN_NOTE_CHARS = 10


def publish_now(
    db_path: Path, tab: str, form: dict, base_version: int, user: str, note: str,
    confirmed: bool = False, audit_dir: Path | None = None,
) -> SaveResult:
    """Never raises for an Admin mistake. Without `confirmed` it checks everything and returns the
    confirm question (kind RESULT_ASK_PUBLISH_NOW); nothing is saved until it is asked again with
    `confirmed=True`."""
    if tab not in DRAFT_TABS:
        return SaveResult(RESULT_PROBLEMS, problems=[WRONG_TAB_TEXT])
    if has_open_draft(db_path):
        return SaveResult(RESULT_PROBLEMS, message=DRAFT_OPEN_TEXT, problems=[DRAFT_OPEN_TEXT])
    if len((note or "").strip()) < MIN_NOTE_CHARS:
        return SaveResult(RESULT_REFUSED_NOTE, message=NOTE_SHORT_TEXT)
    base, edited, refused = _edited_rulebook(db_path, tab, form, base_version)
    if refused:
        return refused
    try:
        edited = check_before_save(db_path, edited, base_version, user, note)
        if not confirmed:
            question = CONFIRM_TEXT.format(number=base_version + 1)
            return SaveResult(RESULT_ASK_PUBLISH_NOW, message=question)
        saved = save_new_version(db_path, edited, base_version, user, note)
    except StaleSaveError as error:
        return SaveResult(RESULT_STALE, message=str(error), newest_version=_newest(error))
    except RulebookError as error:
        return _result_from_refusal(str(error))
    changes = len(diff_rulebooks(base.rulebook, saved.rulebook).paths)
    add_admin_event(
        "rule_published", user,
        f"v{saved.version_number} by Publish now, report none, {changes} changes",
        directory=audit_dir,
    )
    return SaveResult(RESULT_SAVED, version_number=saved.version_number, warnings=_warnings(edited))
