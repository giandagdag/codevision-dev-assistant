"""Fix G17 step 6: the Part C screens (C-S1, C-S1b, C-S2, C-S3) and when Restore shows (C5).
"""

import pytest

from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents import da_handoff_flow as hflow
from agents import da_refine_actions as actions
from agents import da_refine_flow as rflow
from agents import da_refine_lanes as lanes
from agents import da_tester_flow as tester_flow
from agents.da_handoff_screen import CS1, CS2, CS3, handoff_state_of
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from pydantic_classes.da_handoff_models import Blocker
from tests.da_build_play import MODIFY, chat, request_status
from tests.da_refine_play import written_request
from tests.da_tree import all_text, components
from tests.da_workspace_play import facts_of

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def labels_of(request_id) -> list[str]:
    tree = cb.show_page(f"?request={request_id}", 0)
    found = []
    for button in components(tree, "Button"):
        bar_id = getattr(button, "id", None)
        if isinstance(bar_id, dict) or (isinstance(bar_id, str) and bar_id.startswith("ws-")):
            found.append(all_text(button))
    return found


def edit_and_rescan(settings, request_id, folder, text):
    folder.edit(MODIFY, text)
    rflow.rescan(
        settings, request_id, facts_of(settings, request_id, folder),
        flow.get_revision(settings, request_id),
    )


def run_check(settings, request_id):
    revision = flow.get_revision(settings, request_id)
    actions.perform_refine(
        settings, "check_edits", request_id, lanes.get_refine_revision(settings, request_id),
        build_revision=revision,
    )
    assert loop.run_build(settings, request_id) == "done"


def test_the_screen_rule_puts_edits_first_then_open_fixes_then_ready():
    blocker = Blocker(kind="should_fix", finding_id="F-1", text="x")
    assert handoff_state_of([blocker], True, "READY_FOR_REVIEW") == CS3
    assert handoff_state_of([blocker], False, "READY_FOR_REVIEW") == CS1
    assert handoff_state_of([], False, "NOT_PASSING") == CS1
    assert handoff_state_of([], False, "READY_FOR_REVIEW") == CS2


def test_the_locked_line_names_the_open_items():
    should = [Blocker(kind="should_fix", finding_id=f"F-{n}", text="x") for n in (1, 2)]
    must = [Blocker(kind="must_fix", finding_id="F-1", text="x")]
    assert hflow.unlock_line(should) == "Handoff unlocks when F-1 and F-2 are fixed or accepted."
    assert hflow.unlock_line(must) == "Handoff unlocks when F-1 is fixed."
    label = [Blocker(kind="label", text="The label is Not passing.")]
    assert hflow.unlock_line(label) == "The label is Not passing."


def test_g17_7_the_first_build_with_open_fixes_offers_rescan_and_help_only(settings):
    request_id, _ = written_request(settings)

    labels = labels_of(request_id)
    tree = cb.show_page(f"?request={request_id}", 0)

    assert "Re-scan" in labels and "Get help" in labels
    assert "Ready for handoff" not in labels
    assert "Restore an earlier version" not in labels
    assert "Handoff unlocks when F-" in all_text(tree)


def test_g17_9_edits_found_offers_run_tests_and_discard_only(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "# my note\n" + folder.files[MODIFY])

    labels = labels_of(request_id)

    assert [name for name in labels if name in {
        "Re-scan", "Run tests on my changes", "Discard my changes", "Restore an earlier version",
        "Ready for handoff", "Get help",
    }] == ["Run tests on my changes", "Discard my changes", "Get help"]
    assert f"I found your edits in {MODIFY}" in all_text(
        cb.show_page(f"?request={request_id}", 0)
    )


def test_g17_24_after_his_failed_edit_the_five_buttons_and_one_line(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "def validate(path):\n    return False\n")
    run_check(settings, request_id)
    assert request_status(settings, request_id) == "NOT_PASSING"

    box = actions.get_refine_bar(settings, request_id)
    labels = labels_of(request_id)

    assert [name for name in labels if name != "Allow folder access"][:5] == [
        "Re-scan", "Fix my edit", "My edit is right, the requirement was wrong",
        "Restore an earlier version", "Get help",
    ]
    assert "I'll fix it myself" not in labels
    assert box.note == hflow.NOT_PASSING_LINE  # the tests failed: the existing line, one line only


