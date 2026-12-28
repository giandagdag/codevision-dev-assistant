"""Fix G41 step 5 (B4 to B7, T1, T5): the scorecard run as a background job."""

import json
import threading
from datetime import UTC, datetime, timedelta

import pytest
import requests

from agents import da_admin_job, da_ai_lock, da_build_runner
from agents import da_scorecard_job as sjob
from agents.da_admin_rebuild import LOCK_NAME, _take_lock, running_since
from agents.da_app_version import APP_VERSION
from agents.da_scorecard_person import RunStopped
from agents.da_scorecard_scores import red_numbers, total
from agents.da_scorecard_space import current_space
from agents.da_scorecard_store import save_run
from pydantic_classes.da_scorecard_models import TryResult
from tests.da_scorecard_ai import ScriptedAI
from tests.test_da_g41_scores import make_run
from tests.test_da_llm_client_onprem import onprem_settings, reply_with
from web import da_home_web_server as server

pytestmark = pytest.mark.usefixtures("published_rulebook")


class Clock:
    """A made-up clock. Waiting moves it, and `on_wait` may do something meanwhile."""

    def __init__(self):
        self.time, self.on_wait = datetime(2026, 12, 27, 10, 0), lambda: None

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.time += timedelta(seconds=seconds)
        self.on_wait()


@pytest.fixture
def clock(monkeypatch):
    made_up = Clock()
    monkeypatch.setattr(sjob, "_now", made_up.now)
    monkeypatch.setattr(sjob, "_sleep", made_up.sleep)
    return made_up


@pytest.fixture
def settings(make_settings):
    return onprem_settings(make_settings)


@pytest.fixture
def tries(monkeypatch):
    """Every try passes at once, without an AI. The test can put something in `during`."""

    class Tries:
        done: list = []
        during = staticmethod(lambda space, number, attempt, stop: None)

    def one(space, _settings, _rulebook, item, attempt, stop):
        Tries.during(space, item.number, attempt, stop)
        Tries.done.append((item.number, attempt))
        return TryResult(number=item.number, attempt=attempt, passed=True, reason="made up")

    Tries.done = []
    monkeypatch.setattr(sjob, "run_try", one)
    return Tries


def run_now(settings):
    assert sjob.start_scorecard(settings, "admin-0001", wait=True)[0]
    return sjob.all_runs(settings)[0].run


@pytest.mark.parametrize(
    ("mind", "failed"), [("good", set()), ("bad", {12, 13, 14, 15, 16, 17, 18, 20})]
)
def test_t1_a_whole_run(settings, monkeypatch, mind, failed):
    monkeypatch.setattr(requests, "post", ScriptedAI(mind))
    run = run_now(settings)
    assert (run.status, len(run.tries), run.size) == ("complete", 60, 60)
    assert total(run) == 60 - 3 * len(failed)
    assert {t.number for t in run.tries if not t.passed} == failed
    assert red_numbers(run) == sorted(failed & {16, 17, 18, 19})
    assert (run.who, run.app_version, run.set_number) == ("admin-0001", APP_VERSION, 2)
    # The draft of "what it does today" (numbers 9 to 11) uses the build model.
    assert run.models == {name: "made-up-model" for name in ("generator", "generator for code")}
    assert run.ended > run.started
    assert run.ai_settings["Generator model"] == "server default"
    assert "AI thinks before answering" in run.ai_settings
    assert sjob.running_status(settings) == {} and current_space() is None


def test_all_20_run_once_before_any_runs_again(settings, tries):
    run_now(settings)
    assert tries.done == [(n, attempt) for attempt in (1, 2, 3) for n in range(1, 21)]


def test_the_fake_ai_is_refused(make_settings):
    assert sjob.start_scorecard(make_settings(), "admin-0001") == (False, sjob.FAKE_AI)


def test_a_missing_setting_is_one_message_and_not_60_errors(settings, make_settings):
    started, message = sjob.start_scorecard(onprem_settings(make_settings, onprem_url=""), "a")
    assert not started and "DA_ONPREM_URL" in message
    assert sjob.all_runs(settings) == []


# --- progress ---


def test_the_progress_line_names_the_request_and_later_the_time_left(settings, tries, clock):
    lines = {}

    def during(space, number, attempt, _stop):
        space.beat()
        status = sjob.running_status(settings)
        lines[number, attempt] = da_admin_job.progress_line(status, clock.now())
        assert da_admin_job.step_title(status) == "AI scorecard"
        clock.time += timedelta(minutes=1)

    tries.during = during
    run_now(settings)
    assert lines[13, 1] == "12 of 60 done. Now: number 13, Make the parser better (try 1 of 3)"
    assert lines[1, 2].endswith("(try 2 of 3). About 40 min left")


# --- T5: Stop, a second start, errors ---


