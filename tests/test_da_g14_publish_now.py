"""Fix G14 step 6 (I2, G14-1, G14-2): Publish now saves at once, with no draft or report."""

from agents.da_admin_audit import read_admin_events
from agents.da_admin_forms import (
    RESULT_PROBLEMS,
    RESULT_REFUSED_NOTE,
    RESULT_SAVED,
    check_impact_from_form,
    save_from_form,
)
from agents.da_rule_draft import read_draft
from agents.da_rule_publish_now import (
    CONFIRM_TEXT,
    DRAFT_OPEN_TEXT,
    RESULT_ASK_PUBLISH_NOW,
    publish_now,
)
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from tests.test_da_check_impact import ADMIN, ui_form

NOTE = "Reworded the reason"


def test_g14_1_confirmed_publish_makes_the_version_at_once_with_no_draft(
    db_path, published_rulebook, tmp_path
):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")

    result = publish_now(db_path, "ui", form, 1, ADMIN, NOTE, confirmed=True, audit_dir=tmp_path)

    assert (result.kind, result.version_number) == (RESULT_SAVED, 2)
    assert get_active_version(db_path).change_note == NOTE
    assert read_draft(db_path) == {}
    assert not (db_path.parent / "da_rule_impact_reports").exists()
    events = read_admin_events(tmp_path)
    assert [e["kind"] for e in events] == ["rule_published"]
    assert "v2" in events[0]["text"] and "report none" in events[0]["text"]


def test_not_confirmed_asks_the_confirm_text_and_saves_nothing(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")

    result = publish_now(db_path, "ui", form, 1, ADMIN, NOTE)

    assert (result.kind, result.message) == (RESULT_ASK_PUBLISH_NOW, CONFIRM_TEXT.format(number=2))
    assert len(list_versions(db_path)) == 1


def test_g14_2_an_open_draft_refuses_publish_now(db_path, published_rulebook, tmp_path):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")
    check_impact_from_form(db_path, "ui", form, 1, ADMIN, NOTE)

    result = publish_now(db_path, "ui", form, 1, ADMIN, NOTE, confirmed=True, audit_dir=tmp_path)

    assert result.message == DRAFT_OPEN_TEXT == "Discard or publish the draft first."
    assert len(list_versions(db_path)) == 1


def test_short_note_and_other_tabs_are_refused(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")

    short = publish_now(db_path, "ui", form, 1, ADMIN, "too short", confirmed=True)
    other = publish_now(db_path, "build", {}, 1, ADMIN, NOTE, confirmed=True)

    assert short.kind == RESULT_REFUSED_NOTE
    assert other.kind == RESULT_PROBLEMS
    assert len(list_versions(db_path)) == 1


def test_it_refuses_the_same_bad_input_save_refuses(db_path, published_rulebook):
    bad = ui_form(published_rulebook.rulebook, severity="not-a-severity")

    saved = save_from_form(db_path, "ui", bad, 1, ADMIN, NOTE)
    now = publish_now(db_path, "ui", bad, 1, ADMIN, NOTE, confirmed=True)

    assert saved.kind == RESULT_PROBLEMS
    assert (now.kind, now.problems) == (saved.kind, saved.problems)
    assert len(list_versions(db_path)) == 1


def test_a_stale_base_version_is_refused_like_save(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="Newer words for this rule.")
    publish_now(db_path, "ui", form, 1, ADMIN, NOTE, confirmed=True)

    again = ui_form(published_rulebook.rulebook, why="Other words for this rule.")
    result = publish_now(db_path, "ui", again, 1, ADMIN, NOTE, confirmed=True)
    same = save_from_form(db_path, "ui", again, 1, ADMIN, NOTE)

    assert (result.kind, result.newest_version) == (same.kind, same.newest_version)
