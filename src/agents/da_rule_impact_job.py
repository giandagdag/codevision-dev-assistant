"""The rule impact report as a background job (Upgrade H, P1, P2, P7, H-16 to H-18).

AS400 picture: a batch job submitted by Check impact. It shares the index job's lock and its status
record ("mode": "impact"), so the job panel, the Stop button and "one job at a time" work as for
every other Admin job. The result is two files in `da_rule_impact_reports/<report_id>/` next to the
database: `report.json` and `report.pdf`. The report id is the draft id. The draft file carries the
state. No code text is kept.
"""

import json
import threading
from datetime import datetime
from pathlib import Path

from agents import da_admin_job as job
from agents.da_admin_audit import add_admin_event
from agents.da_admin_index import index_dir
from agents.da_admin_rebuild import (
    REPORT_RUNNING,
    _lock_path,
    _take_lock,
    running_since,
    source_folder,
)
from agents.da_admin_scheduler import sgt
from agents.da_admin_tag_store import read_tags
from agents.da_agent_links_store import shown_links
from agents.da_code_graph import load_graph
from agents.da_code_impact_graph import with_catalog_tags
from agents.da_rule_draft import (
    STATE_OPEN,
    draft_rulebook,
    read_draft,
    set_report_state,
)
from agents.da_rule_impact import (
    REPORTS_KEPT,
    changed_items,
    exact_report,
    read_modules,
)
from agents.da_rule_impact_ai import (
    AI_SHORTLIST,
    ai_check_rule,
    coverage_line,
)
from agents.da_rule_impact_pdf import build_pdf, pdf_file_name
from agents.da_rule_impact_risk import estimate, module_rows
from agents.da_search_index import IndexFormatError, get_search_index
from configs.da_config import Settings
from da_logging import get_logger
from db_table_functions.db_tbl_da_requests import get_request, list_pinned_request_ids
from db_table_functions.db_tbl_da_rulebook import get_active_version, get_version

logger = get_logger(__name__)

REPORTS_DIR = "da_rule_impact_reports"
REPORT_JSON, REPORT_PDF = "report.json", "report.pdf"
WAITING_REASON = "An index job is running. Run the report when it has finished."
FAILED_LINE = "The impact report failed. Check impact again, or publish without a report."
NOT_CHECKED_TEXT = "{item}: changed, not checked against the code"
STATE_WAITING, STATE_RUNNING, STATE_READY = "waiting", "running", "ready"
STATE_FAILED, STATE_STOPPED = "failed", "stopped"


def reports_dir(db_path: Path) -> Path:
    return Path(db_path).parent / REPORTS_DIR


def report_files(db_path: Path, report_id: str) -> tuple[Path, Path]:
    folder = reports_dir(db_path) / report_id
    return folder / REPORT_JSON, folder / REPORT_PDF


