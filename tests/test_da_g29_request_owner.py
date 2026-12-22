"""G29 step 9: only the owner changes a request; the server refuses anyone else (G29-12)."""

from types import SimpleNamespace

import pytest
from dash.exceptions import PreventUpdate

from agents import da_current_user
from agents.da_admin_audit import read_admin_events
from agents.da_request_owner import may_change, owner_of
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page
from callbacks.screen_callbacks import da_handoff_callbacks as handoff
from callbacks.screen_callbacks import da_question_popup_callbacks as popup
from callbacks.screen_callbacks import da_refine_callbacks as refine
from callbacks.screen_callbacks import da_workspace_callbacks as workspace
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_requests import create_request, get_request

pytestmark = pytest.mark.usefixtures("published_rulebook")

OWNER = "OWNER01"
OTHER = "DEV002"


def as_person(monkeypatch, tmp_path, lan_id, role="Developer"):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": "Some Person", "role": role}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))


def made_request(settings, owner=OWNER) -> str:
    return create_request(settings.db_path, "Add an expiry date", owner).request_id


def calls(s, rid):
    state = {"request_id": rid, "revision": 1, "refine": True, "build": True, "handoff": True,
             "approach": True, "refine_revision": 1}  # fmt: skip
    ctx = {"request_id": rid, "ws_revision": 1}
    return {
        "perform_action": lambda: page.perform_action(s, "send", "hi", state, 0),
        "perform_form": lambda: page.perform_form(s, ["a"], state, 0),
        "perform_finding_action": lambda: page.perform_finding_action(
            s, "accept:F-1", {}, state, 0
        ),
        "perform_mark": lambda: page.perform_mark(s, "c1", "x", state, 0),
        "perform_pick_confirm": lambda: page.perform_pick_confirm(s, [], {}, state, 0),
        "perform_scope_save": lambda: page.perform_scope_save(s, [], state, 0),
        "perform_switch_answer": lambda: page.perform_switch_answer(s, "x", state, 0),
        "run_refine": lambda: refine.run_refine(s, "send", state),
        "handle_refine_button": lambda: refine.handle_refine_button(
            s, {"index": "send"}, 1, state, 0
        ),
        "handle_conflict_pick": lambda: refine.handle_conflict_pick(
            s, {"path": "a", "conflict": "c", "choice": "mine"}, 1, state, 0
        ),
        "handle_add_case": lambda: refine.handle_add_case(s, {}, state, 0),
        "handle_describe": lambda: refine.handle_describe(s, 1, state),
        "handle_handoff_button": lambda: handoff.handle_handoff_button(
            s, {"index": "k"}, 1, state, 0
        ),
        "perform_popup": lambda: popup.perform_popup(s, "next", "o", "t", state, 0),
        "handle_workspace_event": lambda: workspace.handle_workspace_event(
            s, {"kind": "x"}, ctx, 0
        ),
        "finish_workspace_write": lambda: workspace.finish_workspace_write(
            s, {"a": 1}, {"kind": "build_write"}, ctx, 0
        ),
        "handle_where": lambda: page.handle_where([], state, 0),
    }


@pytest.mark.parametrize("name", list(calls(None, "x")))
def test_g29_12_someone_elses_request_is_refused_and_unchanged_and_audited(
    name, make_settings, monkeypatch, tmp_path
):
    settings = make_settings(developer_id=OTHER)
    rid = made_request(settings)
    before = get_request(settings.db_path, rid)
    as_person(monkeypatch, tmp_path, OTHER)
    monkeypatch.setattr(page, "get_settings", lambda: settings)
    monkeypatch.setattr(
        page, "ctx", SimpleNamespace(triggered_id={"path": "a"}, triggered=[{"value": "x"}])
    )

    with pytest.raises(PreventUpdate):
        calls(settings, rid)[name]()

    assert get_request(settings.db_path, rid) == before
    (row,) = [e for e in read_admin_events(tmp_path) if e["kind"] == "access_denied"]
    # two Refine handlers pass through run_refine, which holds the check for both
    action = "run_refine" if name in ("handle_refine_button", "handle_add_case") else name
    assert row["lan_id"] == OTHER and row["text"] == f"{action} on {rid}"


def test_g29_12_an_admin_is_a_viewer_on_someone_elses_request(make_settings, monkeypatch, tmp_path):
    settings = make_settings(admin_ids=("boss-01",), developer_id="boss-01")
    rid = made_request(settings)
    as_person(monkeypatch, tmp_path, "boss-01", role="Admin")

    assert not may_change(settings, rid)


def test_g29_12_the_owner_may_change_ignoring_case(make_settings, monkeypatch, tmp_path):
    settings = make_settings(developer_id=OWNER)
    rid = made_request(settings, owner="Owner01")
    as_person(monkeypatch, tmp_path, "OWNER01")

    assert may_change(settings, rid) and owner_of(settings, rid) == "Owner01"


def test_g29_12_a_request_with_no_owner_is_nobodys_and_a_missing_one_passes(
    make_settings, monkeypatch, tmp_path
):
    settings = make_settings(developer_id=OTHER)
    rid = made_request(settings)
    with open_db(settings.db_path) as conn:  # old data: the saved owner is blank
        conn.execute("UPDATE da_requests SET developer_id = '' WHERE request_id = ?", (rid,))
    as_person(monkeypatch, tmp_path, OTHER)

    assert not may_change(settings, rid)
    assert may_change(settings, "CVDA-0000-0000")  # the engine answers "no such request"
    assert may_change(settings, None)  # a new request has no ID yet


def test_g29_12_with_the_test_switch_the_owner_path_is_unchanged(make_settings):
    settings = make_settings(developer_id=OWNER)
    rid = made_request(settings)

    assert may_change(settings, rid)
