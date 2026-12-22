"""Upgrade I A2 to A4: the architecture report as a background job, saved runs, and its PDF.

AS400 picture: a batch job that reads the source members and writes a report to a spool file. It
shares the index job's lock and status record ("mode": "arch"), so the job panel, Stop and "one job
at a time" work as for every other Admin job. Report only: nothing is blocked. No AI. The saved run
holds file names, line numbers and component names, never code text.
"""

import json
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path

from agents import da_admin_job as job
from agents.da_admin_index import index_dir
from agents.da_admin_modules import modules_by_capability
from agents.da_admin_rebuild import _lock_path, _take_lock, running_since, source_folder
from agents.da_admin_scheduler import sgt
from agents.da_arch_scan import scan_breaks
from agents.da_pdf_writer import PdfReport
from agents.da_rule_impact import read_modules
from configs.da_config import Settings
from da_logging import get_logger
from db_table_functions.db_tbl_da_rulebook import get_active_version

logger = get_logger(__name__)

RUNS_DIR = "da_arch_reports"
RUN_PREFIX = "run-"
NO_RULES = "No architecture rules are set yet. Add layers and components on the charter tab."
FAILED_LINE = "The architecture report failed. Run it again."
REPORT_TITLE = "Architecture report"
NO_PDF = "No architecture report has been run yet."


def runs_dir(db_path: Path) -> Path:
    return Path(db_path).parent / RUNS_DIR


def saved_runs(db_path: Path) -> list[dict]:
    """Every saved run, oldest first. A damaged file is skipped."""
    runs = []
    for file in sorted(runs_dir(db_path).glob(f"{RUN_PREFIX}*.json")):
        try:
            run = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(run, dict):
            runs.append(run)
    return runs


def latest_run(db_path: Path) -> dict:
    runs = saved_runs(db_path)
    return runs[-1] if runs else {}


def make_report(files: dict[str, str], version, ran_at: str, previous: dict | None = None) -> dict:
    """The report of one run. `version` is the charter version whose rules were used (A3)."""
    rules = version.rulebook.charter.arch_rules
    paths = list(files)
    by_capability = modules_by_capability(version.rulebook.policy.capabilities, paths)
    scan = scan_breaks(files, rules, by_capability)
    pairs = Counter(f"{b.from_layer} to {b.to_layer}" for b in scan.breaks if b.to_layer)
    report = {
        "ran_at": ran_at,
        "rules_version": version.version_number,
        "placed": scan.placed,
        "not_placed": scan.not_placed,
        "unplaced_calls": scan.unplaced_pairs,
        "skipped_files": scan.skipped_files,
        "pairs": dict(sorted(pairs.items())),
        "break_count": len(scan.breaks),
        "breaks": [vars(b) for b in scan.breaks],
    }
    report["change_line"] = change_line(report["break_count"], previous)
    return report


def change_line(count: int, previous: dict | None) -> str:
    """"3 fewer breaks than last time", "2 more breaks ..." or "Same as last time"."""
    if not previous:
        return ""
    gap = count - int(previous.get("break_count", 0))
    if gap == 0:
        return "Same as last time"
    word = "fewer" if gap < 0 else "more"
    return f"{abs(gap)} {word} break{'s' if abs(gap) != 1 else ''} than last time"


def save_run(db_path: Path, report: dict) -> Path:
    folder = runs_dir(db_path)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = report["ran_at"].replace(":", "").replace("-", "").replace(" ", "-")
    file = folder / f"{RUN_PREFIX}{stamp}.json"
    file.write_text(json.dumps(report, indent=1), encoding="utf-8")
    return file


def report_pdf(report: dict) -> bytes:
    """A2: placed and not placed, breaks per layer pair, then each break with file, line, from
    component, to component and the rule it breaks."""
    pdf = PdfReport(REPORT_TITLE)
    pdf.heading(f"{REPORT_TITLE} (rules v{report['rules_version']})")
    pdf.paragraph(f"Run at {report['ran_at']}.")
    pdf.paragraph(
        f"Modules placed: {report['placed']}. Not placed: {report['not_placed']}. "
        f"Calls skipped because one side is not placed: {report['unplaced_calls']}. "
        f"Files that could not be read: {report['skipped_files']}."
    )
    pdf.paragraph(f"Breaks: {report['break_count']}. {report.get('change_line', '')}".strip())
    for pair, count in report["pairs"].items():
        pdf.paragraph(f"- {pair}: {count}")
    pdf.heading("Breaks")
    columns = [("File", 25), ("Line", 6), ("From component", 17), ("To component", 17),
               ("Rule", 35)]
    pdf.table(
        columns,
        [
            [b["file"], b["line"], b["from_component"], b["to_component"], b["rule"]]
            for b in report["breaks"]
        ]
        or ["No breaks found."],
    )
    return pdf.to_bytes()


def pdf_download_data(db_path: Path) -> tuple[bytes, str] | None:
    """(PDF bytes, file name) of the newest run, or None when nothing has run yet."""
    report = latest_run(db_path)
    if not report:
        return None
    return report_pdf(report), f"architecture-report-rules-v{report['rules_version']}.pdf"


def summary_line(report: dict) -> str:
    """The on-screen line for a run (A2, A3)."""
    if not report:
        return NO_PDF
    line = (
        f"Last run {report['ran_at']} on rules v{report['rules_version']}: "
        f"{report['placed']} placed, {report['not_placed']} not placed, "
        f"{report['break_count']} breaks."
    )
    pairs = ", ".join(f"{pair}: {count}" for pair, count in report["pairs"].items())
    parts = (line, pairs and f"({pairs})", report.get("change_line"))
    return " ".join(part for part in parts if part)


def start_arch_report(
    settings: Settings, started_by: str, now: datetime | None = None,
    directory: Path | None = None, wait: bool = False, files: dict[str, str] | None = None,
) -> tuple[bool, str]:
    """Start the report as a background job. Refused with a plain reason when no rules are set or
    another Admin job holds the lock (A4). `files` is for tests; otherwise the index's source."""
    active = get_active_version(settings.db_path)
    if active is None or not active.rulebook.charter.arch_rules.components:
        return False, NO_RULES
    started = now or datetime.now()
    if running_since(started, directory) is not None or not _take_lock(started, directory):
        status = job.read_status(directory)
        return False, f"Another job is running: {job.step_title(status)}. Run the report after it."
    args = (settings, active, started_by, started, directory, files)
    thread = threading.Thread(target=_run, args=args, daemon=True)
    thread.start()
    if wait:
        thread.join()
    return True, "Running the architecture report."


def _run(settings, version, started_by, started, directory, files) -> None:
    out = directory or index_dir()
    job.begin(out, started, started_by, "arch", "Architecture report")
    try:
        if files is None:
            policy = version.rulebook.policy
            source = source_folder(policy, settings.llm_provider, settings)
            files = read_modules(source, [e.pattern for e in policy.index_exclusions])
        job.progress(out, 0, len(files))
        previous = latest_run(settings.db_path)
        stamp = sgt(started).strftime("%Y-%m-%d %H:%M:%S")  # seconds: two runs never share a file
        report = make_report(files, version, stamp, previous)
        job.progress(out, len(files), len(files))
        save_run(settings.db_path, report)
        job.set_end_line(out, f"Architecture report done: {report['break_count']} breaks.")
    except Exception as error:  # a crash must free the lock and leave a plain state
        logger.warning("Architecture report failed: %s", type(error).__name__)
        job.fail(out, FAILED_LINE)
    finally:
        job.clear_stop(out)
        _lock_path(out).unlink(missing_ok=True)
