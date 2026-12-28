"""Fix G41 B4 to B7: the scorecard run as a background job, with the lock, status file and Stop of
the other Admin jobs. Its files are in the `scorecard` folder, so it can run beside an index job.
Fix G42 E1: a full check is the same run, and then 6 of the requests are also built and tested.

AS400 picture: a long batch job with a low run priority. It lets the interactive jobs go first."""

import json
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from agents import da_admin_job as job
from agents import da_ai_lock, da_build_runner, da_models_seen
from agents.da_admin_overview import THINKING_LABEL, _thinking_text
from agents.da_admin_rebuild import _lock_path, _take_lock, running_since
from agents.da_app_version import APP_VERSION
from agents.da_llm_client import get_llm_client
from agents.da_safe_replace import try_again
from agents.da_scorecard_build import run_build_try
from agents.da_scorecard_checks import load_checks
from agents.da_scorecard_person import RunStopped
from agents.da_scorecard_set import load_set
from agents.da_scorecard_space import Space, in_space
from agents.da_scorecard_store import StoredRun, list_runs, run_name, save_run
from agents.da_scorecard_try import MODEL_FIELDS, make_space, run_try, starter_rulebook
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from db_table_functions.da_db import DatabaseBusyError
from db_table_functions.db_tbl_da_rulebook import RulebookError
from pydantic_classes.da_rulebook_models import Rulebook
from pydantic_classes.da_scorecard_models import RowInfo, ScorecardRequest, ScorecardRun

logger = get_logger(__name__)

ATTEMPTS = 3
LOOK_AGAIN_SECONDS = 2
FAILED_CALLS_LIMIT = 3  # connection errors in a row (B6)
ALREADY_RUNNING = "The scorecard is already running"
FAKE_AI = "The app uses the fake AI now, and there is nothing to measure in fixed answers."
SERVER_DEFAULT = "server default"

# The page reads the status file every few seconds while the job writes it. A half-written file
# would look like a job without a sign of life, and its lock would be cleared. So they take turns.
_guard = threading.RLock()
# The tests put a made-up clock and a wait without waiting here.
_now, _sleep = datetime.now, time.sleep


def folder_of(settings: Settings) -> Path:
    return da_models_seen.scorecard_dir(settings.db_path)


@dataclass(frozen=True)
class Readiness:
    """Can a run start? `problem` says why not; `model` is the name the app asks for."""

    problem: str = ""
    model: str = ""
    rulebook: Rulebook | None = None


def readiness(settings: Settings) -> Readiness:
    if settings.llm_provider == "fake":
        return Readiness(FAKE_AI)
    try:
        rulebook = starter_rulebook(settings.db_path)
        # A missing setting would give the same app error 60 times. Better one plain message now.
        client = get_llm_client("generator", settings, rulebook.policy.generator_model)
    except (ConfigError, RulebookError, DatabaseBusyError) as error:
        return Readiness(str(error))
    return Readiness(model=client.model, rulebook=rulebook)


def start_scorecard(
    settings: Settings, who: str, wait: bool = False, full: bool = False
) -> tuple[bool, str]:
    """Start one run in the background: the quick check, or the full one. Returns (started,
    message). `wait` is for tests only."""
    ready = readiness(settings)
    if ready.problem:
        return False, ready.problem
    folder, started, rulebook = folder_of(settings), _now(), ready.rulebook
    with _guard:
        if running_since(started, folder) is not None or not _take_lock(started, folder):
            return False, ALREADY_RUNNING
        try:
            # Here and not in the thread, so a Stop right after the start is never lost.
            job.begin(folder, started, who, job.SCORECARD_MODE, "Manual")
            _close_dead_runs(folder)
            run = _new_run(settings, rulebook, who, full)
            job.set_fields(folder, programs=len(run.to_build))
            save_run(folder, run)
        except Exception:
            _lock_path(folder).unlink(missing_ok=True)
            raise
    args = (settings, rulebook, folder, started, run)
    thread = threading.Thread(target=_work, args=args, name="da-scorecard", daemon=True)
    thread.start()
    if wait:
        thread.join()
    return True, "The scorecard is running."


