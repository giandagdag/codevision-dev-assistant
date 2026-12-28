"""Fix G48: Windows refuses a file for a moment, because another program holds it. The app waits a
little and tries again, and one refused file never ends a scorecard run.

The tests play the refusal. Only a run at work proves it with the real program that holds files."""

import ast
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import requests

from agents import da_admin_job, da_safe_replace, da_sandbox_runner
from agents import da_scorecard_job as sjob
from agents.da_admin_rebuild import LOCK_NAME, _take_lock, running_since
from agents.da_safe_replace import WAITS, replace_file
from agents.da_sandbox import run_tests
from agents.da_scorecard_store import list_runs
from tests.da_scorecard_ai import ScriptedAI
from tests.test_da_g41_job import (  # noqa: F401  (fixtures by name)
    clock,
    developer,
    run_now,
    settings,
    tries,
)

SRC = Path(da_safe_replace.__file__).parents[1]
REFERENCE = Path(__file__).parent / "fixtures" / "da_reference_codevision"


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """The seconds that were asked for. Nobody really waits."""
    asked = []
    monkeypatch.setattr(da_safe_replace, "_sleep", asked.append)
    return asked


@pytest.fixture
def replaces(monkeypatch):
    """Refuses a replace for as long as `refuse(side, target)` says so. `Path.replace` ends in
    `os.replace` too, so this also works on the code from before this fix."""

    class Replaces:
        refuse = staticmethod(lambda side, target: False)

    real = os.replace

    def replace(side, target):
        if Replaces.refuse(Path(side), Path(target)):
            raise PermissionError(13, "Access is denied")
        real(side, target)

    monkeypatch.setattr(os, "replace", replace)
    return Replaces


def times(count, wanted=lambda side, target: True):
    """Yes for the first `count` files that are `wanted`."""
    left = [count]

    def refuse(*files):
        if not left[0] or not wanted(*files):
            return False
        left[0] -= 1
        return True

    return refuse


def is_run_file(_side, target):
    return target.name.startswith("run-")


# --- the helper (P1) ---


@pytest.fixture
def two_files(tmp_path):
    side, target = tmp_path / "list.new", tmp_path / "list.json"
    side.write_text("new", encoding="utf-8")
    target.write_text("old", encoding="utf-8")
    return side, target


def test_g48_1_a_replace_that_is_refused_twice_is_done(two_files, replaces, waits):
    side, target = two_files
    replaces.refuse = times(2)
    replace_file(side, target)
    assert target.read_text(encoding="utf-8") == "new" and not side.exists()
    assert waits == list(WAITS[:2])


def test_g48_2_the_error_comes_out_after_about_2_seconds(two_files, replaces, waits):
    side, target = two_files
    replaces.refuse = lambda *_files: True
    with pytest.raises(PermissionError, match="Access is denied"):
        replace_file(side, target)
    assert 1.9 <= sum(waits) <= 2.1 and waits == sorted(waits)
    assert target.read_text(encoding="utf-8") == "old"


def test_g48_2_another_error_comes_out_at_once(tmp_path, waits):
    with pytest.raises(FileNotFoundError):
        replace_file(tmp_path / "not-there", tmp_path / "list.json")
    assert waits == []


# --- the run ---


@pytest.mark.usefixtures("published_rulebook")
def test_g48_3_a_save_that_is_refused_twice_does_not_end_the_run(
    settings, tries, replaces  # noqa: F811
):
    def during(_space, number, attempt, _stop):
        if (number, attempt) == (5, 1):
            replaces.refuse = times(2, is_run_file)

    tries.during = during
    run = run_now(settings)
    assert (run.status, len(run.tries)) == ("complete", 60)


@pytest.mark.usefixtures("published_rulebook")
def test_g48_5_a_last_save_that_fails_shows_as_interrupted(
    settings, tries, replaces  # noqa: F811
):
    def the_last_save(side, target):
        if not is_run_file(side, target):
            return False
        return json.loads(side.read_text(encoding="utf-8"))["status"] == "complete"

    replaces.refuse = the_last_save
    assert sjob.start_scorecard(settings, "admin-0001", wait=True)[0]
    assert not (sjob.folder_of(settings) / LOCK_NAME).exists()
    run = sjob.all_runs(settings)[0].run  # what the page shows
    assert (run.status, len(run.tries)) == ("interrupted", 60)


