"""The Admin list file `da_admins.json` (fix G29, Z-1).

AS400 comparison: a small authority list kept next to the database. It is read when someone signs
in, when the senior dropdown opens and when the Users tab draws, never on every click.

Shape: [{"lan_id": "GDAG01", "name": "Gian Dagdag"}]. A bad file gives an empty list, one log line
and an error text for the Users tab. A missing file falls back to DA_ADMIN_IDS (names = LAN IDs).
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from configs.da_config import Settings
from da_logging import get_logger

ADMINS_FILE_NAME = "da_admins.json"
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


def load_admin_list(settings: Settings) -> AdminList:
    path = admins_file_path(settings)
    if not path.exists():
        people = tuple((i.strip().upper(), i.strip().upper()) for i in settings.admin_ids if i)
        return AdminList(people=people)
    try:
        return AdminList(people=_parse(path.read_text(encoding="utf-8")), from_file=True)
    except (ValueError, OSError) as error:
        get_logger("da_admin_list").warning("The Admin list file could not be read: %s", error)
        return AdminList(error=str(error), from_file=True)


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
