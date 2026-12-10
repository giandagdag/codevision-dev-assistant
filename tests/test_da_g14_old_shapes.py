"""Fix G14 Z6: saved data from Upgrade H still reads today. These tests pin that today's readers
cope with each old file; the new G14 reading (stalled job, stage line) is tested in steps 3, 4."""

import json

from agents import da_admin_job as job
from agents.da_rule_draft import draft_report_state, has_open_draft, read_draft, write_draft
from tests.da_old_shapes import stuck_impact_status


def test_a_status_file_stuck_at_running_without_a_stage_still_reads(tmp_path):
    stuck_impact_status(tmp_path)

    status = job.read_status(tmp_path)

    assert status["mode"] == "impact" and "stage" not in status
    assert job.progress_line(status) == "Checking rule impact: 120 of 480 modules"


def test_an_upgrade_h_draft_has_no_report_state_and_reads_as_none(db_path, published_rulebook):
    write_draft(db_path, published_rulebook.rulebook, 1, "ui", "Reworded", "admin-0001")

    draft = read_draft(db_path)

    assert has_open_draft(db_path) and "report_state" not in json.dumps(draft)
    assert draft_report_state(draft) == "none"
