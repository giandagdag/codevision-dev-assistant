"""G29 step 8: every Admin and Inbox action refuses a Developer session (S-2, A-7, G29-13)."""

import re
from pathlib import Path

import pytest
from dash.exceptions import PreventUpdate

from agents import da_current_user
from agents.da_admin_audit import read_admin_events
from agents.da_current_user import NotAdmin
from agents.da_request_search import everyone_rows
from agents.da_senior_actions import SeniorActionError
from agents.da_users_actions import run_user_action
from callbacks.screen_callbacks import (
    da_admin_arch_callbacks as arch,
)
from callbacks.screen_callbacks import (
    da_admin_builds_callbacks as builds,
)
from callbacks.screen_callbacks import (
    da_admin_draft_callbacks as draft,
)
from callbacks.screen_callbacks import (
    da_admin_page_callbacks as page,
)
from callbacks.screen_callbacks import (
    da_admin_scorecard_callbacks as scorecard,
)
from callbacks.screen_callbacks import (
    da_admin_tag_history_callbacks as tags,
)
from callbacks.screen_callbacks import da_admin_users_callbacks as users
from callbacks.screen_callbacks import (
    da_developer_assistant_page_callbacks as home,
)
from callbacks.screen_callbacks.da_inbox_page_callbacks import MODE_TAKE_OVER, run_senior_action

SRC = Path(__file__).resolve().parents[1] / "src"
REFUSED = (PreventUpdate, NotAdmin, SeniorActionError)


def as_developer(monkeypatch, tmp_path, lan_id="DEV002"):
    """A signed-in Developer (session role), with the admin audit in a temp folder."""
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": "Dev Two", "role": "Developer"}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))


def calls(s):
    triggered = {"rid": "CVDA-1", "action": "x"}
    return {
        "page.run_action": lambda: page.run_action(
            s, "t", {"type": "adm-act", "action": "a"}, {}, "", None
        ),
        "page.run_queue_action": lambda: page.run_queue_action(s, {}, {}, {}, None),
        "page.rebuild_action": lambda: page.rebuild_action(s, "go"),
        "page.run_history_action": lambda: page.run_history_action(s, {"action": "x"}, None),
        "page.installed_list_action": lambda: page.installed_list_action(s, "", False),
        "page.python_line_action": lambda: page.python_line_action(s),
        "page.sandbox_lock_action": lambda: page.sandbox_lock_action(s),
        "page.sonar_refresh_action":lambda: page.sonar_refresh_action(s, 1),
        "page.refresh_overview": lambda: page.refresh_overview(s, page.TAB_OVERVIEW),
        "page.open_tab_body": lambda: page.open_tab_body(s, "charter", ["charter"]),
        "page.change_window":lambda: page.change_window(s, "7"),
        "page.stopped_action": lambda: page.stopped_action(s, triggered, {}),
        "page.filtered_catalog": lambda: page.filtered_catalog(s, "", False),
        "page.catalog_search": lambda: page.catalog_search(s, "", False),
        "page.catalog_for_module": lambda: page.catalog_for_module(s, "a/b"),
        "page.agents_view": lambda: page.agents_view(s, ""),
        "page.agents_search": lambda: page.agents_search(s, "rate"),
        "page.pick_rule": lambda: page.pick_rule(s, "R1"),
        "page.open_coding_edit": lambda: page.open_coding_edit(s),
        "page.codes_for_modules": lambda: page.codes_for_modules(s, [], []),
        "page.modules_table_for": lambda: page.modules_table_for(s, "t", "", False, False, []),
        "page.pattern_hint": lambda: page.pattern_hint(s, "x"),
        "page.stop_from_bar": lambda: page.stop_from_bar(s),
        "page.redraw_overview_after_job": lambda: page.redraw_overview_after_job(s, {"n": 1}, []),
        "page.redraw_catalog_after_job": lambda: page.redraw_catalog_after_job(
            s, {"n": 1}, "", False, []
        ),
        "arch.run_action": lambda: arch.run_action(s),
        "arch.pdf_action": lambda: arch.pdf_action(s),
        "builds.use_build": lambda: builds.use_build(s, "1"),
        "tags.restore_action": lambda: tags.restore_action(s, "1"),
        "tags.try_action": lambda: tags.try_action(s, "a.py"),
        "draft.check_impact": lambda: draft.check_impact(s, "t", {}, "", 1, None, None),
        "draft.draft_action": lambda: draft.draft_action(s, "t", "x", {}, "", 1, None, None),
        "draft._publish_now": lambda: draft._publish_now(s, "t", "x", {}, "", 1, None, None),
        "draft.impact_download": lambda: draft.impact_download(s, "r"),
        "draft.open_draft_for": lambda: draft.open_draft_for(s, "t"),
        "home.assign_owner_by": lambda: home.assign_owner_by(s, "CVDA-2026-0001", "DEV002"),
        "home.everyone_rows": lambda: everyone_rows(s),
        "users.run_user_action": lambda: run_user_action(s, "approve", "DEE001"),
        "users.draw_users": lambda: users.draw_users(s, "users", "", "all"),
        "users.open_confirm": lambda: users.open_confirm(s, "approve", "DEE001"),
        "users.confirm_action": lambda: users.confirm_action(
            s, {"action": "approve", "lan_id": "DEE001", "name": "x"}, "", "", ""
        ),
        "scorecard.draw_scorecard": lambda: scorecard.draw_scorecard(s, "scorecard"),
        "scorecard.ask_to_start": lambda: scorecard.ask_to_start(s),
        "scorecard.start_run": lambda: scorecard.start_run(s),
        "scorecard.stop_run": lambda: scorecard.stop_run(s),
        "scorecard.look_at_progress": lambda: scorecard.look_at_progress(s),
        "scorecard.pdf_action": lambda: scorecard.pdf_action(s, None, None),
        "scorecard.set_by_hand": lambda: scorecard.set_by_hand(
            s, {"run": "run-20261227-020000", "number": 1, "attempt": 1, "passed": 1}, {}
        ),
        "inbox.run_senior_action": lambda: run_senior_action(
            s, MODE_TAKE_OVER, {"escalation_id": 1, "revision": 1, "request_id": "R"}, "DEV002"
        ),
    }