def test_g17_9_a_new_edit_after_a_failed_run_is_c_s3_without_the_fix_buttons(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "def validate(path):\n    return False\n")
    run_check(settings, request_id)
    assert request_status(settings, request_id) == "NOT_PASSING"
    edit_and_rescan(settings, request_id, folder, "def validate(path):\n    return None\n")

    labels = labels_of(request_id)

    assert "Fix my edit" not in labels
    assert "My edit is right, the requirement was wrong" not in labels
    assert "Run tests on my changes" in labels and "Discard my changes" in labels


def test_c5_restore_shows_after_his_edit_and_stays_after_a_restore(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "# my note\n" + folder.files[MODIFY])
    run_check(settings, request_id)
    assert "Restore an earlier version" in labels_of(request_id)

    # a restore writes no new build number, so the newest tested version is still his check run
    rev = flow.get_revision(settings, request_id)
    job = rflow.prepare_restore(settings, request_id, 1, rev)
    report = folder.run_job(job)
    rflow.save_restore(settings, request_id, 1, report, rev, "restore")

    assert "Restore an earlier version" in labels_of(request_id)


def accept_all_should_fixes(settings, request_id):
    for row in tester_flow.get_tester_view(settings, request_id).rows:
        if row.state == "open" and row.finding.severity == "should_fix":
            tester_flow.accept_finding(
                settings, request_id, flow.get_revision(settings, request_id),
                row.finding.finding_id, "Made-up reason: the team agreed to leave this as it is.",
            )


def test_g17_8_a_rescan_with_no_edit_says_no_changes_made_and_stays_in_c_s1(settings):
    request_id, folder = written_request(settings)

    rflow.rescan(
        settings, request_id, facts_of(settings, request_id, folder),
        flow.get_revision(settings, request_id),
    )

    assert rflow.NO_CHANGES_MADE_LINE == "No changes made. I only read the planned files."
    assert chat(settings, request_id, "assistant")[-1] == rflow.NO_CHANGES_MADE_LINE
    assert "Re-scan" in labels_of(request_id)


def test_g17_10_a_clean_run_gives_c_s2_and_does_not_hand_off(settings):
    request_id, folder = written_request(settings)
    accept_all_should_fixes(settings, request_id)
    edit_and_rescan(settings, request_id, folder, "# my note\n" + folder.files[MODIFY])
    run_check(settings, request_id)

    labels = labels_of(request_id)

    assert request_status(settings, request_id) == "READY_FOR_REVIEW"  # not handed off
    assert "Ready for handoff" in labels and "Restore an earlier version" in labels
    assert "Re-scan" not in labels


def click_ready(settings, request_id, folder, mode="picker"):
    """The one Ready for handoff click: the browser reads the folder, the server does the rest."""
    from agents import da_handoff_flow as hflow_
    from callbacks.screen_callbacks import da_workspace_callbacks as wcb

    ctx = {
        "request_id": request_id,
        "ws_revision": 0,
        "handoff_revision": hflow_.get_handoff_view(settings, request_id).state.revision,
        "build_revision": flow.get_revision(settings, request_id),
        "mode": mode,
    }
    facts = facts_of(settings, request_id, folder)
    event = {"kind": "handoff_facts", "facts": facts.model_dump(mode="json")}
    return wcb.handle_workspace_event(settings, event, ctx, 0)


OLD_WORDS = ("Check my folder", "Check my edits", "Undo my edits", "I'll fix it myself")