def read_report(db_path: Path, report_id: str) -> dict:
    try:
        report = json.loads(report_files(db_path, report_id)[0].read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return report if isinstance(report, dict) else {}


def link_published(db_path: Path, report_id: str, version: int) -> None:
    """H-18: a published version keeps its report id. The link lives in report.json, never in the
    append-only versions table. No report file (Publish without a report): nothing to link."""
    report = read_report(db_path, report_id) if report_id else {}
    if report:
        report["published_version"] = version
        report_files(db_path, report_id)[0].write_text(json.dumps(report, indent=1), "utf-8")


def reports_by_version(db_path: Path) -> dict[int, str]:
    """version number -> report id, only where the PDF is still there (the History row's button)."""
    found: dict[int, str] = {}
    folder = reports_dir(db_path)
    for item in folder.iterdir() if folder.is_dir() else []:
        version = read_report(db_path, item.name).get("published_version")
        if version and report_files(db_path, item.name)[1].exists():
            found[int(version)] = item.name
    return found


def pdf_download_data(db_path: Path, report_id: str) -> tuple[bytes, str] | None:
    """(PDF bytes, P6 download name) for one report, or None when there is no PDF."""
    pdf_file = report_files(db_path, report_id)[1]
    report = read_report(db_path, report_id)
    if not report or not pdf_file.exists():
        return None
    return pdf_file.read_bytes(), pdf_file_name(report["base_version"], report["draft_id"])


def change_lines(items: dict) -> list[dict]:
    """The Summary page's "what changed": {item, old, new} per changed thing (C1)."""
    lines = [{"item": f"Rule {r['rule_id']} (new)", "old": "", "new": r["title"]}
             for r in items["rules_added"]]  # fmt: skip
    lines += [{"item": f"Rule {r['rule_id']}", "old": "", "new": ", ".join(r["changed_fields"])}
              for r in items["rules_changed"]]  # fmt: skip
    lines += [{"item": f"Rule {r['rule_id']} (deleted)", "old": r["title"], "new": ""}
              for r in items["rules_deleted"]]  # fmt: skip
    lines += [{"item": c["name"], "old": c["old"], "new": c["new"]} for c in items["constants"]]
    lines += [{"item": f"Library {x['name']}", "old": "", "new": x["why"]}
              for x in items["libraries"]]  # fmt: skip
    lines += [{"item": o["item"], "old": o["old"], "new": o["new"]} for o in items["other"]]
    return lines


def _capabilities(graph: dict | None, out: Path, rulebook) -> dict[str, str]:
    """module path -> approved capability (tags plus the catalog's path patterns)."""
    if graph is None:
        return {}
    tags = with_catalog_tags(graph, read_tags(out), rulebook.policy.capabilities)
    return {
        path: str(tag["proposed_capability"])
        for path, tag in tags.items()
        if tag.get("state") == "approved" and tag.get("proposed_capability")
    }


def _open_requests(db_path: Path) -> list[dict]:
    found = []
    for version, ids in sorted(list_pinned_request_ids(db_path, open_only=True).items()):
        for request_id in ids:
            request = get_request(db_path, request_id)
            found.append({"request_id": request_id, "version": version,
                          "title": request.title if request else ""})  # fmt: skip
    return found


def build_report(
    settings: Settings, draft: dict, out: Path, stopped, index=None, client=None, progress=None
) -> dict | None:
    """Run all the checks. None when Stop was pressed. Reads code, never writes it (H-23)."""
    db_path = settings.db_path
    old = get_version(db_path, draft["base_version"]).rulebook
    new = draft_rulebook(draft)
    policy = get_active_version(db_path).rulebook.policy
    exclusions = [e.pattern for e in policy.index_exclusions]
    source = source_folder(policy, settings.llm_provider, settings)
    job.progress(out, 0, 0, stage="exact")  # fresh stamp before the slow file read
    modules = read_modules(source, exclusions)
    job.progress(out, 0, len(modules), stage="exact")
    report = exact_report(
        db_path, old, new, source, exclusions, modules,
        progress=lambda n, t: job.progress(out, n, t, stage="exact"),  # I4: after every module
    )
    job.progress(out, len(modules), len(modules), stage="exact")
    ai_results, total = [], len(report["needs_ai"]) * min(AI_SHORTLIST, len(modules))
    if report["needs_ai"]:
        job.progress(out, 0, total, step=2, stage="ai")  # starts the clock for "time left"
        index = index or _try_index(settings)  # slow first load: the stall clock is already fresh
        done = 0
        for item in report["needs_ai"]:
            rule = next(r for r in changed_all(old, new) if r["rule_id"] == item["rule_id"])
            before = done
            result = ai_check_rule(
                settings, rule, modules, index, policy.tester_model, client,
                progress=lambda n, b=before: job.progress(out, b + n, total, 2, stage="ai"),
                stop=stopped,
            )
            done += result["checked"]
            ai_results.append(result)
            if stopped():
                return None
    items = changed_items(old, new)
    graph = load_graph(out)
    agent_links, agent_note = shown_links(out, policy)  # G31 V5: the active card, like the index
    rows = module_rows(report, ai_results, graph, new, agent_links)
    capabilities = _capabilities(graph, out, new)
    for row in rows:
        row["capability"] = capabilities.get(row["module"], "")
    return {
        "draft_id": draft["draft_id"], "base_version": draft["base_version"],
        "user": draft["created_by"],
        "when": sgt(datetime.fromisoformat(draft["created_at"])).strftime("%d %b %Y %H:%M"),
        "changes": change_lines(items), "rows": rows, "estimate": estimate(rows),
        "open_requests": _open_requests(db_path),
        "coverage_lines": [coverage_line(r["checked"], r["total"]) for r in ai_results]
        + [r["note"] for r in ai_results if r["note"]],
        "not_checked": [NOT_CHECKED_TEXT.format(item=o["item"]) for o in items["other"]],
        "other_notes": other_notes(report),
        **({"agent_note": agent_note} if agent_note else {}),
    }


def other_notes(report: dict) -> list[str]:
    """Lines for the Notes page: rules that stop being checked (C6, H-11), constants that change by
    themselves (C4, H-9) and the constant notes."""
    lines = []
    for rule in report["deleted"]:
        ids = ", ".join(f"{r['request_id']} (v{r['version']})" for r in rule["open_requests"])
        lines.append(
            f"Stops being checked: rule {rule['rule_id']} ({rule['title']}). "
            + (f"Open requests still pinned to it: {ids}." if ids else "No open request uses it.")
        )
    for scan in report["constant_scans"]:
        if scan["reads_from_styles"]:
            lines.append(
                f"{scan['name']} changes by itself in {scan['reads_from_styles']} "
                f"module{'s' if scan['reads_from_styles'] != 1 else ''} that read it from styles."
            )
        if scan["note"]:
            lines.append(scan["note"])
    return lines


def changed_all(old, new) -> list[dict]:
    items = changed_items(old, new)
    return items["rules_added"] + items["rules_changed"]


def _try_index(settings: Settings):
    try:
        return get_search_index(settings)
    except (OSError, ValueError, KeyError, IndexFormatError):
        return None


def save_report(db_path: Path, report_id: str, report: dict) -> None:
    """Write report.json and report.pdf, then keep the PDF of the newest REPORTS_KEPT only (P2)."""
    json_file, pdf_file = report_files(db_path, report_id)
    json_file.parent.mkdir(parents=True, exist_ok=True)
    json_file.write_text(json.dumps(report, indent=1), encoding="utf-8")
    pdf_file.write_bytes(build_pdf(report))
    folders = sorted(
        (p for p in reports_dir(db_path).iterdir() if p.is_dir()),
        key=lambda p: (p / REPORT_JSON).stat().st_mtime if (p / REPORT_JSON).exists() else 0,
        reverse=True,
    )
    for old in folders[REPORTS_KEPT:]:
        (old / REPORT_PDF).unlink(missing_ok=True)


def _run(settings, draft, started_by, started, directory, index, client) -> None:
    out = directory or index_dir()
    db_path = settings.db_path
    job.begin(out, started, started_by, "impact", "Check impact")
    set_report_state(db_path, STATE_RUNNING, draft["draft_id"], draft_id=draft["draft_id"])
    state = STATE_FAILED
    try:
        report = build_report(
            settings, draft, out, lambda: job.stop_requested(out), index, client
        )
        if report is None:
            state = STATE_STOPPED
        else:
            save_report(db_path, draft["draft_id"], report)
            state = STATE_READY
            minutes = max(1, round((datetime.now() - started).total_seconds() / 60))
            add_admin_event(
                "rule_impact_report", started_by,
                f"draft {draft['draft_id']}, {len(report['rows'])} rows, "
                f"{report['estimate']['modules']} modules, {minutes} min", directory=directory,
            )
    except Exception as error:  # a crash must free the lock and leave a plain state
        logger.warning("Rule impact report failed: %s", type(error).__name__)
        job.fail(out, FAILED_LINE)  # the error class goes to the log only
    finally:
        set_report_state(db_path, state, draft["draft_id"], draft_id=draft["draft_id"])
        job.clear_stop(out)
        _lock_path(out).unlink(missing_ok=True)


def check_stall(
    db_path: Path, directory: Path | None = None, now: datetime | None = None
) -> bool:
    """Fix G14 I5: an open draft whose report has shown no sign of life is marked failed, once, with
    the line "Failed: no progress for N minutes ..." as its reason, and `rule_impact_stalled` is
    audited. Called wherever the report state is read, so Publish never says "still running" for a
    dead job. A status stuck at "running" from before G14 (no stage) is judged by the same rule.
    The lock and its 30 min clearing are not touched."""
    draft = read_draft(db_path)
    if draft.get("state") != STATE_OPEN or draft.get("report_state") != STATE_RUNNING:
        return False
    line = job.stalled_line(job.read_status(directory), now)
    if not line:
        return False
    set_report_state(db_path, STATE_FAILED, reason=line, draft_id=draft["draft_id"])
    add_admin_event(
        "rule_impact_stalled", draft["created_by"], f"draft {draft['draft_id']}: {line}",
        directory=directory,
    )
    return True


def start_report(
    settings: Settings, started_by: str, now: datetime | None = None,
    directory: Path | None = None, wait: bool = False, index=None, client=None,
) -> tuple[bool, str]:
    """Start the report for the open draft. Refused while another job holds the lock: the draft then
    shows "waiting" with the reason and nothing starts by itself (H-16)."""
    draft = read_draft(settings.db_path)
    if draft.get("state") != STATE_OPEN:
        return False, "There is no open rule draft."
    started = now or datetime.now()
    if running_since(started, directory) is not None or not _take_lock(started, directory):
        report_runs = job.read_status(directory).get("mode") == "impact"
        reason = REPORT_RUNNING if report_runs else WAITING_REASON
        set_report_state(settings.db_path, STATE_WAITING, reason=reason, draft_id=draft["draft_id"])
        return False, reason
    args = (settings, draft, started_by, started, directory, index, client)
    thread = threading.Thread(target=_run, args=args, daemon=True)
    thread.start()
    if wait:
        thread.join()
    return True, "Checking rule impact."