@pytest.mark.parametrize("name", list(calls(None)))
def test_g29_13_a_developer_session_is_refused(name, make_settings, monkeypatch, tmp_path):
    settings = make_settings(admin_ids=("boss-01",), developer_id="DEV002")
    as_developer(monkeypatch, tmp_path)
    with pytest.raises(REFUSED):
        calls(settings)[name]()


def test_g29_13_a_refusal_goes_into_the_admin_audit_with_the_lan_id(
    make_settings, monkeypatch, tmp_path
):
    settings = make_settings(admin_ids=("boss-01",), developer_id="DEV002")
    as_developer(monkeypatch, tmp_path)
    with pytest.raises(PreventUpdate):
        page.change_window(settings, "7")
    (row,) = [e for e in read_admin_events(tmp_path) if e["kind"] == "access_denied"]
    assert row["lan_id"] == "DEV002" and row["text"] == "change_window"


def test_g29_13_an_admin_session_is_let_through(
    make_settings, published_rulebook, monkeypatch, tmp_path
):
    settings = make_settings(admin_ids=("boss-01",), developer_id="boss-01")
    as_developer(monkeypatch, tmp_path, "boss-01")
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: {
        "lan_id": "boss-01", "name": "Boss", "role": "Admin"})
    assert page.pattern_hint(settings, "") is not None  # no refusal


def test_g29_13_no_gate_in_the_callback_files_still_asks_the_settings_developer():
    files = (SRC / "callbacks" / "screen_callbacks").glob("da_admin_*callbacks.py")
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"is_admin\(settings,\s*settings\.developer_id\)", text), path.name
        assert "is_admin(" not in text, path.name  # the role is the session's (D3b)
