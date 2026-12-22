"""Fix G14 step 4 (I5, G14-5): a report job with no sign of life shows Failed; Publish asks."""

import json
from datetime import datetime, timedelta

from agents import da_admin_job as job
from agents.da_admin_audit import read_admin_events
from agents.da_rule_draft import draft_report_state, read_draft, set_report_state
from agents.da_rule_impact_job import check_stall
from agents.da_rule_publish import KIND_ASK, KIND_REFUSED, publish_draft
from layouts.da_admin_job_bar import job_bar
from tests.test_da_rule_publish import ADMIN, make_draft

T0 = datetime(2026, 12, 9, 10, 0, 0)


def _running(db_path, rulebook, tmp_path, stage="exact", done=120, total=480):
    make_draft(db_path, rulebook)
    set_report_state(db_path, "running", draft_id=read_draft(db_path)["draft_id"])
    job.begin(tmp_path, T0, ADMIN, "impact", "Check impact")
    job.progress(tmp_path, done, total, step=1 if stage == "exact" else 2, now=T0, stage=stage)


def test_limits_five_minutes_and_three_times_the_slowest_ai_call():
    exact = {"mode": "impact", "stage": "exact", "updated": T0.isoformat()}
    assert job.stalled_minutes(exact, T0 + timedelta(minutes=4, seconds=59)) is None
    assert job.stalled_minutes(exact, T0 + timedelta(minutes=7)) == 7
    ai = {**exact, "stage": "ai", "slowest": 240}  # 3 x 4 min = 12 min
    assert job.stalled_minutes(ai, T0 + timedelta(minutes=11)) is None
    assert job.stalled_minutes(ai, T0 + timedelta(minutes=12)) == 12
    quick = {**exact, "stage": "ai", "slowest": 10}  # at least 5 min
    assert job.stalled_minutes(quick, T0 + timedelta(minutes=5)) == 5
    other = {**exact, "mode": "full"}
    assert job.stalled_minutes(other, T0 + timedelta(hours=2)) is None


def test_g14_5_stalled_job_is_failed_audited_once_and_publish_asks(
    db_path, published_rulebook, tmp_path
):
    _running(db_path, published_rulebook.rulebook, tmp_path)
    later = T0 + timedelta(minutes=7)

    assert check_stall(db_path, tmp_path, later) is True
    assert check_stall(db_path, tmp_path, later) is False  # once only
    draft = read_draft(db_path)
    assert draft_report_state(draft) == "failed"
    assert draft["report_reason"] == (
        "Failed: no progress for 7 minutes (last: exact scan, 120 of 480 modules)"
    )
    kinds = [e["kind"] for e in read_admin_events(tmp_path)]
    assert kinds.count("rule_impact_stalled") == 1

    asked = publish_draft(db_path, ADMIN, draft_report_state(draft), audit_dir=tmp_path)
    assert asked.kind == KIND_ASK


def test_a_live_job_is_left_alone_and_running_still_refuses_publish(
    db_path, published_rulebook, tmp_path
):
    _running(db_path, published_rulebook.rulebook, tmp_path)

    assert check_stall(db_path, tmp_path, T0 + timedelta(minutes=2)) is False
    assert draft_report_state(read_draft(db_path)) == "running"
    result = publish_draft(db_path, ADMIN, "running", audit_dir=tmp_path)
    assert result.kind == KIND_REFUSED


def test_the_job_panel_shows_failed_with_the_last_stage_and_count(
    db_path, published_rulebook, tmp_path
):
    _running(db_path, published_rulebook.rulebook, tmp_path, stage="ai", done=3, total=25)
    status = job.read_status(tmp_path)

    text = str(job_bar(status, T0, "catalog", T0 + timedelta(minutes=9)))

    assert "Failed: no progress for 9 minutes (last: AI check, 3 of 25 modules)" in text
    assert "about" not in text


def test_a_status_stuck_at_running_from_before_g14_is_shown_failed(
    db_path, published_rulebook, tmp_path
):
    make_draft(db_path, published_rulebook.rulebook)
    set_report_state(db_path, "running", draft_id=read_draft(db_path)["draft_id"])
    old = {"started": T0.isoformat(), "started_by": ADMIN, "mode": "impact", "step": 1,
           "done": 40, "total": 480, "updated": T0.isoformat(), "error": ""}  # no `stage`
    (tmp_path / job.STATUS_NAME).write_text(json.dumps(old), encoding="utf-8")

    assert check_stall(db_path, tmp_path, T0 + timedelta(minutes=30)) is True
    assert draft_report_state(read_draft(db_path)) == "failed"
    assert "no progress for 30 minutes" in read_draft(db_path)["report_reason"]


def test_a_late_finish_of_the_stalled_job_writes_ready(db_path, published_rulebook, tmp_path):
    _running(db_path, published_rulebook.rulebook, tmp_path)
    check_stall(db_path, tmp_path, T0 + timedelta(minutes=7))
    draft_id = read_draft(db_path)["draft_id"]

    set_report_state(db_path, "ready", draft_id, draft_id=draft_id)  # what _run's finally writes

    assert draft_report_state(read_draft(db_path)) == "ready"
