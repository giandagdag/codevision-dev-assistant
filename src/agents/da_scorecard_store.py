"""Fix G41 C5, C6 and D6: the saved runs of the AI scorecard, one JSON file for each run in the
`scorecard` folder next to the database.

AS400 picture: a file with one member for each run; the 21st run removes the oldest member."""

import re
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from agents.da_customer_data import customer_data_problem
from agents.da_safe_replace import replace_file
from pydantic_classes.da_scorecard_models import HandMark, ScorecardRun

KEEP = 20
NOTE_LIMIT = 300
CANNOT_READ = "Cannot be read"
_NAME = re.compile(r"run-\d{8}-\d{6}")

# On Windows a file cannot be replaced while another thread reads it, so they take turns.
_guard = threading.Lock()


class ScorecardError(Exception):
    """A plain message for the Admin."""


@dataclass(frozen=True)
class StoredRun:
    run_id: str
    run: ScorecardRun | None  # None: the file is damaged, or of another version of the app

    @property
    def started(self) -> datetime | None:
        """Also for a file that cannot be read: its name says when it was."""
        if self.run is not None:
            return self.run.started
        try:
            return datetime.strptime(self.run_id, "run-%Y%m%d-%H%M%S").replace(tzinfo=UTC)
        except ValueError:
            return None


def run_name(started: datetime) -> str:
    return started.astimezone(UTC).strftime("run-%Y%m%d-%H%M%S")


def save_run(folder: Path, run: ScorecardRun) -> None:
    """Write the run (a new one, or the same one again), and keep only the newest 20."""
    with _guard:
        _write(folder, run)
        for name in _names(folder)[KEEP:]:
            (folder / f"{name}.json").unlink(missing_ok=True)


def list_runs(folder: Path) -> list[StoredRun]:
    """All saved runs, the newest first."""
    with _guard:
        return [StoredRun(name, _read(folder, name)) for name in _names(folder)]


def load_run(folder: Path, run_id: str) -> ScorecardRun:
    # The name comes from the browser, so it must look like a run before it becomes a path.
    if not _NAME.fullmatch(run_id or ""):
        raise ScorecardError("This run does not exist.")
    with _guard:
        run = _read(folder, run_id)
    if run is None:
        raise ScorecardError("This run cannot be read. Its file is missing or damaged.")
    return run


def readable(runs: list[StoredRun]) -> list[ScorecardRun]:
    return [stored.run for stored in runs if stored.run is not None]


def newest_complete(folder: Path) -> ScorecardRun | None:
    """Reads no further than it needs, because the Admin Overview asks this each time it draws."""
    with _guard:
        runs = (_read(folder, name) for name in _names(folder))
        return next((run for run in runs if run is not None and run.status == "complete"), None)


def mark_by_hand(
    folder: Path, run_id: str, number: int, attempt: int, passed: bool, note: str, who: str,
    now: datetime | None = None,
) -> ScorecardRun:  # fmt: skip
    """D6: an Admin says Pass or Not pass for a try that shows "check by hand"."""
    note = " ".join((note or "").split())
    if not note:
        raise ScorecardError("Write a short note first: why is this a pass or not?")
    if len(note) > NOTE_LIMIT:
        raise ScorecardError(f"The note is too long. Use at most {NOTE_LIMIT} characters.")
    if problem := customer_data_problem(note):
        raise ScorecardError(problem)
    run = load_run(folder, run_id)
    if run.status == "running":  # the job would write its own copy over the mark
        raise ScorecardError("This run is still going. Set the result when it has ended.")
    found = next((t for t in run.tries if (t.number, t.attempt) == (number, attempt)), None)
    if found is None or not found.by_hand:
        raise ScorecardError("Only a try with the mark 'check by hand' can be set.")
    when = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    found.hand = HandMark(passed=passed, note=note, who=who, when=when)
    save_run(folder, run)
    return run


def _names(folder: Path) -> list[str]:
    names = [path.stem for path in folder.glob("run-*.json") if _NAME.fullmatch(path.stem)]
    return sorted(names, reverse=True)


def _read(folder: Path, name: str) -> ScorecardRun | None:
    try:
        run = ScorecardRun.model_validate_json((folder / f"{name}.json").read_bytes())
    except (OSError, ValueError):
        return None
    return run if run.run_id == name else None


def _write(folder: Path, run: ScorecardRun) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    side = folder / f"{run.run_id}.new"
    side.write_text(run.model_dump_json(indent=1), encoding="utf-8")
    replace_file(side, folder / f"{run.run_id}.json")  # a crash never leaves half a file
