"""Quick undo of one rule change (Upgrade H, Part 5: U1 to U3). Plain code, no AI.

AS400 picture: backing out one PTF instead of restoring the whole library. The change of one
version is split into items (a rule, a brand constant, a setting). Undo takes the ACTIVE rulebook,
puts only that item back as it was before the version, and saves it as a new version. Nothing is
deleted (the versions table stays append-only) and no program is touched (U4).
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from agents.da_admin_audit import add_admin_event
from agents.da_admin_diff import CATALOG_ORDER_PATH, _item_key, diff_rulebooks, plain_path
from db_table_functions.db_tbl_da_rulebook import (
    RulebookError,
    get_active_version,
    list_versions,
    save_new_version,
)
from pydantic_classes.da_rulebook_models import Rulebook

KIND_UNDONE, KIND_REFUSED = "undone", "refused"
CHANGED_AGAIN = "This item changed again in v{k}. Undo the change in v{k} instead."
NOT_FOUND = "That version or item does not exist."
MISSING = object()  # "the item is not there" (a real value can be anything, even None)

# shortcut: an item key that itself contains "]." or "][" is cut early; rule IDs, constant names
# and library names never do. Upgrade if a list item key can hold brackets.
_ITEM = re.compile(r"^([^\[]+)\[(.*?)\](?=\.|\[|$)")


@dataclass(frozen=True)
class UndoResult:
    kind: str
    message: str = ""
    version_number: int | None = None


def item_of(path: str) -> tuple[str, str | None]:
    """"rules[CV-UI-001].why" -> ("rules", "CV-UI-001"); "charter.purpose" -> itself, no key."""
    found = _ITEM.match(path)
    return (found.group(1), found.group(2)) if found else (path, None)


def item_id(head: str, key: str | None) -> str:
    return head if key is None else f"{head}[{key}]"


def _state(dump: dict, head: str, key: str | None) -> Any:
    """The item's value in a rulebook dump, or MISSING."""
    node: Any = dump
    try:
        for part in head.split("."):
            node = node[part]
    except (KeyError, TypeError):
        return MISSING
    if key is None:
        return node
    index = _find(node, key)
    return MISSING if index is None else node[index]


def _find(items: list, key: str) -> int | None:
    for index, item in enumerate(items):
        if _item_key(item, index) == key:
            return index
    return None


def _put(dump: dict, head: str, key: str | None, value: Any) -> None:
    """Put the item back (or take it out when `value` is MISSING) inside a rulebook dump."""
    *parents, leaf = head.split(".")
    node = dump
    for part in parents:
        node = node[part]
    if key is None:
        if value is MISSING:
            node.pop(leaf, None)
        else:
            node[leaf] = value
        return
    items = node[leaf]
    index = _find(items, key)
    if value is MISSING:
        if index is not None:
            del items[index]
    elif index is None:
        items.append(value)
    else:
        items[index] = value


def _versions(db_path: Path) -> dict[int, Rulebook]:
    return {v.version_number: v.rulebook for v in list_versions(db_path)}


def changed_items(db_path: Path, number: int) -> list[dict]:
    """U1: the items version `number` changed against the version before it, in the order found.
    Each: item (id), label (plain words), what ("added", "deleted" or "changed")."""
    books = _versions(db_path)
    if number not in books or number - 1 not in books:
        return []
    old, new = books[number - 1].model_dump(mode="json"), books[number].model_dump(mode="json")
    found: dict[str, dict] = {}
    for path in diff_rulebooks(books[number - 1], books[number]).paths:
        if path == CATALOG_ORDER_PATH:
            continue  # the catalog order has no single item to put back
        head, key = item_of(path)
        before, after = _state(old, head, key), _state(new, head, key)
        what = "added" if before is MISSING else "deleted" if after is MISSING else "changed"
        name = item_id(head, key)
        found.setdefault(name, {"item": name, "label": plain_path(name), "what": what})
    return list(found.values())


def undo_item(
    db_path: Path, number: int, item: str, user: str, audit_dir: Path | None = None
) -> UndoResult:
    """U2: save the active rulebook with only `item` put back as before v<number> (U3 refuses when
    the item changed again). Never raises for an Admin mistake."""
    books = _versions(db_path)
    active = get_active_version(db_path)
    head, key = item_of(item)
    if number - 1 not in books or number not in books or active is None:
        return UndoResult(KIND_REFUSED, NOT_FOUND)
    dumps = {n: book.model_dump(mode="json") for n, book in books.items()}
    after_change = _state(dumps[number], head, key)
    if not _same(_state(dumps[active.version_number], head, key), after_change):
        first = next(  # the active version differs, so at least the active version qualifies
            k for k in sorted(dumps)
            if k > number and not _same(_state(dumps[k], head, key), after_change)
        )
        return UndoResult(KIND_REFUSED, CHANGED_AGAIN.format(k=first))
    rebuilt = dumps[active.version_number]
    _put(rebuilt, head, key, _state(dumps[number - 1], head, key))
    label = plain_path(item)
    note = f"Undo {label} from v{number}"
    try:
        saved = save_new_version(
            db_path, Rulebook.model_validate(rebuilt), active.version_number, user, note
        )
    except (RulebookError, ValidationError) as error:
        return UndoResult(KIND_REFUSED, str(error))
    add_admin_event(
        "rule_undone", user, f"{label} from v{number}, saved as v{saved.version_number}",
        directory=audit_dir,
    )
    return UndoResult(KIND_UNDONE, version_number=saved.version_number)


def _same(left: Any, right: Any) -> bool:
    return (left is MISSING) == (right is MISSING) and (left is MISSING or left == right)