def test_g17_15_ready_finds_his_edit_then_run_tests_then_a_second_ready_hands_off(settings):
    request_id, folder = written_request(settings)
    accept_all_should_fixes(settings, request_id)
    assert "Ready for handoff" in labels_of(request_id)  # C-S2
    folder.edit(MODIFY, "# my note\n" + folder.files[MODIFY])

    click_ready(settings, request_id, folder)  # a difference: his edit is saved, not handed off

    assert request_status(settings, request_id) == "READY_FOR_REVIEW"
    assert f"differs from the last test: {MODIFY}" in chat(settings, request_id, "assistant")[-1]
    labels = labels_of(request_id)
    assert "Run tests on my changes" in labels and "Ready for handoff" not in labels
    run_check(settings, request_id)
    assert "Ready for handoff" in labels_of(request_id)  # C-S2 again

    click_ready(settings, request_id, folder)  # the folder is what was tested now

    assert request_status(settings, request_id) == "HANDED_OFF"


def test_g17_21_no_old_word_is_on_the_page_in_any_state(settings):
    request_id, folder = written_request(settings)
    seen = [all_text(cb.show_page(f"?request={request_id}", 0))]  # C-S1
    accept_all_should_fixes(settings, request_id)
    seen.append(all_text(cb.show_page(f"?request={request_id}", 0)))  # C-S2
    edit_and_rescan(settings, request_id, folder, "# my note\n" + folder.files[MODIFY])
    seen.append(all_text(cb.show_page(f"?request={request_id}", 0)))  # C-S3

    for text in seen:
        assert not [word for word in OLD_WORDS if word in text]


def test_c5_restore_shows_after_a_lane_rebuild(settings):
    request_id, folder = written_request(settings)
    go = lambda key, text="": actions.perform_refine(  # noqa: E731
        settings, key, request_id, lanes.get_refine_revision(settings, request_id), text,
        build_revision=flow.get_revision(settings, request_id),
    )
    go("send", "The upload is wrong")
    go("lane_bug")
    go("repro_yes")
    assert loop.run_build(settings, request_id, build_number=2) == "done"
    job = flow.prepare_write(settings, request_id, flow.get_revision(settings, request_id))
    flow.save_write(  # the bar (and Restore) shows once the rebuilt files are in his folder
        settings, request_id, folder.run_job(job), flow.get_revision(settings, request_id)
    )

    assert "Restore an earlier version" in labels_of(request_id)


def test_g17_11_tests_pass_but_the_review_keeps_a_fix_open_gives_c_s1_with_restore(
    settings, monkeypatch
):
    from tests.da_old_shapes import passing_check_with_a_must_fix

    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)

    labels = labels_of(request_id)

    assert "Ready for handoff" not in labels  # an open fix still blocks Handoff (C-S1b)
    assert "My edit is right, the requirement was wrong" in labels
    assert "Restore an earlier version" in labels


def test_ready_with_a_missing_planned_file_does_not_point_to_buttons_that_are_not_there(settings):
    request_id, folder = written_request(settings)
    accept_all_should_fixes(settings, request_id)
    folder.files.pop(MODIFY)  # the planned file is gone from the folder

    click_ready(settings, request_id, folder)

    line = chat(settings, request_id, "assistant")[-1]
    assert MODIFY in line and "missing or too big" in line
    assert "Run tests" not in line and "discard" not in line
    assert request_status(settings, request_id) == "READY_FOR_REVIEW"


def test_an_open_restore_list_does_not_hide_discard_when_edits_are_found(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "# first\n" + folder.files[MODIFY])
    run_check(settings, request_id)  # a second tested version, so Restore has something to list
    revision = lanes.get_refine_revision(settings, request_id)
    actions.perform_refine(settings, "restore", request_id, revision)
    assert any(label.startswith("Restore build") for label in labels_of(request_id))

    edit_and_rescan(settings, request_id, folder, "# second\n" + folder.files[MODIFY])

    labels = labels_of(request_id)
    assert "Discard my changes" in labels
    assert not [label for label in labels if label.startswith("Restore build")]


