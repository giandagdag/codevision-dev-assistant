"""Fix G42 E7: a scorecard build counts in the limit of parallel builds, and a developer's build
goes first. And a request of the scorecard never mixes with a developer's request of that number."""

import threading
import time
from types import SimpleNamespace

import pytest

from agents import da_build_runner as runner
from agents import da_safety_net_flow as net_flow
from agents.da_scorecard_space import Space, in_space
from db_table_functions.db_tbl_da_enhance import EnhanceError

NUMBER = "CVDA-2026-0001"  # the first number of every new database
SETTINGS = SimpleNamespace(db_path=None)  # only passed on: the rulebook is a stand-in


@pytest.fixture(autouse=True)
def one_slot(monkeypatch):
    """At most one build at once, and an empty queue before and after."""
    policy = SimpleNamespace(policy=SimpleNamespace(build_max_parallel=1))
    book = SimpleNamespace(rulebook=policy)
    monkeypatch.setattr(runner, "get_rulebook_for_request", lambda *_args: book)
    monkeypatch.setattr(runner, "WAIT_SECONDS", 0.02)
    yield
    runner.free_scorecard_slot()
    assert not runner.anything_going()


@pytest.fixture
def space(tmp_path):
    return Space(tmp_path, tmp_path / "log", tmp_path)


class Developer:
    """A developer's safety net on a thread of its own: it waits for a slot and then for `go_on`."""

    def __init__(self):
        self.has_slot, self.go_on = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        with net_flow._one_at_a_time(SETTINGS, NUMBER):
            self.has_slot.set()
            self.go_on.wait(10)

    def wait_in_queue(self):
        deadline = time.monotonic() + 10
        while not runner._waiting and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runner._waiting

    def end(self):
        self.go_on.set()
        self.thread.join(10)
        assert not self.thread.is_alive()


def test_the_limit_holds_for_a_scorecard_build():
    assert runner.take_scorecard_slot(1)
    assert runner.active_count() == 1 and runner.anything_going()
    assert not runner.take_scorecard_slot(1)
    runner.free_scorecard_slot()
    assert not runner.anything_going()


def test_a_developer_who_works_keeps_the_scorecard_out():
    developer = Developer()
    assert developer.has_slot.wait(10)
    assert not runner.take_scorecard_slot(1)
    assert runner.take_scorecard_slot(2)  # a free slot, and nobody waits
    developer.end()


def test_a_developer_who_came_later_goes_first():
    assert runner.take_scorecard_slot(1)
    developer = Developer()
    developer.wait_in_queue()
    assert not developer.has_slot.is_set()  # with a limit of 1 he waits until that build ends
    assert not runner.take_scorecard_slot(5)  # somebody waits, so not even a free slot is taken
    runner.free_scorecard_slot()
    assert developer.has_slot.wait(10)
    developer.end()


def test_the_same_request_number_in_two_databases_does_not_mix(space):
    with in_space(space), net_flow._one_at_a_time(SETTINGS, NUMBER):
        assert not net_flow.is_safety_net_running(NUMBER)  # the developer sees nothing of it
        assert runner.active_count() == 0  # the scorecard takes its slot by itself, once
        with pytest.raises(EnhanceError), net_flow._one_at_a_time(SETTINGS, NUMBER):
            pass
        developer = Developer()  # a new thread, so it is outside the scorecard's space
        assert developer.has_slot.wait(10)
        assert net_flow.is_safety_net_running(NUMBER)
        developer.end()
    assert net_flow._busy == set()
