"""How each program was placed in a capability (Fix G11 H1). Plain code, no AI, no new table.

AS400 picture: the "last changed by" columns of a file: who put this line here, and when. The answer
comes from the active rulebook's patterns and the tag file; nothing is stored just for it.
"""

from datetime import datetime
from fnmatch import fnmatchcase

from agents.da_admin_scheduler import sgt

FOLDER_PATTERN = "Folder pattern (Admin)"
AI_TAG = "AI tag, confirmed by Admin"
CODE_LINKS = "Code links, confirmed by Admin"
FIND_RELATED = "Find related, confirmed by Admin"
ADDED_BY_ADMIN = "Added by Admin"
WAITING = "Suggested, waiting for Admin"
NOT_PLACED = "Not placed yet"

# tag entry source -> (confirmed words, short name for the level 1 line and the waiting card)
_CONFIRMED = {"": AI_TAG, "links": CODE_LINKS, "find": FIND_RELATED}
SOURCE_NAMES = {"": "AI tag", "links": "code links", "find": "Find related"}


def _confirmed_date(entry: dict) -> str:
    """"27 Nov" in Singapore time; an old entry with no date gives an empty string."""
    try:
        moment = sgt(datetime.fromisoformat(str(entry.get("decided_at", ""))))
        return moment.strftime("%d %b").lstrip("0")
    except ValueError:
        return ""


def placed_by(path: str, capabilities: list, tags: dict) -> dict:
    """{"how": one of the seven words, "date": text or ""}. `capabilities` are the rulebook
    capabilities; `tags` is the tag file's "modules" dict.

    Order: an approved card first (it also added an exact pattern), then a wildcard pattern, then an
    exact pattern with no card, then an open card, else not placed."""
    entry = tags.get(path)
    entry = entry if isinstance(entry, dict) else {}
    source = str(entry.get("source", ""))
    if entry.get("state") == "approved":
        return {"how": _CONFIRMED.get(source, AI_TAG), "date": _confirmed_date(entry)}
    low = path.lower()
    patterns = [p for c in capabilities for p in c.path_patterns if fnmatchcase(low, p.lower())]
    if any(any(ch in p for ch in "*?[") for p in patterns):
        return {"how": FOLDER_PATTERN, "date": ""}
    if patterns:
        return {"how": ADDED_BY_ADMIN, "date": ""}
    if entry.get("state") in ("proposed", "unreadable"):
        return {"how": f"{WAITING} ({SOURCE_NAMES.get(source, SOURCE_NAMES[''])})", "date": ""}
    return {"how": NOT_PLACED, "date": ""}


def placed_text(info: dict) -> str:
    """One line for the screen: "AI tag, confirmed by Admin, 27 Nov"."""
    return f"{info['how']}, {info['date']}" if info["date"] else info["how"]


def placed_counts(paths: list[str], capabilities: list, tags: dict) -> str:
    """Level 1 line (H3): "Placed: 4 by folder pattern, 3 AI tag, 2 code links, 1 Find related"."""
    short = {FOLDER_PATTERN: "folder pattern", AI_TAG: "AI tag", CODE_LINKS: "code links",
             FIND_RELATED: "Find related", ADDED_BY_ADMIN: "added by Admin"}
    counts: dict[str, int] = {}
    for path in paths:
        name = short.get(placed_by(path, capabilities, tags)["how"])
        if name:
            counts[name] = counts.get(name, 0) + 1
    return "Placed: " + ", ".join(f"{n} {name}" for name, n in counts.items()) if counts else ""
