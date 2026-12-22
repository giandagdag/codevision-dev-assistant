"""Fix G10 R4: Admin answers a "Suggested design advice rule" card.

Accept makes the next ADV rule (source `accepted suggestion`) as one new rulebook version, so plain
code backs it from then on. Dismiss hides the key for 90 days. Both are written to the Admin audit
(AS400 picture: a journal entry for a change that belongs to no single request).
"""

import json
from pathlib import Path

from pydantic import ValidationError

from agents.da_admin_audit import add_admin_event
from agents.da_admin_forms import RESULT_PROBLEMS, RESULT_SAVED, RESULT_STALE, SaveResult
from agents.da_advice_suggestions import DISMISSED, suggested_rules
from db_table_functions.db_tbl_da_rulebook import (
    RulebookError,
    StaleSaveError,
    get_active_version,
    save_new_version,
)
from pydantic_classes.da_rulebook_models import AdviceRule, find_rulebook_problems, next_advice_id

ACCEPTED = "advice_rule_accepted"
EDITABLE = ("when", "suggest", "why", "trade_off")
GONE = "That suggestion is not open any more."


def card_id(key: tuple[str, str, str]) -> str:
    """The key as one text for a button id (words never hold a tilde)."""
    return "~".join(key)


def key_of(text: str) -> tuple[str, str, str]:
    parts = text.split("~")
    return tuple((parts + ["", "", ""])[:3])  # type: ignore[return-value]


def _open_card(settings, key: tuple[str, str, str], directory: Path | None):
    rulebook = get_active_version(settings.db_path).rulebook
    cards = suggested_rules(settings.db_path, rulebook, directory=directory)
    return next((c for c in cards if c.key == key), None)


def dismiss_suggestion(
    settings, key: tuple[str, str, str], reason: str, admin: str, directory: Path | None = None
) -> bool:
    """False when the card is not open any more."""
    if _open_card(settings, key, directory) is None:
        return False
    text = json.dumps({"key": list(key), "reason": reason.strip()})
    add_admin_event(DISMISSED, admin, text, directory)
    return True


def accept_suggestion(
    settings, key: tuple[str, str, str], edits: dict, admin: str, base_version: int | None,
    directory: Path | None = None,
) -> SaveResult:
    """Save the card's rule (Admin may have edited any field) as the next rulebook version."""
    card = _open_card(settings, key, directory)
    if card is None:
        return SaveResult(RESULT_PROBLEMS, problems=[GONE])
    active = get_active_version(settings.db_path)
    shown = {name: getattr(card, name) for name in EDITABLE}
    typed = {name: str(edits.get(name) or "").strip() or shown[name] for name in EDITABLE}
    edited = [name for name in EDITABLE if typed[name] != shown[name]]
    try:
        rule = AdviceRule.model_validate({
            "rule_id": next_advice_id(active.rulebook.design_advice),
            "source": "accepted suggestion", **typed,
        })  # fmt: skip
    except ValidationError as error:
        # An empty Why or Trade-off (the card had no record text to copy) is named in plain words.
        fields = sorted({str(e["loc"][0]) for e in error.errors() if e["loc"]})
        return SaveResult(RESULT_PROBLEMS, problems=[f"Fill in: {', '.join(fields)}."])
    book = active.rulebook.model_copy(
        update={"design_advice": [*active.rulebook.design_advice, rule]}
    )
    problems = find_rulebook_problems(book)
    if problems:
        return SaveResult(RESULT_PROBLEMS, problems=problems)
    asked, suggest, consumer = key
    note = f"Accepted from suggestion ({asked} -> {suggest}, {consumer}, given {card.given} times)"
    try:
        saved = save_new_version(
            settings.db_path, book, base_version or active.version_number, admin, note
        )
    except StaleSaveError as error:
        return SaveResult(RESULT_STALE, message=str(error))
    except RulebookError as error:
        return SaveResult(RESULT_PROBLEMS, problems=[str(error)])
    detail = {"rule": rule.rule_id, "key": list(key), "edited": edited}
    add_admin_event(ACCEPTED, admin, json.dumps(detail), directory)
    return SaveResult(RESULT_SAVED, version_number=saved.version_number, message=rule.rule_id)
