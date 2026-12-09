"""Fix G14 step 3 (I4, G14-4): the report job's status moves after every module, with its stage."""

from datetime import datetime, timedelta

from agents import da_admin_job as job
from agents.da_admin_forms import check_impact_from_form
from agents.da_rule_draft import draft_rulebook, read_draft
from agents.da_rule_impact import exact_report
from db_table_functions.db_tbl_da_rulebook import get_version
from tests.test_da_check_impact import ui_form

T0 = datetime(2026, 12, 9, 10, 0, 0)


def _begin(tmp_path):
    job.begin(tmp_path, T0, "admin-0001", "impact", "Check impact")


def test_g14_4_the_exact_scan_line_counts_up(tmp_path):
    _begin(tmp_path)

    job.progress(tmp_path, 120, 480, stage="exact", now=T0 + timedelta(seconds=5))

    status = job.read_status(tmp_path)
    assert job.progress_line(status) == "Checking rule impact: exact scan, 120 of 480 modules"
    job.progress(tmp_path, 121, 480, stage="exact", now=T0 + timedelta(seconds=6))
    assert "121 of 480" in job.progress_line(job.read_status(tmp_path))


def test_g14_4_the_ai_line_shows_time_left_from_the_average_of_the_calls_done(tmp_path):
    _begin(tmp_path)
    job.progress(tmp_path, 0, 25, step=2, stage="ai", now=T0)

    job.progress(tmp_path, 3, 25, step=2, stage="ai", now=T0 + timedelta(seconds=90))

    # 90 s for 3 calls = 30 s each; 22 calls left = 660 s = 11 min
    line = job.progress_line(job.read_status(tmp_path), now=T0 + timedelta(seconds=90))
    assert line == "Checking rule impact: AI check, 3 of 25 modules (about 11 min left)"


def test_the_ai_line_has_no_time_left_before_the_first_call_or_at_the_end(tmp_path):
    _begin(tmp_path)
    job.progress(tmp_path, 0, 25, step=2, stage="ai", now=T0)
    assert "left" not in job.progress_line(job.read_status(tmp_path), now=T0)
    job.progress(tmp_path, 25, 25, step=2, stage="ai", now=T0 + timedelta(seconds=60))
    assert "left" not in job.progress_line(job.read_status(tmp_path), now=T0)


def test_slowest_is_the_longest_gap_inside_one_stage(tmp_path):
    _begin(tmp_path)
    job.progress(tmp_path, 0, 5, step=2, stage="ai", now=T0)
    job.progress(tmp_path, 1, 5, step=2, stage="ai", now=T0 + timedelta(seconds=10))
    job.progress(tmp_path, 2, 5, step=2, stage="ai", now=T0 + timedelta(seconds=70))
    job.progress(tmp_path, 3, 5, step=2, stage="ai", now=T0 + timedelta(seconds=80))

    assert job.read_status(tmp_path)["slowest"] == 60


def test_exact_report_ticks_once_per_module_per_scan(db_path, published_rulebook, tmp_path):
    form = ui_form(published_rulebook.rulebook, find_pattern="#FF0000")
    check_impact_from_form(db_path, "ui", form, 1, "admin-0001", "Pattern")
    new = draft_rulebook(read_draft(db_path))
    old = get_version(db_path, 1).rulebook
    modules = {"a.py": "x = 1", "b.py": "y = '#FF0000'", "c.py": "z = 2"}
    ticks = []

    report = exact_report(db_path, old, new, tmp_path, modules=modules,
                          progress=lambda n, t: ticks.append((n, t)))  # fmt: skip

    assert ticks == [(1, 3), (2, 3), (3, 3)]  # one rule scan = one pass over three modules
    assert report["rule_scans"][0]["modules"][0]["module"] == "b.py"
