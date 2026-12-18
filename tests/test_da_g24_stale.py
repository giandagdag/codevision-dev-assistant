"""Fix G24 V4 and V5 (G24-7): no "reload" line, no double submit. Called at callback level."""

import pytest
from dash import no_update

from agents import da_refine_actions as actions
from agents import da_refine_lanes as lanes
from agents.da_ai_lock import AiBusyError
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from callbacks.screen_callbacks import da_refine_callbacks as rcb
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_refine import read_all_records
from db_table_functions.db_tbl_da_understand import STALE_MESSAGE
from layouts import da_developer_assistant_page as page
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests.da_build_play import chat
from tests.da_refine_play import lane_reply, rev, written_request
from tests.da_stub_client import StubClient
from tests.da_tree import by_id
from tests.test_da_refine_lanes import CHANGE_AND_ADD

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def request_id(settings):
    request_id, _ = written_request(settings)
    lanes.suggest(
        settings, request_id, "Reject big files", rev(settings, request_id),
        StubClient(lane_reply("requirement")),
    )  # fmt: skip
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient(CHANGE_AND_ADD))
    return request_id


def blocking(monkeypatch, on=True):
    """The rule check finds one blocking conflict (or none)."""

    def check(settings, request_id, record, client):
        conflict = RuleConflict("AC-2", "CV-PY-003", "Not plain", "x", "", "", "must_fix")
        return {"check_conflicts": [conflict] if on else [], "check_gaps": [],
                "check_failed": False, "pending_record": record}  # fmt: skip

    monkeypatch.setattr(lanes, "check_record", check)


def screen_state(request_id):
    return dict(by_id(cb.show_page(f"?request={request_id}", 0), page.STATE_ID).data)


def confirm(settings, state, refresh=0):
    trigger = {"type": page.REFINE_TYPE, "index": "confirm_v2"}
    return rcb.handle_refine_button(settings, trigger, 1, state, refresh)


def test_g24_7_a_blocked_confirm_redraws_and_the_next_click_is_not_out_of_date(
    settings, request_id, monkeypatch
):
    blocking(monkeypatch)
    first = confirm(settings, screen_state(request_id))

    assert first == (1, "")  # redrawn, no red text
    assert [c.rule for c in lanes.get_refine_state(settings, request_id).check_conflicts] == [
        "CV-PY-003"
    ]
    blocking(monkeypatch, on=False)
    second = confirm(settings, screen_state(request_id), 1)  # the redrawn screen's revision

    assert second[0] == 2 and STALE_MESSAGE not in second[1]
    assert lanes.get_refine_state(settings, request_id).step != "req_checkpoint"


def test_g24_7_an_older_screen_is_redrawn_with_the_one_line(settings, request_id, monkeypatch):
    old = screen_state(request_id)
    blocking(monkeypatch)
    confirm(settings, screen_state(request_id))  # saves the check result: the server moved on

    result = confirm(settings, old)  # the old screen presses Confirm v2 again

    assert result == (1, "")
    assert chat(settings, request_id, "assistant")[-1] == lanes.OUT_OF_DATE_LINE
    assert STALE_MESSAGE not in " ".join(chat(settings, request_id, "assistant"))


def test_g24_8_a_double_click_after_the_version_is_saved_says_nothing(
    settings, request_id, monkeypatch
):
    blocking(monkeypatch, on=False)
    old = screen_state(request_id)
    confirm(settings, old)  # v2 saved, Discover has started on it
    said = len(chat(settings, request_id, "assistant"))

    result = confirm(settings, old)  # the second click of the double click

    assert result == (1, "")
    assert len(chat(settings, request_id, "assistant")) == said  # no line, no error
    with open_db(settings.db_path) as conn:
        assert len(read_all_records(conn, request_id)) == 2  # one v2, not two


def test_g24_8_the_engine_ignores_a_second_confirm_of_the_same_version(
    settings, request_id, monkeypatch
):
    blocking(monkeypatch, on=False)
    lanes.confirm_revision(settings, request_id, rev(settings, request_id))
    before = lanes.get_refine_state(settings, request_id)

    again = lanes.confirm_revision(settings, request_id, rev(settings, request_id))

    assert again.step == "req_discover" == before.step and again.revision == before.revision


def test_g24_m1_a_blocked_confirm_chains_nothing_and_shows_no_message(
    settings, request_id, monkeypatch
):
    blocking(monkeypatch)

    outcome = actions.perform_refine(settings, "confirm_v2", request_id, rev(settings, request_id))

    assert outcome == actions.Outcome()
    assert lanes.get_refine_state(settings, request_id).step == "req_checkpoint"


def test_g24_7_no_refine_file_has_screen_text_that_asks_for_a_reload():
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "src"
    files = [*src.glob("agents/da_refine_*.py"), *src.glob("callbacks/**/da_refine_*.py"),
             *src.glob("layouts/da_refine_*.py")]  # fmt: skip
    texts = {f.name: f.read_text(encoding="utf-8").lower() for f in files}
    assert texts and not [name for name, text in texts.items() if "reload" in text]


def test_g24_s1_a_second_confirm_while_one_runs_is_a_quiet_no_op(settings, request_id, monkeypatch):
    def busy(*args, **kwargs):
        raise AiBusyError("busy")

    monkeypatch.setattr(rcb, "run_refine", busy)
    state = screen_state(request_id)

    assert confirm(settings, state) == (no_update, no_update)
    other = {"type": page.REFINE_TYPE, "index": "cancel"}
    assert rcb.handle_refine_button(settings, other, 1, state, 0) == (no_update, "busy")
