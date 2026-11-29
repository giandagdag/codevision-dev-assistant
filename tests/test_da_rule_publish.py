from agents.da_admin_audit import read_admin_events
from agents.da_admin_forms import RESULT_DRAFTED, check_impact_from_form, save_from_form
from agents.da_rule_draft import STATE_PUBLISHED, discard_draft, read_draft
from agents.da_rule_publish import (
    ASK_WITHOUT_REPORT,
    KIND_ASK,
    KIND_PUBLISHED,
    KIND_REFUSED,
    KIND_STALE,
    publish_draft,
)
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from tests.test_da_check_impact import ADMIN, ui_form

SECRET_WORDS = "A very particular new reason."


def make_draft(db_path, rulebook):
    form = ui_form(rulebook, why=SECRET_WORDS)
    assert check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Reword").kind == RESULT_DRAFTED


def test_publish_with_a_ready_report_makes_the_version(db_path, published_rulebook, tmp_path):
    make_draft(db_path, published_rulebook.rulebook)

    result = publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path)

    assert (result.kind, result.version_number) == (KIND_PUBLISHED, 2)
    assert get_active_version(db_path).change_note == "Reword"
    draft = read_draft(db_path)
    assert (draft["state"], draft["published_version"]) == (STATE_PUBLISHED, 2)
    events = read_admin_events(tmp_path)
    assert [e["kind"] for e in events] == ["rule_published"]
    assert "v2" in events[0]["text"] and SECRET_WORDS not in events[0]["text"]


def test_a_failed_report_asks_first_then_publishes(db_path, published_rulebook, tmp_path):
    make_draft(db_path, published_rulebook.rulebook)

    asked = publish_draft(db_path, ADMIN, "failed", audit_dir=tmp_path)
    assert (asked.kind, asked.message) == (KIND_ASK, ASK_WITHOUT_REPORT)
    assert len(list_versions(db_path)) == 1

    done = publish_draft(
        db_path, ADMIN, "failed", confirmed_without_report=True, audit_dir=tmp_path
    )
    assert done.kind == KIND_PUBLISHED


def test_a_running_report_blocks_publish(db_path, published_rulebook, tmp_path):
    make_draft(db_path, published_rulebook.rulebook)

    result = publish_draft(
        db_path, ADMIN, "running", confirmed_without_report=True, audit_dir=tmp_path
    )

    assert result.kind == KIND_REFUSED and "still running" in result.message
    assert len(list_versions(db_path)) == 1


def test_a_draft_that_is_out_of_date_is_refused(db_path, published_rulebook, tmp_path):
    make_draft(db_path, published_rulebook.rulebook)
    newer = ui_form(published_rulebook.rulebook, why="Someone else first.")
    save_from_form(db_path, "ui", newer, 1, ADMIN, "v2 by another Admin")

    result = publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path)

    assert result.kind == KIND_STALE
    assert "v2 is now the active version" in result.message
    assert len(list_versions(db_path)) == 2
    assert read_admin_events(tmp_path) == []


def test_no_draft_a_damaged_file_or_a_closed_draft_cannot_be_published(
    db_path, published_rulebook, tmp_path
):
    assert publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path).kind == KIND_REFUSED
    (db_path.parent / "da_rulebook_draft.json").write_text("{broken", encoding="utf-8")
    assert publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path).kind == KIND_REFUSED

    make_draft(db_path, published_rulebook.rulebook)
    discard_draft(db_path, ADMIN, audit_dir=tmp_path)
    assert publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path).kind == KIND_REFUSED

    make_draft(db_path, published_rulebook.rulebook)
    publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path)
    again = publish_draft(db_path, ADMIN, "ready", audit_dir=tmp_path)
    assert again.kind == KIND_REFUSED and "already published" in again.message
    assert len(list_versions(db_path)) == 2