def stop_scorecard(settings: Settings) -> None:
    job.request_stop(folder_of(settings))


def running_status(settings: Settings) -> dict:
    """The status of the run that is going, for the progress line; empty when none is."""
    folder = folder_of(settings)
    with _guard:
        return job.read_status(folder) if running_since(_now(), folder) else {}


def all_runs(settings: Settings) -> list[StoredRun]:
    """The saved runs, the newest first. A run whose job died is shown as interrupted (B7)."""
    folder = folder_of(settings)
    with _guard:
        if running_since(_now(), folder) is None:
            _close_dead_runs(folder)
    return list_runs(folder)


def recover_interrupted_scorecard(settings: Settings) -> bool:
    """B7: at server start-up no run can really be going, so free the lock and mark the run. The
    results so far stay. True when there was one. A file problem never stops the server start."""
    folder = folder_of(settings)
    try:
        _lock_path(folder).unlink(missing_ok=True)
        return _close_dead_runs(folder)
    except OSError as error:
        logger.warning("The cut-off scorecard was not marked (%s).", type(error).__name__)
        return False


def _close_dead_runs(folder: Path) -> bool:
    """Only for a caller who knows that no job is going."""
    dead = [s.run for s in list_runs(folder) if s.run is not None and s.run.status == "running"]
    for run in dead:
        run.status = "interrupted"
        save_run(folder, run)
    return bool(dead)


def _new_run(settings: Settings, rulebook: Rulebook, who: str, full: bool) -> ScorecardRun:
    test_set, started = load_set(), _now().astimezone(UTC)
    checks = load_checks() if full else None
    names = {
        name.replace("_", " ").capitalize(): getattr(rulebook.policy, name) or SERVER_DEFAULT
        for name in MODEL_FIELDS
    }
    return ScorecardRun(
        run_id=run_name(started), started=started, who=who, set_number=test_set.set_number,
        app_version=APP_VERSION, attempts=ATTEMPTS,
        rows=[RowInfo(number=r.number, type=r.type, name=r.name) for r in test_set.requests],
        ai_settings=names | {THINKING_LABEL: _thinking_text(settings)},
        to_build=[program.number for program in checks.programs] if checks else [],
        checks_number=checks.checks_number if checks else None,
    )  # fmt: skip


def _work(
    settings: Settings, rulebook: Rulebook, folder: Path, started: datetime, run: ScorecardRun
) -> None:
    try:
        # Fix G48: Windows may refuse to delete this folder. That says nothing about the results.
        with TemporaryDirectory(prefix="da_scorecard_run_", ignore_cleanup_errors=True) as temp:
            space = make_space(Path(temp) / "own", folder, lambda: _beat(folder, run))
            with in_space(space):
                run.status = _all_work(settings, rulebook, folder, started, run, space)
    except Exception:  # noqa: BLE001  a thread must never die without a log line
        logger.exception("The scorecard run stopped on an error.")
        run.status = "error"
    try:
        run.ended = _now().astimezone(UTC)
        save_run(folder, run)
    except OSError:  # without a last save the run shows as interrupted
        logger.exception("The end of the scorecard run was not saved.")
    finally:
        with _guard:
            if _is_mine(folder, started, if_refused=False):  # never delete the lock of another run
                try:
                    job.clear_stop(folder)
                except OSError as error:  # the next start deletes it
                    logger.warning("The Stop file was not deleted (%s).", type(error).__name__)
                try:
                    try_again(lambda: _lock_path(folder).unlink(missing_ok=True))
                except OSError as error:  # a new run can start after 30 minutes, or a restart
                    logger.warning("The scorecard lock stays (%s).", type(error).__name__)


