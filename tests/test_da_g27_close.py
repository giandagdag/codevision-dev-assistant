"""Fix G27 step 3 and 4 end to end: a budget-end close that keeps round 2 (G27-4)."""

from datetime import UTC, datetime

import pytest

from agents import da_build_agent as agent
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents.da_test_report_view import get_report
from agents.da_tester_flow import get_build_view, get_tester_view
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_build import insert_build_file, read_latest_code
from layouts.da_build_panel import build_tab
from tests.da_build_play import chat, event_types, files_of, ready_with_workspace, rounds_of

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    return ready_with_workspace(settings)[0]


def _texts(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list | tuple):
        return [t for item in node for t in _texts(item)]
    return _texts(getattr(node, "children", None) or [])


def _budget_end(settings, request_id, monkeypatch, best):
    """Three failing rounds that do not stall, so the close is the budget-end one. The pure
    choice of the round is tested in test_da_g27_best_round.py; here it is set to `best`."""
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"always_fail"}))
    monkeypatch.setattr(loop._Run, "_stalled", lambda self: "")
    monkeypatch.setattr(loop._Run, "_exit_stalled", lambda self: "")
    monkeypatch.setattr(loop, "better_round", lambda rounds, reviews: best)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id) == "done"


def test_g27_4_a_budget_end_close_writes_the_best_round_and_every_screen_shows_it(
    settings, request_id, monkeypatch
):
    _budget_end(settings, request_id, monkeypatch, best=2)

    assert "best_round_written" in event_types(settings, request_id)
    said = " ".join(chat(settings, request_id, "assistant"))  # the line comes before the close text
    assert "Round 3 made it worse" in said and "I wrote round 2's code instead" in said
    assert [r.round for r in rounds_of(settings, request_id)] == [1, 2]  # round 3 is hidden
    view = get_tester_view(settings, request_id)
    assert view.worse_line.startswith("Round 3 made it worse")
    report = get_report(settings, request_id, 1)
    assert report["header"]["round"] == 2
    assert report["header"]["worse_line"] == view.worse_line
    texts = _texts(build_tab(get_build_view(settings, request_id)))
    assert view.worse_line in texts  # the Build tab names the worse round too
    # the code that gets written is round 2's: no newer path than round 2 is left
    with open_db(settings.db_path) as conn:
        latest = read_latest_code(conn, request_id, 1)
    round_2 = {f.path: f.fingerprint for f in files_of(settings, request_id, kind="code")
               if f.round == 2}  # fmt: skip
    assert {p: i.fingerprint for p, i in latest.items() if p in round_2} == round_2


def test_g27_a_file_first_added_in_round_3_is_not_in_the_written_code(
    settings, request_id, monkeypatch
):
    _budget_end(settings, request_id, monkeypatch, best=2)
    code = [f for f in files_of(settings, request_id, kind="code") if f.round == 2]
    extra = code[0].model_copy(update={"round": 3, "path": "src/only_in_round_3.py"})
    with open_db(settings.db_path) as conn:
        insert_build_file(conn, extra, datetime(2026, 12, 20, tzinfo=UTC))
        latest = read_latest_code(conn, request_id, 1)
    assert "src/only_in_round_3.py" not in latest
    assert {f.path for f in code} <= set(latest)


def test_g27_a_round_3_only_file_leaves_the_loops_code_at_the_close(
    settings, request_id, monkeypatch
):
    """The line in `_keep_best_round` that drops paths first added after the best round."""
    original = loop._Run._keep_best_round
    seen = {}

    def with_extra(self, tx):
        code = next(f for f in self.inp.code.values())
        extra = code.model_copy(update={"round": 3, "path": "src/only_in_round_3.py"})
        self.inp.code[extra.path] = insert_build_file(tx.conn, extra, tx.now)
        original(self, tx)
        seen["paths"] = set(self.inp.code)

    monkeypatch.setattr(loop._Run, "_keep_best_round", with_extra)
    _budget_end(settings, request_id, monkeypatch, best=2)
    assert seen["paths"] and "src/only_in_round_3.py" not in seen["paths"]


def test_g27_5_when_the_last_round_is_the_best_nothing_is_kept_back(
    settings, request_id, monkeypatch
):
    _budget_end(settings, request_id, monkeypatch, best=None)

    assert "best_round_written" not in event_types(settings, request_id)
    assert [r.round for r in rounds_of(settings, request_id)] == [1, 2, 3]
    assert get_tester_view(settings, request_id).worse_line == ""
    assert not get_report(settings, request_id, 1)["header"]["worse_line"]
