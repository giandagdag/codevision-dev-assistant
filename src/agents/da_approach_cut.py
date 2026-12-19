"""Cut over-long text in the Generator's reply before it is checked (Fix G7, L1, L2).

Length is formatting, not a rule: a good plan is never thrown away because a sentence is a few
characters too long. Each over-long field is cut at a word with "…", and the uncut text (up to
1,000 characters) is kept in `full_text` so the screen can show it on hover. Count limits
(files, design choices, libraries) are rules and stay checks.
"""

from pydantic_classes.da_approach_models import (
    OPTION_LIMIT,
    REUSE_COUNT_LIMIT,
    SUMMARY_LIMIT,
    TEXT_LIMIT,
)
from pydantic_classes.da_approach_text import (
    FULL_TEXT_LIMIT,
    LABEL_LIMIT,
    cut_text,
    make_label,
    unique_labels,
)


def _cut_field(holder: dict, key: str, limit: int, store: dict, store_key: str) -> None:
    """Cut holder[key] when it is a string over `limit`; keep the uncut text in `store`."""
    value = holder.get(key)
    if not isinstance(value, str):
        return
    value = holder[key] = value.strip()  # outer spaces never count toward the limit
    if len(value) > limit:
        store[store_key] = value[:FULL_TEXT_LIMIT]
        holder[key] = cut_text(value, limit)


def _each(data: dict, key: str):
    """The dict items of a list field (anything else is left for the shape check to refuse)."""
    items = data.get(key)
    return enumerate(items) if isinstance(items, list) else ()


def _cut_option_list(choice: dict) -> None:
    """Options may be plain strings or {"label", "detail"}. The result: `options` are the full
    texts and `labels` the short button texts."""
    options = choice.get("options")
    if not isinstance(options, list) or not all(isinstance(o, str | dict) for o in options):
        return
    store = choice["full_text"]
    details, labels = [], []
    for number, option in enumerate(options, start=1):
        label = option.get("label") if isinstance(option, dict) else None
        detail = option.get("detail") if isinstance(option, dict) else option
        if not isinstance(detail, str) or not detail.strip():
            detail = label  # a label alone is the whole text
        if not isinstance(detail, str):
            return  # not usable: the shape check says so
        holder = {"detail": detail}
        _cut_field(holder, "detail", OPTION_LIMIT, store, f"option_{number}")
        details.append(holder["detail"])
        labels.append(
            cut_text(label, LABEL_LIMIT)
            if isinstance(label, str) and label.strip()
            else make_label(holder["detail"])
        )
    choice["options"] = details
    choice["labels"] = unique_labels(labels)


_REPEAT_KEYS = {  # list -> what makes two items the same (G19 L2)
    "files": ("path", "action"),
    "needs_people": ("path",),
    "reuse_decisions": ("hit_id", "decision"),
}


def _drop_repeats(data: dict) -> None:
    """G19 L2: drop exact repeats (first wins, order kept). A repeat never means anything. It runs
    before the text is cut, so the full_text keys (purpose_N) still match the final positions."""
    for key, names in _REPEAT_KEYS.items():
        items = data.get(key)
        if not isinstance(items, list):
            continue
        seen, kept = set(), []
        for item in items:
            ident = None
            if isinstance(item, dict):
                ident = repr(tuple(item.get(name) for name in names))
            if ident is not None and ident in seen:
                continue
            seen.add(ident)
            kept.append(item)
        data[key] = kept
    libraries = data.get("libraries")
    if isinstance(libraries, list):
        seen, kept = set(), []
        for name in libraries:
            ident = name.casefold() if isinstance(name, str) else None
            if ident is not None and ident in seen:
                continue
            seen.add(ident)
            kept.append(name)
        data["libraries"] = kept


def _clean_reuses(data: dict) -> None:
    """G19 L1: per file keep whole numbers only, no repeats, at most REUSE_COUNT_LIMIT. The numbers
    cut for the cap go to data["reuses_trimmed"] (file path -> numbers) for the audit. Numbers
    that Discover did not find are kept: the app check names them (L4). `data["files"]` is
    already a copy."""
    trimmed: dict[str, list[int]] = {}
    files = data.get("files")
    for item in files if isinstance(files, list) else ():
        if not isinstance(item, dict) or not isinstance(item.get("reuses"), list):
            continue
        whole: list[int] = []
        for value in item["reuses"]:
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            if isinstance(value, int) and not isinstance(value, bool) and value not in whole:
                whole.append(value)
        item["reuses"] = whole[:REUSE_COUNT_LIMIT]
        if len(whole) > REUSE_COUNT_LIMIT:
            trimmed.setdefault(str(item.get("path", "")), []).extend(whole[REUSE_COUNT_LIMIT:])
    data["reuses_trimmed"] = trimmed


def trimmed_audit(plan) -> dict:
    """The audit details for a plan whose reuses were trimmed: {} when nothing was."""
    return {"reuses_trimmed": plan.reuses_trimmed} if plan.reuses_trimmed else {}


def cut_reply(data):
    """The reply data with over-long text cut. Anything that is not the expected shape is
    returned untouched for the shape check. The AI cannot set the app's own fields."""
    if not isinstance(data, dict):
        return data
    data = dict(data)
    data["full_text"] = full = {}
    data.pop("labels", None)
    data.pop("reuses_trimmed", None)
    _drop_repeats(data)
    _cut_field(data, "summary", SUMMARY_LIMIT, full, "summary")
    for key, field, prefix in (
        ("files", "purpose", "purpose"),
        ("needs_people", "reason", "need_reason"),
        ("reuse_decisions", "reason", "reuse_reason"),
    ):
        data[key] = _copy_items(data, key)
        for number, item in _each(data, key):
            if isinstance(item, dict):
                _cut_field(item, field, TEXT_LIMIT, full, f"{prefix}_{number}")
                if key == "files":  # Upgrade I: the planner's one line why, cut like purpose
                    _cut_field(
                        item, "component_reason", TEXT_LIMIT, full, f"component_reason_{number}"
                    )
    _clean_reuses(data)
    data["design_choices"] = _copy_items(data, "design_choices")
    for _number, choice in _each(data, "design_choices"):
        if not isinstance(choice, dict):
            continue
        choice.pop("labels", None)
        choice["full_text"] = {}
        _cut_field(choice, "question", TEXT_LIMIT, choice["full_text"], "question")
        _cut_field(choice, "impact", TEXT_LIMIT, choice["full_text"], "impact")
        _cut_option_list(choice)
    return data


def _copy_items(data: dict, key: str):
    """A copy of a list of dicts, so the caller's reply data is never changed in place."""
    items = data.get(key, [])
    if not isinstance(items, list):
        return items
    return [dict(item) if isinstance(item, dict) else item for item in items]


def was_cut(reply) -> bool:
    """True when the app cut some text of this reply (the retry note then asks for shorter)."""
    return bool(reply.full_text) or any(choice.full_text for choice in reply.design_choices)
