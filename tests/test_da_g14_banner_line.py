"""Fix G14 step 5 (I6): the draft banner carries the job panel's line; it changes with the job."""

from datetime import datetime, timedelta

from agents import da_admin_job as job
from layouts.da_admin_draft import BANNER_LINE_TYPE, banner_line, draft_banner

T0 = datetime(2026, 12, 9, 10, 0, 0)
DRAFT = {"base_version": 1, "created_by": "admin-0001", "created_at": "2026-12-09T02:00:00+00:00",
         "report_state": "running", "report_reason": ""}


def _status(tmp_path, done, now=T0):
    job.begin(tmp_path, T0, "admin-0001", "impact", "Check impact")
    job.progress(tmp_path, done, 480, now=now, stage="exact")
    return job.read_status(tmp_path)


def _line_of(box) -> str:
    banner = box.children  # Fix G52 D4: the banner sits in a box of its own
    for part in banner.children:
        if getattr(part, "id", None) == {"type": BANNER_LINE_TYPE, "tab": "ui"}:
            return part.children
    raise AssertionError("banner line not found")


def test_the_banner_shows_the_panel_line_and_it_changes_between_two_polls(tmp_path):
    first = banner_line(DRAFT, _status(tmp_path, 120), T0)
    second = banner_line(DRAFT, _status(tmp_path, 121), T0)

    assert first == "Checking rule impact: exact scan, 120 of 480 modules"
    assert second == "Checking rule impact: exact scan, 121 of 480 modules"


def test_the_drawn_banner_has_the_line_with_a_per_tab_id(tmp_path):
    banner = draft_banner("ui", DRAFT, 1, "running", False, _status(tmp_path, 120))

    assert "120 of 480 modules" in _line_of(banner)


def test_a_stalled_job_shows_the_failed_line_then_the_saved_reason(tmp_path):
    status = _status(tmp_path, 120)
    late = T0 + timedelta(minutes=8)

    assert banner_line(DRAFT, status, late).startswith("Failed: no progress for 8 minutes")
    reason = "Failed: no progress for 8 minutes"
    failed = {**DRAFT, "report_state": "failed", "report_reason": reason}
    assert banner_line(failed, status, late) == failed["report_reason"]


def test_no_line_when_no_report_runs(tmp_path):
    ready = {**DRAFT, "report_state": "ready"}

    assert banner_line(ready, _status(tmp_path, 480), T0) == ""
    assert banner_line({**DRAFT, "report_state": "none"}, {}, T0) == ""
