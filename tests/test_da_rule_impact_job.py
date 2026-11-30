from datetime import datetime

from agents import da_admin_job as job
from agents.da_admin_audit import read_admin_events
from agents.da_admin_forms import RESULT_DRAFTED, check_impact_from_form
from agents.da_admin_rebuild import REPORT_RUNNING, _take_lock, start_rebuild
from agents.da_rule_draft import read_draft
from agents.da_rule_impact_job import (
    REPORT_JSON,
    REPORT_PDF,
    WAITING_REASON,
    pdf_download_data,
    read_report,
    report_files,
    reports_by_version,
    save_report,
    start_report,
)
from agents.da_rule_publish import publish_draft
from agents.da_search_index import IndexNotBuiltError
from tests.test_da_check_impact import ADMIN, ui_form

RULE = "CV-UI-001"


def make_draft(db_path, rulebook, **changes):
    form = ui_form(rulebook, **changes)
    assert check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Reword").kind == RESULT_DRAFTED


def make_source(tmp_path, monkeypatch):
    source = tmp_path / "src"
    source.mkdir()
    (source / "screen.py").write_text("x = 1\nlabel = 'hello_text'\n", encoding="utf-8")
    # the seed policy names its own index folder, so the job's folder lookup is replaced here
    monkeypatch.setattr("agents.da_rule_impact_job.source_folder", lambda *a, **k: source)


class NoIndex:
    def search(self, *args):
        raise IndexNotBuiltError("build it")


def test_the_report_job_writes_both_files_and_marks_the_draft_ready(
    db_path, published_rulebook, make_settings, tmp_path, monkeypatch
):
    make_source(tmp_path, monkeypatch)
    make_draft(db_path, published_rulebook.rulebook, find_pattern="hello_text")
    out = tmp_path / "idx"

    started, _ = start_report(make_settings(), ADMIN, directory=out, wait=True)

    draft = read_draft(db_path)
    json_file, pdf_file = report_files(db_path, draft["draft_id"])
    assert started and draft["report_state"] == "ready"
    assert draft["report_id"] == draft["draft_id"]
    assert pdf_file.read_bytes().startswith(b"%PDF") and json_file.exists()
    assert "screen.py" in json_file.read_text(encoding="utf-8")
    assert [e["kind"] for e in read_admin_events(out)] == ["rule_impact_report"]
    assert not (out / "da_index_job.lock").exists()  # lock freed


def test_h16_a_running_index_job_makes_the_report_wait_with_the_reason(
    db_path, published_rulebook, make_settings, tmp_path
):
    make_draft(db_path, published_rulebook.rulebook, why="Another reason.")
    out = tmp_path / "idx"
    assert _take_lock(datetime.now(), out)

    started, reason = start_report(make_settings(), ADMIN, directory=out, wait=True)

    draft = read_draft(db_path)
    assert not started and reason == WAITING_REASON
    assert (draft["report_state"], draft["report_reason"]) == ("waiting", WAITING_REASON)


def test_h16_a_running_report_blocks_a_rebuild_with_the_reason(tmp_path, seed_rulebook):
    out = tmp_path / "idx"
    job.begin(out, datetime.now(), ADMIN, "impact", "Check impact")
    assert _take_lock(datetime.now(), out)

    started, message = start_rebuild(seed_rulebook.policy, ADMIN, directory=out)

    assert not started and message == REPORT_RUNNING


def test_h17_stop_ends_the_job_with_state_stopped_and_no_files(
    db_path, published_rulebook, make_settings, tmp_path, monkeypatch
):
    make_source(tmp_path, monkeypatch)
    make_draft(db_path, published_rulebook.rulebook, bad_example="label = 1")
    monkeypatch.setattr(job, "stop_requested", lambda directory=None: True)

    start_report(make_settings(), ADMIN, directory=tmp_path / "idx", wait=True, index=NoIndex())

    draft = read_draft(db_path)
    assert draft["report_state"] == "stopped"
    assert not report_files(db_path, draft["draft_id"])[0].exists()


def test_a_crash_gives_state_failed_and_frees_the_lock(
    db_path, published_rulebook, make_settings, tmp_path, monkeypatch
):
    make_draft(db_path, published_rulebook.rulebook, find_pattern="hello_text")
    make_source(tmp_path, monkeypatch)
    out = tmp_path / "idx"
    monkeypatch.setattr(
        "agents.da_rule_impact_job.build_pdf", lambda report: (_ for _ in ()).throw(OSError("x"))
    )

    start_report(make_settings(), ADMIN, directory=out, wait=True)

    assert read_draft(db_path)["report_state"] == "failed"
    assert job.read_status(out)["error"] and not (out / "da_index_job.lock").exists()


def test_h18_only_the_newest_reports_keep_their_pdf(db_path, monkeypatch):
    monkeypatch.setattr("agents.da_rule_impact_job.REPORTS_KEPT", 2)
    monkeypatch.setattr("agents.da_rule_impact_job.build_pdf", lambda report: b"%PDF")
    import os

    for number in range(4):
        save_report(db_path, f"r{number}", {})
        os.utime(report_files(db_path, f"r{number}")[0], (1000 + number, 1000 + number))

    save_report(db_path, "r4", {})  # newest of all

    names = {n: report_files(db_path, n)[1].exists() for n in ("r0", "r1", "r2", "r3", "r4")}
    assert names == {"r0": False, "r1": False, "r2": False, "r3": True, "r4": True}
    assert all(report_files(db_path, n)[0].exists() for n in names)
    assert REPORT_JSON == "report.json" and REPORT_PDF == "report.pdf"


def test_no_open_draft_means_no_job(db_path, published_rulebook, make_settings, tmp_path):
    started, message = start_report(make_settings(), ADMIN, directory=tmp_path, wait=True)

    assert not started and "no open rule draft" in message


def test_h18_a_published_version_keeps_its_report_and_the_history_row_downloads_it(
    db_path, published_rulebook, make_settings, tmp_path, monkeypatch
):
    make_source(tmp_path, monkeypatch)
    make_draft(db_path, published_rulebook.rulebook, find_pattern="hello_text")
    start_report(make_settings(), ADMIN, directory=tmp_path / "idx", wait=True)
    report_id = read_draft(db_path)["report_id"]

    result = publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path)

    assert read_report(db_path, report_id)["published_version"] == result.version_number
    assert reports_by_version(db_path) == {result.version_number: report_id}
    data, name = pdf_download_data(db_path, report_id)
    assert data.startswith(b"%PDF") and name == f"rule-impact-v1-{report_id}.pdf"


def test_a_report_without_a_pdf_has_no_download(db_path):
    json_file = report_files(db_path, "old")[0]
    json_file.parent.mkdir(parents=True)
    json_file.write_text('{"base_version": 1, "draft_id": "old", "published_version": 3}')

    assert pdf_download_data(db_path, "old") is None
    assert reports_by_version(db_path) == {}  # no PDF kept, so no History button


def test_other_notes_name_deleted_rules_and_style_readers():
    from agents.da_rule_impact_job import other_notes

    report = {
        "deleted": [
            {"rule_id": "UI-9", "title": "Old",
             "open_requests": [{"request_id": "CVDA-1", "version": 3}]}
        ],
        "constant_scans": [{"name": "BRAND_RED", "reads_from_styles": 4, "note": ""}],
    }
    lines = other_notes(report)
    assert "Stops being checked: rule UI-9" in lines[0] and "CVDA-1 (v3)" in lines[0]
    assert "BRAND_RED changes by itself in 4 modules" in lines[1]
