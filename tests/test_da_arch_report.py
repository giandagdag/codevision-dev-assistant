"""Upgrade I step 7: architecture report job, saved runs, "N fewer breaks", PDF (A2 to A4, UI-6)."""

from datetime import datetime

from agents import da_admin_job as job
from agents.da_admin_forms import save_from_form
from agents.da_admin_rebuild import _take_lock
from agents.da_arch_report import (
    NO_RULES,
    latest_run,
    pdf_download_data,
    saved_runs,
    start_arch_report,
    summary_line,
)
from tests.test_da_arch_rules_save import demo_form
from tests.test_da_check_impact import ADMIN

BAD = {
    "services/loan_service.py": "import requests\nfrom data.loan_store import load\n",
    "data/loan_store.py": "x = 1\n",
    "screens/loan_screen.py": "from data.loan_store import load\n",  # L0 to L2: a break
}
GOOD = {**BAD, "screens/loan_screen.py": "from services.loan_service import q\n"}


def run(settings, tmp_path, files, minute=0):
    now = datetime(2026, 12, 10, 10, minute)
    return start_arch_report(settings, ADMIN, now, tmp_path / "idx", wait=True, files=files)


def test_it_refuses_with_a_plain_reason_when_no_rules_are_set(
    db_path, published_rulebook, make_settings, tmp_path
):
    started, message = run(make_settings(), tmp_path, BAD)

    assert (started, message) == (False, NO_RULES)
    assert saved_runs(db_path) == []


def test_ui_6_the_report_lists_the_service_that_imports_requests_and_the_pdf_downloads(
    db_path, published_rulebook, make_settings, tmp_path
):
    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, "Rules")

    started, _ = run(make_settings(), tmp_path, BAD)

    assert started
    report = latest_run(db_path)
    found = {(b["file"], b["line"], b["to_component"]) for b in report["breaks"]}
    assert ("services/loan_service.py", 1, "requests") in found
    assert report["pairs"] == {"L0 to L2": 1} and report["rules_version"] == 2
    data = pdf_download_data(db_path)
    assert data[0].startswith(b"%PDF") and data[1].endswith(".pdf")
    assert job.read_status(tmp_path / "idx")["mode"] == "arch"


def test_the_second_run_says_fewer_more_or_the_same(
    db_path, published_rulebook, make_settings, tmp_path
):
    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, "Rules")
    run(make_settings(), tmp_path, BAD, 0)

    run(make_settings(), tmp_path, GOOD, 1)
    assert latest_run(db_path)["change_line"] == "1 fewer break than last time"
    run(make_settings(), tmp_path, GOOD, 2)
    assert latest_run(db_path)["change_line"] == "Same as last time"
    run(make_settings(), tmp_path, BAD, 3)
    assert latest_run(db_path)["change_line"] == "1 more break than last time"
    assert len(saved_runs(db_path)) == 4
    assert "1 more break than last time" in summary_line(latest_run(db_path))


def test_it_is_refused_while_another_job_holds_the_lock(
    db_path, published_rulebook, make_settings, tmp_path
):
    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, "Rules")
    now = datetime(2026, 12, 10, 10, 0)
    out = tmp_path / "idx"
    job.begin(out, now, ADMIN, "full", "Rebuild")
    assert _take_lock(now, out)

    started, message = start_arch_report(make_settings(), ADMIN, now, out, wait=True, files=BAD)

    assert not started and message.startswith("Another job is running")
    assert saved_runs(db_path) == []


def test_the_buttons_are_admin_only_and_the_download_returns_pdf_bytes(
    db_path, published_rulebook, make_settings, tmp_path
):
    import pytest
    from dash.exceptions import PreventUpdate

    from callbacks.screen_callbacks import da_admin_arch_callbacks as cb

    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, "Rules")
    admin = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    run(admin, tmp_path, BAD)

    assert cb.pdf_action(admin)["filename"].startswith("architecture-report")
    assert cb.pdf_action(admin)["base64"] is True
    assert "2 breaks. (L0 to L2: 1)" in cb.last_run_note(admin)
    with pytest.raises(PreventUpdate):
        cb.pdf_action(make_settings(admin_ids=(ADMIN,), developer_id="someone"))
    with pytest.raises(PreventUpdate):
        cb.run_action(make_settings(admin_ids=(ADMIN,), developer_id="someone"))


def test_the_catalog_and_the_charter_both_carry_the_report_buttons(
    db_path, published_rulebook
):
    from layouts.da_admin_arch_bar import PDF_LABEL, RUN_LABEL
    from layouts.da_admin_catalog_tab import catalog_view
    from layouts.da_admin_page import charter_view
    from tests.test_da_admin_page import all_text

    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, "Rules")
    from db_table_functions.db_tbl_da_rulebook import get_active_version

    version = get_active_version(db_path)

    for view in (charter_view(version), catalog_view(version)):
        text = all_text(view)
        assert RUN_LABEL in text and PDF_LABEL in text


def test_the_job_panel_names_the_arch_job():
    status = {"mode": "arch", "done": 3, "total": 10}

    assert job.step_title(status) == "Architecture report"
    assert job.progress_line(status) == "Architecture report: 3 of 10 modules"
