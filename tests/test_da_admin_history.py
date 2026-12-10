"""Version history on the Admin screen (plain functions, no browser): tests 11-33 and 11-37."""

from agents.da_rule_impact_job import report_files
from callbacks.screen_callbacks.da_admin_page_callbacks import run_history_action
from db_table_functions.db_tbl_da_requests import create_request
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    restore_version,
    save_new_version,
)
from tests.test_da_admin_page import all_text

ADMIN = "admin-0001"


def settings_for(make_settings):
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


def click(action, version=0):
    return {"type": "adm-hist", "action": action, "version": version}


def with_rounds(rulebook, value):
    policy = rulebook.policy.model_copy(update={"build_max_rounds": value})
    return rulebook.model_copy(update={"policy": policy})


def make_three_versions(settings, seed_rulebook):
    first = create_request(settings.db_path, "First pinned", "dev-0001")
    second = create_request(settings.db_path, "Second pinned", "dev-0002")
    save_new_version(settings.db_path, with_rounds(seed_rulebook, 4), 1, ADMIN, "Rounds four")
    save_new_version(settings.db_path, with_rounds(seed_rulebook, 5), 2, ADMIN, "Rounds five")
    return first, second


def test_timeline_is_newest_first_with_pins_and_the_active_mark(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    first, second = make_three_versions(settings, seed_rulebook)

    text = all_text(run_history_action(settings, click("cancel"), None))

    assert text.index("v3 ") < text.index("v2 ") < text.index("v1 ")
    assert text.count("Active") == 1  # one tag on the timeline (the version is in the header)
    assert "2 requests pinned" in text
    assert first.request_id in text and second.request_id in text
    assert "Restore v2" in text  # one Restore, in the side panel of the selected version


def test_side_panel_shows_plain_diff_pinned_requests_and_restore(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)

    content = run_history_action(settings, click("view", 2), None)

    text = all_text(content)
    assert "What changed in v2" in text
    assert "Build and test: 1 changed (Max fix rounds)" in text  # G12-7: a summary line
    assert "+ Max fix rounds" not in text and "− Max fix rounds" not in text  # no +/- list
    assert "Saved by admin-0001" in text and "Note: Rounds four" in text
    assert "build_max_rounds" not in text.split("What changed in v2")[1].split("Requests")[0]
    assert "Requests pinned" in text
    assert "Restore v2" in text


def test_restore_dialog_says_what_happens_to_versions(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)

    text = all_text(run_history_action(settings, click("restore", 1), None))

    assert "v4 becomes active for new requests. Requests in progress keep their version." in text
    assert "v3 stays in history." in text


def test_clicking_a_timeline_row_shows_what_that_version_changed(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)

    content = run_history_action(settings, click("view", 3), None)

    text = all_text(content)
    assert "What changed in v3" in text
    assert "Max fix rounds" in text
    assert "build_max_rounds" not in text  # AF-2: plain words only
    assert "From" not in text and "Compare" not in text  # the number boxes are gone


def test_timeline_dots_and_tags(make_settings, seed_rulebook, published_rulebook):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)
    restored = restore_version(settings.db_path, 1, ADMIN, "Restored from v1")

    text = all_text(run_history_action(settings, click("cancel"), None))

    assert text.index(f"v{restored.version_number} ") < text.index("v3 ")
    assert text.count("Restored from v1") == 2  # the change note and the tag
    assert text.count("Active") == 1


def test_restore_asks_first_with_the_note_filled_in_and_writes_nothing(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)

    text = all_text(run_history_action(settings, click("restore", 1), None))

    assert "Restore v1 as a new version?" in text
    assert "Restored from v1" in text
    assert get_active_version(settings.db_path).version_number == 3


def test_confirmed_restore_of_v1_makes_v4(make_settings, seed_rulebook, published_rulebook):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)

    content = run_history_action(settings, click("confirm", 1), "Restored from v1")

    active = get_active_version(settings.db_path)
    assert active.version_number == 4
    assert active.restored_from == 1
    text = all_text(content)
    assert "Saved as v4" in text
    assert "Restored from v1" in text


def test_restoring_the_active_version_shows_the_phase_1_refusal(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)

    content = run_history_action(settings, click("confirm", 3), "Restored from v3")

    assert "already the active version" in all_text(content)
    assert get_active_version(settings.db_path).version_number == 3


def test_h18_a_version_published_with_a_report_shows_the_impact_report_button(
    make_settings, seed_rulebook, published_rulebook
):
    settings = settings_for(make_settings)
    make_three_versions(settings, seed_rulebook)
    json_file, pdf_file = report_files(settings.db_path, "abc")
    json_file.parent.mkdir(parents=True)
    json_file.write_text('{"base_version": 1, "draft_id": "abc", "published_version": 2}')
    pdf_file.write_bytes(b"%PDF")

    text = all_text(run_history_action(settings, click("view", 2), None))
    other = all_text(run_history_action(settings, click("view", 1), None))

    assert "Impact report" in text and "Impact report" not in other
