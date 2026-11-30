"""Upgrade H step 4: Check impact, the draft banner, Publish and Discard on the Admin screen."""

import pytest

from agents import da_admin_audit
from agents.da_rule_draft import read_draft, set_report_state
from agents.da_rule_impact_job import report_files
from callbacks.screen_callbacks import da_admin_draft_callbacks as draft_callbacks
from callbacks.screen_callbacks.da_admin_draft_callbacks import impact_download
from callbacks.screen_callbacks.da_admin_page_callbacks import run_action
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    list_versions,
    save_new_version,
)
from layouts.da_admin_draft import (
    ACTION_DISCARD,
    ACTION_PUBLISH,
    ACTION_PUBLISH_ANYWAY,
    ACTION_REPLACE,
    DRAFT_MARK,
    FIND_PATTERN_HINT,
)
from tests.test_da_admin_page import all_text
from tests.test_da_check_impact import ui_form

ADMIN = "admin-0001"
TAB = "ui"


@pytest.fixture
def settings(make_settings, published_rulebook, tmp_path, monkeypatch):
    monkeypatch.setattr(da_admin_audit, "index_dir", lambda: tmp_path)
    # the report job has its own tests; here "no report yet" is what the Publish question needs
    monkeypatch.setattr(draft_callbacks, "start_report", lambda *a, **k: (False, ""))
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


def click(settings, name, form=None, note="Reworded", base=1):
    action = {"type": "adm-act", "action": name}
    return run_action(settings, TAB, action, form or {}, note, base)


def check_impact(settings, why="A new reason for this rule."):
    form = ui_form(get_active_version(settings.db_path).rulebook, why=why)
    return click(settings, "save", form)


def test_the_edit_bar_says_check_impact_and_other_tabs_keep_save(settings):
    content, editing = click(settings, "edit")
    text = all_text(content)
    assert editing and "Check impact" in text and "Save as new version" not in text
    assert FIND_PATTERN_HINT in text
    other, _ = run_action(settings, "build", {"type": "adm-act", "action": "edit"}, {}, "", None)
    assert "Save as new version" in all_text(other)


def test_check_impact_makes_a_draft_and_shows_the_banner(settings):
    content, editing = check_impact(settings)

    text = all_text(content)
    assert not editing
    assert len(list_versions(settings.db_path)) == 1  # H-1: nothing saved as a version
    assert read_draft(settings.db_path)["state"] == "open"
    assert "Draft based on v1 by admin-0001" in text and "Impact report: not started" in text
    assert "Publish as v2" in text and "Discard draft" in text
    assert DRAFT_MARK in text  # the fields show the draft values, marked


def test_a_waiting_report_shows_its_reason_and_run_report_starts_it(settings, monkeypatch):
    check_impact(settings)
    set_report_state(settings.db_path, "waiting", reason="An index job is running.")

    content, _ = click(settings, "cancel")

    text = all_text(content)
    assert "Impact report: waiting" in text and "An index job is running." in text
    assert "Run report" in text and "Download report" not in text
    started = []
    monkeypatch.setattr(draft_callbacks, "start_report", lambda *a, **k: started.append(1))
    click(settings, "run-report")
    assert started


def test_a_ready_report_shows_the_download_button(settings):
    check_impact(settings)
    draft = read_draft(settings.db_path)
    json_file, pdf_file = report_files(settings.db_path, draft["draft_id"])
    json_file.parent.mkdir(parents=True)
    json_file.write_text(f'{{"base_version": 1, "draft_id": "{draft["draft_id"]}"}}')
    pdf_file.write_bytes(b"%PDF-1.4")
    set_report_state(settings.db_path, "ready", draft["draft_id"])

    content, _ = click(settings, "cancel")

    assert "Download report" in all_text(content)
    assert impact_download(settings, draft["draft_id"])["filename"] == (
        f"rule-impact-v1-{draft['draft_id']}.pdf"
    )


def test_the_banner_stays_after_the_page_is_drawn_again(settings):
    check_impact(settings)
    content, _ = click(settings, "cancel")
    assert "Draft based on v1" in all_text(content)


def test_a_second_check_impact_asks_and_replace_button_replaces(settings):
    check_impact(settings)
    first = read_draft(settings.db_path)["draft_id"]

    content, editing = check_impact(settings, why="Second reason.")
    assert editing and "Replace the draft by admin-0001" in all_text(content)
    assert read_draft(settings.db_path)["draft_id"] == first

    form = ui_form(get_active_version(settings.db_path).rulebook, why="Second reason.")
    click(settings, ACTION_REPLACE, form)
    assert read_draft(settings.db_path)["draft_id"] != first


def test_problems_show_and_no_draft_is_made(settings):
    form = ui_form(get_active_version(settings.db_path).rulebook, find_pattern="re:(")
    content, editing = click(settings, "save", form)
    assert editing and "CV-UI-001" in all_text(content)
    assert read_draft(settings.db_path) == {}


def test_publish_asks_without_a_report_then_publishes_h4(settings):
    check_impact(settings)

    asked, _ = click(settings, ACTION_PUBLISH)
    assert "Publish without an impact report?" in all_text(asked)
    assert len(list_versions(settings.db_path)) == 1

    done, _ = click(settings, ACTION_PUBLISH_ANYWAY)
    assert "Saved as v2" in all_text(done)
    assert len(list_versions(settings.db_path)) == 2
    assert read_draft(settings.db_path)["state"] == "published"
    assert "Draft based on" not in all_text(done)
    events = da_admin_audit.read_admin_events()
    assert any(e["kind"] == "rule_published" for e in events)


def test_an_out_of_date_draft_has_no_publish_button_h3(settings):
    check_impact(settings)
    rulebook = get_active_version(settings.db_path).rulebook
    rules = [r.model_copy(update={"why": "Changed meanwhile."}) for r in rulebook.rules]
    meanwhile = rulebook.model_copy(update={"rules": rules})
    save_new_version(settings.db_path, meanwhile, 1, ADMIN, "Published meanwhile")

    content, _ = click(settings, "cancel")
    text = all_text(content)
    assert "v2 was published after this draft" in text and "Publish as" not in text

    click(settings, ACTION_PUBLISH)
    assert len(list_versions(settings.db_path)) == 2  # H-3: v3 is not made from the old draft
    assert read_draft(settings.db_path)["state"] == "open"


def test_discard_marks_the_draft_and_the_banner_goes(settings):
    check_impact(settings)
    content, _ = click(settings, ACTION_DISCARD)
    assert "was discarded" in all_text(content) and "Draft based on" not in all_text(content)
    assert read_draft(settings.db_path)["state"] == "discarded"
    assert any(e["kind"] == "rule_draft_discarded" for e in da_admin_audit.read_admin_events())