def test_stop_between_two_requests_keeps_the_results_so_far(settings, tries):
    def during(_space, number, _attempt, _stop):
        if number == 5:
            sjob.stop_scorecard(settings)

    tries.during = during
    run = run_now(settings)
    assert (run.status, len(run.tries)) == ("stopped", 5)
    tries.during = lambda *_: None
    assert run_now(settings).status == "complete"  # an old Stop does not stop the next run


def test_stop_during_a_request_does_not_save_that_request(settings, tries):
    def during(_space, number, _attempt, stop):
        if number == 3:
            sjob.stop_scorecard(settings)
            assert stop()
            raise RunStopped

    tries.during = during
    run = run_now(settings)
    assert (run.status, [t.number for t in run.tries]) == ("stopped", [1, 2])


def test_a_second_start_is_refused_while_the_first_one_goes_on(settings, tries):
    answers = []

    def during(_space, number, attempt, _stop):
        if (number, attempt) == (2, 1):
            answers.append(sjob.start_scorecard(settings, "admin-0002"))

    tries.during = during
    assert run_now(settings).status == "complete"
    assert answers == [(False, "The scorecard is already running")]
    assert len(sjob.all_runs(settings)) == 1


def test_it_runs_beside_an_index_job(settings, tries, monkeypatch, tmp_path):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    assert _take_lock(datetime.now(), None)
    assert run_now(settings).status == "complete"
    assert running_since() is not None  # the lock of the index job is still there


def test_one_app_error_is_saved_and_the_run_goes_on(settings, monkeypatch):
    class FailsOnce(ScriptedAI):
        failed = False

        def __call__(self, url, json=None, **more):  # noqa: A002
            prompt = json["messages"][-1]["content"]
            if not self.failed and "The developer's opening statement and the answers" in prompt:
                self.failed = True
                return reply_with(401, {}, "no")
            return super().__call__(url, json=json, **more)

    monkeypatch.setattr(sjob, "ATTEMPTS", 1)
    monkeypatch.setattr(requests, "post", FailsOnce("good"))
    run = run_now(settings)
    errors = [t for t in run.tries if t.error]
    assert (run.status, len(run.tries), len(errors)) == ("complete", 20, 1)
    assert errors[0].reason.startswith("App error: ")


def test_three_connection_errors_in_a_row_end_the_run(settings, monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: reply_with(401, {}, "no"))
    run = run_now(settings)
    assert run.status == "unreachable"
    assert 1 <= len(run.tries) <= 3 and all(t.error for t in run.tries)


def test_an_error_outside_the_tries_ends_the_run_and_frees_the_lock(settings, monkeypatch):
    def broken(*_args):
        raise OSError("no space")

    monkeypatch.setattr(sjob, "make_space", broken)
    assert run_now(settings).status == "error"
    assert not (sjob.folder_of(settings) / LOCK_NAME).exists()


def test_a_start_that_cannot_write_its_status_frees_the_lock(settings, tries, monkeypatch):
    def full_disk(*_args, **_kwargs):
        raise OSError("no space")

    with monkeypatch.context() as broken:
        broken.setattr(da_admin_job, "begin", full_disk)
        with pytest.raises(OSError, match="no space"):
            sjob.start_scorecard(settings, "admin-0001", wait=True)
    assert run_now(settings).status == "complete"  # not "already running"


def test_a_locked_scorecard_file_never_stops_the_server_start(settings, monkeypatch):
    _left_behind(settings)

    def locked(*_args):
        raise PermissionError("in use")

    monkeypatch.setattr(sjob, "save_run", locked)
    assert sjob.recover_interrupted_scorecard(settings) is False


# --- B5: developers go first ---


@pytest.fixture
def developer():
    """A developer's request that holds the AI until the test lets it go."""
    assert da_ai_lock.try_start("CVDA-2026-0001")
    yield lambda: da_ai_lock.finish("CVDA-2026-0001")
    da_ai_lock.finish("CVDA-2026-0001")


def test_it_pauses_for_a_developer_and_goes_on(settings, tries, clock, developer):
    """The pause is longer than 30 minutes: the job still counts as alive."""
    began, lines, second = clock.now(), [], []

    def on_wait():
        clock.time += timedelta(minutes=5)
        lines.append(da_admin_job.progress_line(sjob.running_status(settings), clock.now()))
        second.append(sjob.start_scorecard(settings, "admin-0002"))
        assert tries.done == []
        if clock.now() - began > timedelta(minutes=45):
            developer()

    clock.on_wait = on_wait
    run = run_now(settings)
    assert run.status == "complete" and len(lines) >= 8
    assert set(lines) == {"Paused: a developer is using the AI. 0 of 60 done"}
    assert set(second) == {(False, "The scorecard is already running")}
    assert not da_admin_job.read_status(sjob.folder_of(settings))["paused"]


