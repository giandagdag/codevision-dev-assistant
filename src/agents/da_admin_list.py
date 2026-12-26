"""The Admin list file `da_admins.json` (fix G29, Z-1).

AS400 comparison: a small authority list kept next to the database. Since fix G40 every click of an
Admin asks it, so the file is read again only when its time or size changed.

Shape: [{"lan_id": "GDAG01", "name": "Gian Dagdag"}]. A bad file gives an empty list, one log line
and an error text for the Users tab. A missing file falls back to DA_ADMIN_IDS (names = LAN IDs).
"""

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from configs.da_config import Settings
from da_logging import get_logger

ADMINS_FILE_NAME = "da_admins.json"
SETTLE_NS = 2_000_000_000  # 2 seconds
LAN_ID_PATTERN = re.compile(r"[A-Za-z0-9]{6}")


@dataclass(frozen=True)
class AdminList:
    people: tuple[tuple[str, str], ...] = ()  # (LAN ID in capitals, full name)
    error: str = ""  # set when the file exists but cannot be read
    from_file: bool = False  # False = the file is missing and DA_ADMIN_IDS was used

    @property
    def lan_ids(self) -> tuple[str, ...]:
        return tuple(lan_id for lan_id, _ in self.people)


def is_valid_lan_id(lan_id: str) -> bool:
    return bool(LAN_ID_PATTERN.fullmatch(lan_id or ""))


def admins_file_path(settings: Settings) -> Path:
    return settings.admins_file or settings.db_path.parent / ADMINS_FILE_NAME


# Fix G40 A4: the last answer for each file, with the file's (time, size) when it was read.
_kept: dict[Path, tuple[tuple[int, int] | None, AdminList]] = {}


def load_admin_list(settings: Settings) -> AdminList:
    path = admins_file_path(settings)
    try:
        found = path.stat()
        # A file saved a moment ago can be saved again within the same tick of its clock, and then
        # it would look unchanged. So its answer is not kept yet.
        settled = time.time_ns() - found.st_mtime_ns > SETTLE_NS
        stamp = (found.st_mtime_ns, found.st_size) if settled else None
        kept = _kept.get(path) if stamp else None
        if kept and kept[0] == stamp:
            return kept[1]
        people = _parse(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        _kept.pop(path, None)
        people = tuple((i.strip().upper(), i.strip().upper()) for i in settings.admin_ids if i)
        return AdminList(people=people)
    except ValueError as error:
        return _unreadable(path, stamp, error)
    except OSError as error:  # no stamp: a repaired permission does not change the file's time
        return _unreadable(path, None, error)
    _kept[path] = (stamp, AdminList(people=people, from_file=True))
    return _kept[path][1]


def _unreadable(path: Path, stamp: tuple[int, int] | None, error: Exception) -> AdminList:
    """An empty list with the reason. One log line for each new reason, not one per click."""
    result = AdminList(error=str(error), from_file=True)
    kept = _kept.get(path)
    if kept is None or kept[1] != result:
        get_logger("da_admin_list").warning("The Admin list file could not be read: %s", error)
    _kept[path] = (stamp, result)
    return result


def is_on_admin_list(settings: Settings, lan_id: str) -> bool:
    return (lan_id or "").strip().upper() in load_admin_list(settings).lan_ids


def _parse(text: str) -> tuple[tuple[str, str], ...]:
    data = json.loads(text)  # JSONDecodeError is a ValueError
    if not isinstance(data, list):
        raise ValueError("the file must hold a list of people")
    people: list[tuple[str, str]] = []
    for item in data:
        lan_id = item.get("lan_id") if isinstance(item, dict) else None
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(lan_id, str) or not is_valid_lan_id(lan_id):
            raise ValueError(f"'{lan_id}' is not a LAN ID (6 letters or digits)")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{lan_id} has no name")
        lan_id = lan_id.upper()
        if lan_id in [known for known, _ in people]:
            raise ValueError(f"{lan_id} is listed twice")
        people.append((lan_id, name.strip()))
    return tuple(people)
