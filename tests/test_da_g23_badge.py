"""Fix G23 S1 (G23-10): the "No code is written yet" badge is hidden once a build wrote files."""

import pytest

from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents import da_workspace_flow as workspace_flow
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from db_table_functions.da_db import open_db
from tests.da_build_play import ready_with_workspace
from tests.da_tree import by_id

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def badge(request_id):
    return by_id(cb.show_page(f"?request={request_id}", 0), "da-code-badge")


def test_g23_10_the_badge_shows_before_a_write_and_stays_hidden_after_it(settings):
    request_id, folder = ready_with_workspace(settings)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id)
    assert not workspace_flow.code_ever_written(settings, request_id)
    assert badge(request_id) is not None  # built, nothing in the folder yet

    job = flow.prepare_write(settings, request_id, flow.get_revision(settings, request_id))
    flow.save_write(
        settings, request_id, folder.run_job(job), flow.get_revision(settings, request_id)
    )

    assert workspace_flow.code_ever_written(settings, request_id)
    assert badge(request_id) is None


def test_g23_10_a_later_reset_of_the_write_state_does_not_bring_the_badge_back(settings):
    request_id, folder = ready_with_workspace(settings)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id)
    job = flow.prepare_write(settings, request_id, flow.get_revision(settings, request_id))
    flow.save_write(
        settings, request_id, folder.run_job(job), flow.get_revision(settings, request_id)
    )
    with open_db(settings.db_path) as conn:  # what a refine or a rebuild close does
        conn.execute(
            "UPDATE da_build_state SET state = json_set(state, '$.write_state', 'not_written')"
        )
        conn.commit()

    assert flow.get_state(settings, request_id).write_state == "not_written"
    assert badge(request_id) is None


def test_the_senior_inbox_page_hides_the_badge_after_a_write_too(settings):
    from callbacks.screen_callbacks import da_inbox_page_callbacks as inbox

    request_id, folder = ready_with_workspace(settings)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id)
    assert by_id(inbox._draw(settings, request_id), "da-code-badge") is not None
    job = flow.prepare_write(settings, request_id, flow.get_revision(settings, request_id))
    flow.save_write(
        settings, request_id, folder.run_job(job), flow.get_revision(settings, request_id)
    )

    assert by_id(inbox._draw(settings, request_id), "da-code-badge") is None


def test_a_workspace_with_no_build_yet_shows_the_badge(settings):
    request_id, _ = ready_with_workspace(settings)

    assert not workspace_flow.code_ever_written(settings, request_id)
    assert badge(request_id) is not None
