"""Fix G48: Windows refuses a file for a moment, because another program holds it. The app waits a
little and tries again, and one refused file never ends a scorecard run.

The tests play the refusal. Only a run at work proves it with the real program that holds files."""

import ast
import json
import os
from pathlib import Path

import pytest

from agents import da_safe_replace, da_sandbox_runner
from agents import da_scorecard_job as sjob
from agents.da_admin_rebuild import LOCK_NAME
from agents.da_safe_replace import WAITS, replace_file
from agents.da_sandbox import run_tests
from tests.test_da_g41_job import run_now, settings, tries  # noqa: F401  (fixtures by name)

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
