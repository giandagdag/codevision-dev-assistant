"""Fix G41 C5 and C7: the model name the AI server reported last, for each role.

The same name in our settings can point to another model from one day to the next. So the app keeps
what the server itself says, in a small file in the `scorecard` folder next to the database. The
fake AI never comes here. A problem with the file is a warning and never stops an AI call."""

import json
import threading
from dataclasses import dataclass
from pathlib import Path

from agents.da_scorecard_space import current_space
from da_logging import get_logger

logger = get_logger(__name__)

FOLDER_NAME = "scorecard"
FILE_NAME = "da_models_seen.json"
FOR_CODE = " for code"  # a call that writes code can use another model than the conversation

_guard = threading.Lock()


def scorecard_dir(db_path: Path) -> Path:
    return Path(db_path).parent / FOLDER_NAME


def models_seen(folder: Path) -> dict[str, str]:
    """Role to reported model name. A missing or damaged file is an empty dict."""
    with _guard:
        return _read(folder)


def _read(folder: Path) -> dict[str, str]:
    try:
        seen = json.loads((folder / FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in seen.items()} if isinstance(seen, dict) else {}


def remember(folder: Path, role: str, model: str) -> None:
    try:
        with _guard:
            seen = _read(folder)
            if not model or seen.get(role) == model:
                return
            folder.mkdir(parents=True, exist_ok=True)
            text = json.dumps(seen | {role: model}, indent=1)
            (folder / FILE_NAME).write_text(text, encoding="utf-8")
    except OSError as error:
        logger.warning("The model name was not saved (%s). Carrying on.", type(error).__name__)


@dataclass(frozen=True)
class CallWatch:
    """What a real AI client tells about each call (see `_watched` in da_llm_client.py)."""

    role: str
    db_path: Path | None

    def before(self) -> None:
        space = current_space()
        if space is not None:
            space.beat()

    def answered(self, reply) -> None:
        model = reply.reported or reply.model
        space = current_space()
        if space is not None:
            space.failed_in_a_row = 0
            space.counts.calls += 1
            space.counts.cut += bool(reply.cut)
            space.counts.add_tokens(reply.usage)
            space.counts.models[self.role] = model
            space.beat()
            remember(space.scorecard_dir, self.role, model)  # never the temporary database's folder
        elif self.db_path is not None:
            remember(scorecard_dir(self.db_path), self.role, model)

    def failed(self, reached: bool) -> None:
        """`reached`: the server did answer, but without text or with "too large"."""
        space = current_space()
        if space is None:
            return
        space.counts.calls += 1
        space.counts.unusable += reached
        space.failed_in_a_row = 0 if reached else space.failed_in_a_row + 1
        space.beat()