def test_an_old_restore_list_does_not_come_back_after_run_tests(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "# first\n" + folder.files[MODIFY])
    run_check(settings, request_id)  # a second tested version
    actions.perform_refine(
        settings, "restore", request_id, lanes.get_refine_revision(settings, request_id)
    )
    edit_and_rescan(settings, request_id, folder, "# second\n" + folder.files[MODIFY])
    run_check(settings, request_id)

    labels = labels_of(request_id)

    assert not [label for label in labels if label.startswith("Restore build")]
    assert "Restore an earlier version" in labels


def test_g17_12_discard_names_the_file_and_puts_back_the_tested_text(settings):
    request_id, folder = written_request(settings)
    first = folder.files[MODIFY]
    edit_and_rescan(settings, request_id, folder, "# my note\n" + first)

    revision = lanes.get_refine_revision(settings, request_id)
    actions.perform_refine(settings, "restore_pick:1", request_id, revision)
    preview = rflow.restore_preview(settings, request_id, 1)
    assert f"`{MODIFY}`" in preview.warning and "stay saved on the server" in preview.warning
    rev = flow.get_revision(settings, request_id)
    report = folder.run_job(rflow.prepare_restore(settings, request_id, 1, rev))
    rflow.save_restore(settings, request_id, 1, report, rev, "restore")

    labels = labels_of(request_id)
    assert folder.files[MODIFY] == first
    assert "Re-scan" in labels and "Restore an earlier version" not in labels
    assert "Discard my changes" not in labels


def test_g17_12_cancel_on_the_discard_preview_changes_nothing(settings):
    request_id, folder = written_request(settings)
    edit_and_rescan(settings, request_id, folder, "# my note\n" + folder.files[MODIFY])
    mine = folder.files[MODIFY]
    revision = lanes.get_refine_revision(settings, request_id)
    actions.perform_refine(settings, "restore_pick:1", request_id, revision)

    revision = lanes.get_refine_revision(settings, request_id)
    actions.perform_refine(settings, "restore_cancel", request_id, revision)

    assert folder.files[MODIFY] == mine  # his edit is still there
    labels = labels_of(request_id)
    assert "Discard my changes" in labels and "Run tests on my changes" in labels


def test_g17_16_a_refused_permission_changes_nothing_and_the_browser_asks_first(settings):
    from dash.exceptions import PreventUpdate

    from callbacks.screen_callbacks import da_workspace_callbacks as wcb
    from web.da_workspace_bridge import workspace_script

    request_id, _ = written_request(settings)
    accept_all_should_fixes(settings, request_id)
    ctx = {"request_id": request_id, "ws_revision": 0, "build_revision": 1}

    with pytest.raises(PreventUpdate):  # the prompt was refused: no check, no handoff
        wcb.handle_workspace_event(settings, {"kind": "handoff_cancelled"}, ctx, 0)

    assert request_status(settings, request_id) == "READY_FOR_REVIEW"
    script = workspace_script()  # scan(ctx) is where the browser asks for permission
    start = script.index('key === "handoff_ready"')
    assert script.index("await scan(ctx)", start) < script.index('"handoff_facts"', start)


def test_g17_20_download_mode_asks_for_an_upload_and_an_equal_one_hands_off(settings):
    from agents.da_handoff_screen import make_handoff_box

    request_id, folder = written_request(settings)
    accept_all_should_fixes(settings, request_id)
    view = hflow.get_handoff_view(settings, request_id)
    box = make_handoff_box("READY_FOR_REVIEW", view, "download")
    assert box.hint == "Asks you to upload your folder."
    assert rflow.rescan_label("download") == "Upload folder to re-scan"

    click_ready(settings, request_id, folder, "download")  # an equal upload

    assert request_status(settings, request_id) == "HANDED_OFF"


def test_g17_20_a_different_upload_gives_c_s3(settings):
    request_id, folder = written_request(settings)
    accept_all_should_fixes(settings, request_id)
    folder.edit(MODIFY, "# changed\n" + folder.files[MODIFY])

    click_ready(settings, request_id, folder, "download")

    assert request_status(settings, request_id) == "READY_FOR_REVIEW"
    assert "Discard my changes" in labels_of(request_id)