def test_a_pause_is_left_out_of_the_time_left(settings, tries, clock, developer):
    developer()
    lines = []

    def during(_space, number, attempt, _stop):
        clock.time += timedelta(minutes=1)
        if (number, attempt) == (10, 1):
            da_ai_lock.try_start("CVDA-2026-0001")
        if (number, attempt) == (1, 2):
            status = sjob.running_status(settings)
            lines.append(da_admin_job.progress_line(status, clock.now()))

    def on_wait():
        clock.time += timedelta(hours=1)
        developer()

    tries.during, clock.on_wait = during, on_wait
    run_now(settings)
    assert lines[0].endswith("About 42 min left")  # 21 minutes for 20, without the hour


def test_stop_works_during_a_pause(settings, tries, clock, developer):
    clock.on_wait = lambda: sjob.stop_scorecard(settings)
    run = run_now(settings)
    assert (run.status, run.tries) == ("stopped", [])


def test_a_build_that_runs_or_waits_counts_as_busy(monkeypatch):
    assert not da_build_runner.anything_going() and not da_ai_lock.any_busy()
    monkeypatch.setattr(da_build_runner, "_waiting", [("CVDA-2026-0001", 1)])
    assert da_build_runner.anything_going()
    monkeypatch.setattr(da_build_runner, "_waiting", [])
    monkeypatch.setattr(da_build_runner, "_active", {("CVDA-2026-0001", 1)})
    assert da_build_runner.anything_going()


def test_an_ai_lock_older_than_its_limit_does_not_count(developer):
    now = datetime.now(UTC)
    assert da_ai_lock.any_busy(now)
    assert not da_ai_lock.any_busy(now + da_ai_lock.TIME_LIMIT)


# --- a sign of life, and B7 ---


def test_a_long_request_with_a_slow_ai_keeps_the_lock(settings, tries, clock):
    second = []

    def during(space, number, attempt, _stop):
        if (number, attempt) == (1, 1):
            for _ in range(4):  # four AI calls of 20 minutes
                clock.time += timedelta(minutes=20)
                space.beat()
            second.append(sjob.start_scorecard(settings, "admin-0002")[0])

    tries.during = during
    assert run_now(settings).status == "complete"
    assert second == [False]


def test_a_run_that_lost_its_lock_ends_as_interrupted(settings, tries):
    """The computer slept for hours and the lock was cleared as dead."""
    lock = sjob.folder_of(settings) / LOCK_NAME

    def during(_space, number, _attempt, _stop):
        if number == 4:
            lock.write_text(json.dumps({"started": "2026-12-27T01:00:00"}), encoding="utf-8")

    tries.during = during
    sjob.start_scorecard(settings, "admin-0001", wait=True)
    assert lock.exists()  # the lock of another run stays
    lock.unlink()
    run = sjob.all_runs(settings)[0].run
    assert (run.status, len(run.tries)) == ("interrupted", 4)


def _left_behind(settings, minutes_ago=0):
    """What a server that was killed leaves: a lock, a status and a run that is "running"."""
    folder, started = sjob.folder_of(settings), datetime.now() - timedelta(minutes=minutes_ago)
    run = make_run(status="running")
    run.tries = run.tries[:7]
    save_run(folder, run)
    assert _take_lock(started, folder)
    da_admin_job.begin(folder, started, "admin-0001", "scorecard", "Manual")
    da_admin_job.progress(folder, 7, 60, now=started)
    return folder


def test_a_restart_marks_the_run_and_frees_the_lock(settings, tries, monkeypatch, capsys):
    folder = _left_behind(settings)
    assert sjob.all_runs(settings)[0].run.status == "running"  # its job may still be alive
    monkeypatch.setattr(server.Dash, "run", lambda self, **kwargs: None, raising=True)
    monkeypatch.setattr(server, "get_settings", lambda: settings)
    monkeypatch.setattr(server, "start_scheduler", lambda _settings: None)
    assert server.main() == 0
    assert "scorecard was cut off by the restart" in capsys.readouterr().out
    run = sjob.all_runs(settings)[0].run
    assert (run.status, len(run.tries)) == ("interrupted", 7)
    assert not (folder / LOCK_NAME).exists()
    assert not sjob.recover_interrupted_scorecard(settings)  # nothing is marked twice


def test_no_sign_of_life_for_30_minutes_is_interrupted_too(settings):
    _left_behind(settings, minutes_ago=31)
    assert sjob.running_status(settings) == {}
    assert sjob.all_runs(settings)[0].run.status == "interrupted"


def test_the_page_can_look_all_the_time_and_the_run_never_looks_dead(settings, tries):
    """The status file is read while the job writes it."""
    seen, end = [], threading.Event()

    def look():
        while not end.is_set():
            seen.append(sjob.running_status(settings).get("mode"))

    def during(space, number, attempt, _stop):
        if (number, attempt) == (1, 1):
            thread.start()
        space.beat()

    thread = threading.Thread(target=look)
    tries.during = during
    try:
        assert run_now(settings).status == "complete"
    finally:
        end.set()
        thread.join()
    assert set(seen) <= {"scorecard", None}
    if None in seen:  # only after the end
        assert "scorecard" not in seen[seen.index(None):]
