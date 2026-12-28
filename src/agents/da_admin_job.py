"""Index job status and Stop (fix 11-3, D-G; AH-7). Plain code, no AI.

AS400 picture: the job's status record (like WRKACTJOB) is a small JSON file next to the index. The
page can be closed and reopened, or another server process can look: both read the same file.
Stop is a second small file ("a request to end the job"), checked between pieces.
Nothing here holds code text.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

from agents.da_admin_index import index_dir
from agents.da_safe_replace import try_again

STATUS_NAME = "da_index_job.json"
STOP_NAME = "da_index_job.stop"
STALE_AFTER = timedelta(minutes=30)  # a live job writes a heartbeat before and after every item
SHOW_TIME_LEFT_AFTER = 20  # items; the speed is only believable after a few
STEP_LABELS = {1: "reading the code", 2: "reading code links", 3: "tagging programs"}
STEP_NOUNS = {1: "pieces", 2: "files", 3: "programs"}
TOTAL_STEPS = 3


def _path(directory: Path | None, name: str) -> Path:
    return (directory or index_dir()) / name


def read_status(directory: Path | None = None) -> dict:
    """The newest job status, or an empty dict. A damaged file is treated as no status."""
    path = _path(directory, STATUS_NAME)
    try:
        status = json.loads(try_again(lambda: path.read_text(encoding="utf-8")))
    except OSError, ValueError:
        return {}
    return status if isinstance(status, dict) else {}


def _write(directory: Path | None, status: dict) -> None:
    path = _path(directory, STATUS_NAME)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status, indent=1), encoding="utf-8")


def _stamp(now: datetime | None) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def begin(
    directory: Path | None, started: datetime, who: str, mode: str, trigger: str, build: int = 0
) -> None:
    clear_stop(directory)
    _write(directory, {
        "started": _stamp(started), "started_by": who, "mode": mode, "trigger": trigger,
        "build": build,
        "step": 1, "done": 0, "total": 0, "step_started": _stamp(started),
        "updated": _stamp(None), "error": "",
    })


def progress(
    directory: Path | None, done: int, total: int, step: int = 1, now: datetime | None = None,
    stage: str = "",
) -> None:
    """Heartbeat plus the counters. A new step restarts the clock used for "time left".
    `stage` (Fix G14 I4, the report job: "exact" or "ai") is kept as given; `slowest` is the longest
    gap in seconds between two writes inside one stage (the stale-job check, I5, reads it)."""
    status = read_status(directory)
    if not status:
        return
    if status.get("step") != step:
        status["step_started"] = _stamp(now)
    if stage:
        if status.get("stage") == stage:
            gap = (now or datetime.now()) - datetime.fromisoformat(status["updated"])
            status["slowest"] = max(status.get("slowest", 0), int(gap.total_seconds()))
        else:
            status["slowest"] = 0
        status["stage"] = stage
    status.update(step=step, done=done, total=total, updated=_stamp(now))
    _write(directory, status)


def fail(directory: Path | None, message: str) -> None:
    status = read_status(directory)
    status.update(error=message, updated=_stamp(None))
    _write(directory, status)


def set_end_line(directory: Path | None, text: str) -> None:
    """Fix G5 N4: the sentence a finished job leaves behind ("Re-check done: ...")."""
    status = read_status(directory)
    status["end_line"] = text
    _write(directory, status)


def set_fields(directory: Path | None, **fields) -> None:
    """Fix G41: what only the AI scorecard shows (`item`: the request it is on, `paused`,
    and from Fix G42 `programs`: how many programs it builds after the tries)."""
    status = read_status(directory)
    if status:  # Fix G48: a status without its start time makes a live run look dead
        _write(directory, status | fields)


def shift_clock(directory: Path | None, pause: timedelta) -> None:
    """Fix G41 B5: leave a pause out of the measured speed, so it does not change "time left"."""
    status = read_status(directory)
    if status.get("step_started"):
        moved = datetime.fromisoformat(status["step_started"]) + pause
        _write(directory, status | {"step_started": _stamp(moved)})


def last_heartbeat(directory: Path | None, started: datetime) -> datetime:
    """When the job last showed life. Falls back to its start when there is no status file."""
    status = read_status(directory)
    try:
        if status.get("started") == _stamp(started):  # only this job's own status counts
            return max(started, datetime.fromisoformat(status["updated"]))
    except KeyError, ValueError:
        pass
    return started


def request_stop(directory: Path | None = None) -> None:
    path = _path(directory, STOP_NAME)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("stop", encoding="utf-8")


def stop_requested(directory: Path | None = None) -> bool:
    return _path(directory, STOP_NAME).exists()


def clear_stop(directory: Path | None = None) -> None:
    _path(directory, STOP_NAME).unlink(missing_ok=True)


def percent(status: dict) -> int:
    total = int(status.get("total") or 0)
    return min(100, int(status.get("done", 0) * 100 / total)) if total else 0


def time_left(status: dict, now: datetime | None = None) -> timedelta | None:
    """Estimate from the measured speed of the current step; None until 20 items are done."""
    done, total = int(status.get("done") or 0), int(status.get("total") or 0)
    if done < SHOW_TIME_LEFT_AFTER or total <= done:
        return None
    elapsed = (now or datetime.now()) - datetime.fromisoformat(status["step_started"])
    return elapsed / done * (total - done)


def _duration_text(span: timedelta) -> str:
    minutes = max(1, round(span.total_seconds() / 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


BAR_STEP_NAMES = {1: "Reading code", 2: "Linking code", 3: "Tagging programs"}


def set_step_name(directory: Path | None, name: str, step: int) -> None:
    """Fix G6: a job with its own step names (Suggest capabilities) says which one is running."""
    status = read_status(directory)
    status.update(step=step, step_name=name, done=0, total=0, updated=_stamp(None))
    _write(directory, status)


def step_title(status: dict) -> str:
    """Fix G5 N2: the bar's heading. A re-check is step 3 work under its own name."""
    if status.get("mode") == "suggest":
        return str(status.get("step_name", ""))
    if status.get("mode") == "impact":
        return "Checking rule impact"
    if status.get("mode") == "arch":
        return "Architecture report"
    if status.get("mode") == "recheck":
        return "Re-checking programs"
    if status.get("mode") == SCORECARD_MODE:
        return "AI scorecard"
    return BAR_STEP_NAMES.get(int(status.get("step") or 1), "")