@pytest.mark.usefixtures("published_rulebook")
def test_g48_4_a_save_that_fails_does_not_end_the_run(
    settings, tries, replaces, caplog  # noqa: F811
):
    in_the_file = {}

    def during(_space, number, attempt, _stop):
        if attempt == 1:
            in_the_file[number] = len(list_runs(sjob.folder_of(settings))[0].run.tries)
        replaces.refuse = is_run_file if (number, attempt) == (5, 1) else lambda *_files: False

    tries.during = during
    run = run_now(settings)
    assert (run.status, len(run.tries)) == ("complete", 60)
    assert [in_the_file[number] for number in (5, 6, 7)] == [4, 4, 6]  # the next save has them all
    assert warnings_of(caplog) == [
        "The scorecard was not saved after 5 tries (PermissionError). The run goes on."
    ]


def warnings_of(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == sjob.__name__]


# --- folders that cannot be deleted (P4) ---


@pytest.fixture
def stuck(monkeypatch, tmp_path):
    """No temporary folder of the scorecard can be deleted. Gives the place where they stay."""
    place = tmp_path / "temp"
    place.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(place))
    real = shutil.rmtree

    def rmtree(path, *args, onexc=None, **more):
        if not Path(path).name.startswith("da_scorecard_"):
            return real(path, *args, onexc=onexc, **more)
        try:
            raise OSError("in use")
        except OSError as error:
            onexc(os.rmdir, path, error)

    def start():
        monkeypatch.setattr(shutil, "rmtree", rmtree)
        return place

    return start