def _work_list(run: ScorecardRun) -> list[tuple[int, ScorecardRequest]]:
    """(attempt, request) for each try, and then (0, request) for each program to build. All
    requests once, then all again: a run that is stopped early has seen every kind, and a slow hour
    of the server hits them all alike."""
    items = load_set().requests
    tries = [(attempt, item) for attempt in range(1, run.attempts + 1) for item in items]
    return tries + [(0, item) for item in items if item.number in run.to_build]


def _all_work(
    settings: Settings, rulebook: Rulebook, folder: Path, started: datetime, run: ScorecardRun,
    space: Space,
) -> str:  # fmt: skip
    """Every try and every build, saved after each one. Returns how the run ended."""
    def stop() -> bool:
        return job.stop_requested(folder)

    def waiting(on: bool) -> None:
        """A build waits for a free slot: show the pause line, which is also a sign of life."""
        _beat(folder, run, paused=on)

    for attempt, item in _work_list(run):
        _let_developers_go_first(folder, run, stop)
        if stop():
            return "stopped"
        # After a long sleep of the computer the lock may have been cleared as dead.
        if not _is_mine(folder, started):
            return "interrupted"
        words = f"number {item.number}, {item.name}"
        words += f" (try {attempt} of {run.attempts})" if attempt else ""
        _beat(folder, run, item=words, paused=False)
        try:
            if attempt:
                run.tries.append(run_try(space, settings, rulebook, item, attempt, stop))
            else:
                run.builds.append(run_build_try(space, settings, rulebook, item, stop, waiting))
        except RunStopped:
            return "stopped"
        run.models.update(space.counts.models)
        _save(folder, run)
        _beat(folder, run)
        if space.failed_in_a_row >= FAILED_CALLS_LIMIT:
            return "unreachable"
    return "complete"


def _save(folder: Path, run: ScorecardRun) -> None:
    """Fix G48: one save that fails never ends the run. The next one writes all results again."""
    try:
        save_run(folder, run)
    except OSError as error:
        logger.warning(
            "The scorecard was not saved after %s tries (%s). The run goes on.",
            len(run.tries), type(error).__name__,
        )  # fmt: skip


def _let_developers_go_first(folder: Path, run: ScorecardRun, stop) -> None:
    """B5: wait while a developer's request or build uses the AI. Each look is a sign of life."""
    began = None
    while (da_ai_lock.any_busy() or da_build_runner.anything_going()) and not stop():
        began = began or _now()
        _beat(folder, run, paused=True)
        _sleep(LOOK_AGAIN_SECONDS)
    if began is not None:
        try:
            with _guard:
                job.shift_clock(folder, _now() - began)
        except OSError as error:  # then only "time left" is wrong
            logger.warning("The scorecard clock was not moved (%s).", type(error).__name__)


def _beat(folder: Path, run: ScorecardRun, **fields) -> None:
    """A sign of life with the counters: of the tries, and after those of the programs. A problem
    with the file never stops a try."""
    done, size, step = len(run.tries), run.size, 1
    if run.full and done == size:
        done, size, step = len(run.builds), len(run.to_build), job.BUILDING_STEP
    try:
        with _guard:
            if fields:
                job.set_fields(folder, **fields)
            job.progress(folder, done, size, step=step, now=_now())
    except OSError as error:
        logger.warning("The scorecard status was not saved (%s).", type(error).__name__)


def _is_mine(folder: Path, started: datetime, if_refused: bool = True) -> bool:
    """Is the lock still the one of this run? `if_refused` is the answer when Windows keeps
    refusing to read it: a lock that is there says nothing against this run (Fix G48)."""
    try:
        lock = json.loads(try_again(lambda: _lock_path(folder).read_text(encoding="utf-8")))
    except PermissionError as error:
        logger.warning("The scorecard lock could not be read (%s).", type(error).__name__)
        return if_refused
    except (OSError, ValueError):
        return False
    return lock.get("started") == started.isoformat(timespec="seconds")