SCORECARD_MODE = "scorecard"
BUILDING_STEP = 2  # Fix G42: the tries are done, and the programs are being built
PAUSED = "Paused: a developer is using the AI"


def _scorecard_line(status: dict, now: datetime | None) -> str:
    """Fix G41 D3: "12 of 60 done. Now: number 13, Make the parser better (try 1 of 3)", and after
    20 also "About 40 min left". Fix G42: a full check adds ", then 6 programs to build", and later
    says "2 of 6 programs built. Now: number 6, ..."."""
    unit = "programs built" if status.get("step") == BUILDING_STEP else "done"
    done = f"{status.get('done', 0)} of {status.get('total', 0)} {unit}"
    if status.get("paused"):
        return f"{PAUSED}. {done}"
    line = f"{done}. Now: {status['item']}" if status.get("item") else done
    left = time_left(status, now)  # never for the programs: 6 are too few to measure a speed
    if left is None:
        return line
    then = f", then {status['programs']} programs to build" if status.get("programs") else ""
    return f"{line}. About {_duration_text(left)} left{then}"


STAGE_WORDS = {"exact": "exact scan", "ai": "AI check"}


def _impact_line(status: dict, now: datetime | None) -> str:
    """Fix G14 I4: "Checking rule impact: exact scan, 120 of 480 modules", then "AI check, 3 of 25
    modules (about 6 min left)" (average of the AI calls done so far). A status written before G14
    has no stage and keeps the old line."""
    done, total = int(status.get("done") or 0), int(status.get("total") or 0)
    stage = STAGE_WORDS.get(status.get("stage", ""), "")
    line = f"Checking rule impact: {stage + ', ' if stage else ''}{done:,} of {total:,} modules"
    if status.get("stage") == "ai" and 0 < done < total:
        elapsed = (now or datetime.now()) - datetime.fromisoformat(status["step_started"])
        line += f" (about {_duration_text(elapsed / done * (total - done))} left)"
    return line


STALL_MINIMUM = timedelta(minutes=5)


def stalled_minutes(status: dict, now: datetime | None = None) -> int | None:
    """Fix G14 I5: whole minutes without a write when a report job looks dead, else None. Limit:
    5 min; in the AI stage 3 times the slowest call so far, at least 5 min. The caller must know
    the job is meant to be running (a finished job also leaves an old `updated` behind)."""
    if status.get("mode") != "impact" or not status.get("updated"):
        return None
    limit = STALL_MINIMUM
    if status.get("stage") == "ai":
        limit = max(limit, timedelta(seconds=3 * int(status.get("slowest") or 0)))
    try:
        silent = (now or datetime.now()) - datetime.fromisoformat(status["updated"])
    except ValueError:
        return None
    return int(silent.total_seconds() // 60) if silent >= limit else None


def stalled_line(status: dict, now: datetime | None = None) -> str:
    """"Failed: no progress for 7 minutes (last: exact scan, 120 of 480 modules)", or ""."""
    minutes = stalled_minutes(status, now)
    if minutes is None:
        return ""
    stage = STAGE_WORDS.get(status.get("stage", ""), "")
    done, total = int(status.get("done") or 0), int(status.get("total") or 0)
    last = f"{stage + ', ' if stage else ''}{done:,} of {total:,} modules"
    return f"Failed: no progress for {minutes} minute{'s' if minutes != 1 else ''} (last: {last})"


def progress_line(status: dict, now: datetime | None = None) -> str:
    """"Build 7. Step 1 of 3: reading the code, 340 of 1,200 pieces (28%)" plus "About 2 h left"."""
    step = int(status.get("step") or 1)
    if status.get("mode") == "impact":  # P1: "Checking rule impact: 120 of 480 modules"
        return _impact_line(status, now)
    if status.get("mode") == SCORECARD_MODE:
        return _scorecard_line(status, now)
    if status.get("mode") == "arch":  # Upgrade I A4
        done, total = int(status.get("done") or 0), int(status.get("total") or 0)
        return f"Architecture report: {done:,} of {total:,} modules"
    if status.get("mode") == "suggest":
        return f"Step {step} of 3: {str(status.get('step_name', '')).lower()}"
    build = f"Build {status['build']}. " if status.get("build") else ""
    line = (
        f"{build}Step {step} of {TOTAL_STEPS}: {STEP_LABELS.get(step, '')}, "
        f"{status.get('done', 0):,} of {status.get('total', 0):,} {STEP_NOUNS.get(step, '')} "
        f"({percent(status)}%)"
    )
    left = time_left(status, now)
    return line if left is None else f"{line}. About {_duration_text(left)} left"