@pytest.mark.usefixtures("published_rulebook")
def test_g48_6_folders_that_stay_do_not_change_the_results(
    settings, clock, stuck, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(sjob, "ATTEMPTS", 1)
    monkeypatch.setattr(requests, "post", ScriptedAI("good"))
    before = run_now(settings)
    clock.time += timedelta(minutes=1)  # the time is the name of a run
    place = stuck()
    run = run_now(settings)
    assert run.run_id != before.run_id
    assert (run.status, len(run.tries)) == ("complete", 20)
    assert [_result(t) for t in run.tries] == [_result(t) for t in before.tries]
    assert len(list(place.iterdir())) == 21  # one for each try, and the one of the run


def _result(one_try):
    return one_try.number, one_try.passed, one_try.reason, one_try.error, one_try.calls


@pytest.mark.usefixtures("published_rulebook")
def test_g48_6_an_error_of_the_work_itself_still_ends_the_run(
    settings, stuck, monkeypatch, caplog  # noqa: F811
):
    def broken(*_args):
        raise ValueError("made up")

    monkeypatch.setattr(sjob, "make_space", broken)
    stuck()
    assert run_now(settings).status == "error"
    assert "ValueError: made up" in caplog.text


# --- the lock, the clock and the Stop file (P5) ---


def held_file(monkeypatch, folder, name, action="read_text"):
    """A file of the run. The next `refused` times that the app reads (or deletes) it, it cannot."""

    class Held:
        path = folder / name
        refused = 0

    real = getattr(Path, action)

    def refusing(self, *args, **more):
        if self.name == name and Held.refused:
            Held.refused -= 1
            raise PermissionError(13, "Access is denied")
        return real(self, *args, **more)

    monkeypatch.setattr(Path, action, refusing)
    return Held


@pytest.fixture
def lock(monkeypatch, settings):  # noqa: F811
    return held_file(monkeypatch, sjob.folder_of(settings), LOCK_NAME)


@pytest.fixture
def status(monkeypatch, settings):  # noqa: F811
    return held_file(monkeypatch, sjob.folder_of(settings), da_admin_job.STATUS_NAME)


OTHER_RUN = json.dumps({"started": "2026-12-27T01:00:00"})


@pytest.mark.usefixtures("published_rulebook")
@pytest.mark.parametrize(("reads", "warnings"), [(1, 0), (len(WAITS) + 1, 1)])
def test_g48_7_a_lock_that_is_refused_for_a_moment(
    settings, tries, lock, caplog, reads, warnings  # noqa: F811
):
    def during(_space, number, attempt, _stop):
        if (number, attempt) == (4, 1):
            lock.refused = reads

    tries.during = during
    run = run_now(settings)
    assert (run.status, len(run.tries), lock.refused) == ("complete", 60, 0)
    assert len(warnings_of(caplog)) == warnings and not lock.path.exists()


@pytest.mark.usefixtures("published_rulebook")
@pytest.mark.parametrize("reads", [0, 1])
def test_g48_7_the_lock_of_another_run_still_ends_it(
    settings, tries, lock, waits, reads  # noqa: F811
):
    def during(_space, number, _attempt, _stop):
        if number == 4:
            lock.path.write_text(OTHER_RUN, encoding="utf-8")
            lock.refused = reads

    tries.during = during
    assert sjob.start_scorecard(settings, "admin-0001", wait=True)[0]
    assert len(waits) == reads
    assert lock.path.read_text(encoding="utf-8") == OTHER_RUN
    run = list_runs(sjob.folder_of(settings))[0].run
    assert (run.status, len(run.tries)) == ("interrupted", 4)


@pytest.mark.usefixtures("published_rulebook")
def test_g48_7_no_lock_still_ends_it_at_once(settings, tries, lock, waits):  # noqa: F811
    tries.during = lambda _space, number, *_: lock.path.unlink() if number == 4 else None
    run = run_now(settings)
    assert (run.status, len(run.tries), waits) == ("interrupted", 4, [])


@pytest.mark.usefixtures("published_rulebook")
def test_g48_7_a_lock_that_cannot_be_read_at_the_end_is_not_deleted(
    settings, tries, lock  # noqa: F811
):
    """It may be the lock of another run."""

    def during(_space, number, attempt, _stop):
        if (number, attempt) == (20, 3):
            lock.path.write_text(OTHER_RUN, encoding="utf-8")
            lock.refused = 100

    tries.during = during
    assert sjob.start_scorecard(settings, "admin-0001", wait=True)[0]
    lock.refused = 0
    assert lock.path.read_text(encoding="utf-8") == OTHER_RUN
    assert list_runs(sjob.folder_of(settings))[0].run.status == "complete"


@pytest.mark.usefixtures("published_rulebook")
def test_g48_8_the_clock_after_a_pause_is_refused(
    settings, tries, clock, developer, lock, monkeypatch, caplog  # noqa: F811
):
    def refused(*_args):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(da_admin_job, "shift_clock", refused)
    clock.on_wait = developer
    assert run_now(settings).status == "complete" and not lock.path.exists()
    assert len(warnings_of(caplog)) == 1


@pytest.mark.usefixtures("published_rulebook")
def test_g48_8_a_stop_file_that_stays_does_not_keep_the_lock(
    settings, tries, lock, monkeypatch  # noqa: F811
):
    def refused(*_args):
        raise PermissionError(13, "Access is denied")

    def during(_space, number, _attempt, _stop):
        if number == 5:
            sjob.stop_scorecard(settings)
            held.setattr(da_admin_job, "clear_stop", refused)

    tries.during = during
    with monkeypatch.context() as held:
        run = run_now(settings)
        assert (run.status, len(run.tries)) == ("stopped", 5) and not lock.path.exists()
    tries.during = lambda *_args: None
    assert run_now(settings).status == "complete"  # the next start deletes the old Stop


# --- the status file, the lock as the page sees it, and the last delete (P6 to P8) ---

LONGER_THAN_THE_WAITS = len(WAITS) + 1


@pytest.mark.usefixtures("published_rulebook")
@pytest.mark.parametrize("reads", [1, LONGER_THAN_THE_WAITS])
def test_g48_11_the_run_never_loses_its_start_time(
    settings, tries, clock, status, monkeypatch, reads  # noqa: F811
):
    real, armed = da_admin_job.set_fields, []

    def set_fields(folder, **fields):
        if fields.get("item", "").startswith("number 3,") and not armed:
            armed.append(True)
            status.refused = reads
        real(folder, **fields)

    def during(*_args):
        clock.time += timedelta(minutes=2)
        assert sjob.running_status(settings)["mode"] == "scorecard"  # the page looks

    monkeypatch.setattr(da_admin_job, "set_fields", set_fields)
    tries.during = during
    run = run_now(settings)
    assert (run.status, len(run.tries), armed) == ("complete", 60, [True])


@pytest.mark.usefixtures("published_rulebook")
def test_g48_11_the_page_does_not_take_a_long_run_for_dead(
    settings, tries, clock, status  # noqa: F811
):
    def during(_space, number, attempt, _stop):
        clock.time += timedelta(minutes=2)
        if (number, attempt) == (20, 1):  # after 40 minutes
            status.refused = 1
            assert sjob.running_status(settings)["mode"] == "scorecard"

    tries.during = during
    run = run_now(settings)
    assert (run.status, len(run.tries)) == ("complete", 60)


@pytest.mark.usefixtures("published_rulebook")
def test_g48_12_the_page_still_shows_the_run_as_running(settings, tries, lock):  # noqa: F811
    seen = []

    def during(_space, number, attempt, _stop):
        if (number, attempt) == (2, 1):
            lock.refused = 1
            seen.append(sjob.running_status(settings).get("mode"))
            lock.refused = 1
            seen.append(sjob.all_runs(settings)[0].run.status)

    tries.during = during
    assert run_now(settings).status == "complete"
    assert seen == ["scorecard", "running"]


@pytest.mark.usefixtures("published_rulebook")
@pytest.mark.parametrize(("deletes", "stays"), [(1, False), (LONGER_THAN_THE_WAITS, True)])
def test_g48_13_the_lock_is_deleted_at_the_end(
    settings, tries, monkeypatch, caplog, deletes, stays  # noqa: F811
):
    folder = sjob.folder_of(settings)
    lock = held_file(monkeypatch, folder, LOCK_NAME, "unlink")

    def during(_space, number, attempt, _stop):
        if (number, attempt) == (20, 3):
            lock.refused = deletes

    tries.during = during
    assert sjob.start_scorecard(settings, "admin-0001", wait=True)[0]
    assert list_runs(folder)[0].run.status == "complete"
    assert lock.path.exists() == stays and len(warnings_of(caplog)) == stays


def test_g48_the_shared_reads_answer_as_before(lock, status, waits):
    folder = lock.path.parent
    assert (da_admin_job.read_status(folder), running_since(None, folder)) == ({}, None)
    assert waits == []  # no job, no file, no wait
    assert _take_lock(datetime.now(), folder)
    da_admin_job.begin(folder, datetime.now(), "admin-0001", "full", "Manual")
    lock.refused = status.refused = LONGER_THAN_THE_WAITS
    assert (da_admin_job.read_status(folder), running_since(None, folder)) == ({}, None)
    assert waits == list(WAITS) * 2


# --- nobody replaces a file without the helper (P2) ---

MOVES = {("os", "replace"), ("os", "rename"), ("os", "renames"), ("shutil", "move")}


def replaces_a_file(text: str) -> bool:
    return any(_is_a_move(node) for node in ast.walk(ast.parse(text)))


def _is_a_move(node: ast.AST) -> bool:
    if isinstance(node, ast.ImportFrom):
        return any((node.module, name.name) in MOVES for name in node.names)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return (node.value.id, node.attr) in MOVES
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return False
    # A path has one target. The replace of a text has two values, that of a date only names.
    names = [keyword.arg for keyword in node.keywords]
    one_target = (len(node.args), names) in ((1, []), (0, ["target"]))
    return node.func.attr in ("replace", "rename") and one_target


def files_that_replace(folder: Path) -> set[str]:
    return {
        path.name for path in folder.rglob("*.py")
        if replaces_a_file(path.read_text(encoding="utf-8"))
    }


def test_g48_9_only_the_helper_and_the_runner_replace_a_file():
    assert files_that_replace(SRC) == {"da_safe_replace.py", "da_sandbox_runner.py"}


@pytest.mark.parametrize(
    "line",
    [
        "os.replace(side, path)",
        "os.rename(side, path)",
        "shutil.move(side, path)",
        "from os import replace",
        "side.replace(path)",
        "side.replace(target=path)",
        "(folder / 'a.new').rename(folder / 'a.json')",
    ],
)
def test_g48_9_a_new_file_that_replaces_by_itself_is_found(tmp_path, line):
    (tmp_path / "da_made_up.py").write_text(line, encoding="utf-8")
    assert files_that_replace(tmp_path) == {"da_made_up.py"}


@pytest.mark.parametrize(
    "line", ["text.replace('a', 'b')", "day.replace(tzinfo=UTC)", "replace(run, status='x')"]
)
def test_g48_9_the_other_kinds_of_replace_are_fine(line):
    assert not replaces_a_file(line)


# --- the runner of the sandbox, which stands alone (P2a) ---

TEST_UNDER_IT = '''import os
import sys
import time
import unittest

real, left = os.replace, [2]


def refuse(side, target):
    if str(target).endswith("results.json") and left[0]:
        left[0] -= 1
        raise PermissionError(13, "Access is denied")
    real(side, target)


class Checks(unittest.TestCase):
    def test_t1_ac1_nothing_of_the_app_is_loaded(self):
        os.replace, time.sleep = refuse, None
        parts = {"agents", "callbacks", "configs", "db_table_functions", "pydantic_classes"}
        self.assertEqual(parts & {name.split(".")[0] for name in sys.modules}, set())

    def test_t2_ac1_the_result_before_this_one_was_refused(self):
        self.assertEqual(left, [0])
'''


def test_g48_10_the_runner_tries_again_by_itself():
    result = run_tests(REFERENCE, {}, "g48", TEST_UNDER_IT, exclude=[], timeout_seconds=30)
    assert [(t.result, t.message) for t in result.tests] == [("pass", "")] * 2, result.error


def test_g48_10_the_runner_has_the_same_waits():
    assert da_sandbox_runner.WAITS == WAITS
