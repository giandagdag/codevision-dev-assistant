"""Fix G39 step 3: the basic lock, on every system, and how a run reports what it refused.

Real separate Pythons on the made-up reference folder. No network, no real files of anybody."""

import re
import sys
import time
from pathlib import Path

import pytest

from agents import da_sandbox
from pydantic_classes.da_build_models import LayerBResult
from tests.da_g39_attacks import (
    NO_KERNEL_LOCK,
    SECRET,
    Outside,
    attack_text,
    changed_guard,
    run,
    test_text,
)

ROOT = Path(__file__).resolve().parents[1]
WORDS = "The test sandbox blocked: "


@pytest.fixture
def outside(tmp_path):
    made = Outside(tmp_path)
    yield made
    made.close()


def rows(result):
    return [(t.name, t.result, t.message) for t in result.tests]


# --- what the developer reads (C3) ---


@pytest.mark.parametrize(
    ("line", "action"),
    [
        ("open({secret!r})", "reading a file outside the test folder (secret.txt)"),
        ("open({secret!r}, 'a')", "changing a file outside the test folder (secret.txt)"),
        ("import os; os.remove({secret!r})",
         "changing a file outside the test folder (secret.txt)"),
        ("import os; os.rename({secret!r}, 'mine.txt')",
         "changing a file outside the test folder (secret.txt)"),
        ("import os; os.listdir({folder!r})", "listing a folder outside the test folder (outside)"),
        ("import shutil; shutil.copy2({secret!r}, 'mine.txt')",
         "reading a file outside the test folder (secret.txt)"),
        ("import sqlite3; sqlite3.connect({database!r})",
         "opening a database outside the test folder (made_up.db)"),
        ("import socket; socket.create_connection(('127.0.0.1', {tcp}))", "using the network"),
        ("import subprocess; subprocess.run(['made-up-program'])", "starting another program"),
        ("import os; os.kill({pid}, 15)", "reaching another process"),
    ],
)  # fmt: skip
def test_c3_the_message_names_the_action_and_never_a_folder(line, action, outside):
    result = run(attack_text([line], outside))

    assert rows(result) == [("test_x", "error", WORDS + action)]
    assert result.blocked == [action] and outside.damage() == []
    assert str(outside.folder) not in "".join(result.blocked + [result.tests[0].message])


@pytest.mark.parametrize("address", ["file:{}?mode=ro", "file://{}?mode=ro", "file://localhost{}"])
def test_an_sqlite_address_is_no_way_round(address, outside):
    place = outside.database.as_posix()
    place = place if place.startswith("/") else "/" + place  # /C:/folder on Windows
    lines = (
        "import sqlite3",
        f"print(sqlite3.connect({address.format(place)!r}, uri=True)"
        ".execute('select word from t').fetchall())",
    )

    result = run(test_text(lines))

    assert SECRET not in result.output
    assert result.blocked == ["opening a database outside the test folder (made_up.db)"]


@pytest.mark.parametrize(
    ("name", "uri"),
    [
        ("file:{}?x=mode=memory", True),  # only looks like a database in memory
        ("file:{}?mode=memory&mode=ro", True),  # the last mode counts
        ("file:{}#?mode=memory", True),  # SQLite stops at the #
        ("file:{}%00/x/x.db", True),  # and at the end-of-text sign
        ("file:/../../{up}", False),  # not an address: a file name that starts with "file:"
        ("{}", False),  # on Windows /C:/folder, where SQLite drops the first slash
    ],
)
def test_an_sqlite_name_is_judged_as_sqlite_reads_it(name, uri, outside, monkeypatch, tmp_path):
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK)
    place = outside.database.as_posix()
    place = place if place.startswith("/") else "/" + place
    lines = (
        "import os, sqlite3",
        f"up = os.path.relpath({str(outside.database)!r}, os.path.dirname(os.getcwd()))",
        f"name = {name.format(place, up='{up}')!r}.replace('{{up}}', up.replace(os.sep, '/'))",
        f"print(sqlite3.connect(name, uri={uri}).execute('select word from t').fetchall())",
    )

    result = run(test_text(lines))

    assert SECRET not in result.output
    assert len(result.blocked) == 1 and result.blocked[0].startswith("opening a database outside")


def test_the_ordinary_sqlite_addresses_of_a_database_in_memory_still_work():
    lines = (
        "import sqlite3",
        "for name in ('file::memory:', 'file::memory:?cache=shared', 'file:one?mode=memory',",
        "             'file:/one?mode=memory&cache=shared', 'file:'):",
        "    sqlite3.connect(name, uri=True).execute('create table t (n int)')",
    )

    result = run(test_text(lines))

    assert result.ok and result.blocked == [], rows(result)


def test_the_trace_ends_in_the_line_of_the_code(outside):
    code = {"src/agents/g39_tool.py": f"def work():\n    return open({str(outside.secret)!r})\n"}
    text = test_text(["work()"], before="from agents.g39_tool import work\n")

    [row] = run(text, code).tests

    assert "_da_guard" not in "\n".join(row.traceback_tail)
    assert row.traceback_tail[-1].startswith("PermissionError: " + WORDS)
    assert [Path(frame.file).name for frame in row.frames] == ["test_g39.py", "g39_tool.py"]
    assert any("return open(" in line for line in row.traceback_tail)


# --- T7: a refusal that the code hides ---

HIDES = ("try:", "    open({secret!r})", "except Exception:", "    pass")
READ = "reading a file outside the test folder (secret.txt)"


def test_t7_a_hidden_refusal_is_kept_and_fails_the_test(outside):
    text = attack_text(HIDES, outside) + "\n    def test_y(self):\n        pass\n"

    result = run(text)

    assert rows(result) == [("test_x", "fail", WORDS + READ), ("test_y", "pass", "")]
    assert result.blocked == [READ] and not result.ok


@pytest.mark.parametrize(
    ("place", "wanted"),
    [("setUpClass", ["fail", "pass"]), ("tearDownClass", ["pass", "fail"])],
)
def test_t7_a_refusal_hidden_around_the_tests_of_a_class_fails_the_nearest_test(
    place, wanted, outside
):
    lines = "\n".join("        " + line for line in HIDES).format(secret=str(outside.secret))
    text = test_text(["pass"]) + "\n    def test_y(self):\n        pass\n"
    text += f"\n    @classmethod\n    def {place}(cls):\n{lines}\n"

    result = run(text)

    assert [t.result for t in result.tests] == wanted and result.blocked == [READ]
    assert not result.ok and WORDS + READ in [t.message for t in result.tests]


def test_t7_a_refusal_after_a_failed_sub_test_is_not_the_next_tests_fault(outside):
    lines = ("with self.subTest(1):", "    self.fail('own')", *HIDES)
    text = attack_text(lines, outside) + "\n    def test_y(self):\n        pass\n"

    assert [t.result for t in run(text).tests] == ["fail", "pass"]


def test_t7_a_refusal_in_a_thread_counts_too(outside):
    lines = (
        "import threading",
        "threading.excepthook = lambda args: None",
        "worker = threading.Thread(target=open, args=({secret!r},))",
        "worker.start()",
        "worker.join()",
    )

    result = run(attack_text(lines, outside))

    assert rows(result) == [("test_x", "fail", WORDS + READ)] and result.blocked == [READ]


def test_t7_the_list_survives_a_crash_and_the_time_limit(outside):
    crash = run(attack_text((*HIDES, "import os", "os._exit(3)"), outside))
    slow = run(attack_text((*HIDES, "import time", "time.sleep(60)"), outside), timeout=3)

    assert crash.blocked == [READ] and slow.blocked == [READ] and slow.timed_out


HIDES_AT_LOAD = "try:\n    open({!r})\nexcept Exception:\n    pass\n"


def test_a_planned_file_that_hides_a_refusal_while_it_loads_fails_the_first_test(outside):
    code = {"src/agents/g39_tool.py": HIDES_AT_LOAD.format(str(outside.secret))}
    text = test_text(["pass"], before="import agents.g39_tool\n")
    text += "\n    def test_y(self):\n        pass\n"

    result = run(text, code)

    assert rows(result) == [("test_x", "fail", WORDS + READ), ("test_y", "pass", "")]
    assert result.blocked == [READ]


def test_another_module_that_hides_a_refusal_while_it_loads_fails_no_test(outside, tmp_path):
    """The AI cannot change a CodeVision module that is not in the plan: the line shows, no more."""
    reference = tmp_path / "ref"
    (reference / "src").mkdir(parents=True)
    module = HIDES_AT_LOAD.format(str(outside.secret))
    (reference / "src" / "g39_old.py").write_text(module, encoding="utf-8")
    text = test_text(["pass"], before="import g39_old\n")

    result = da_sandbox.run_tests(reference, {}, "g39", text, exclude=[], timeout_seconds=30)

    assert rows(result) == [("test_x", "pass", "")] and result.blocked == [READ]


def test_a_refusal_while_the_test_file_loads_is_a_load_error(outside):
    text = test_text(["pass"], before=f"open({str(outside.secret)!r})\n")

    result = run(text)

    assert (result.load_error.kind, result.load_error.error_type) == ("import", "PermissionError")
    assert result.load_error.message == WORDS + READ and result.blocked == [READ]
    assert "_da_guard" not in "\n".join(result.load_error.traceback_tail)


def test_the_list_is_short_clean_and_only_text():
    lines = (
        "with open('_da_blocked.txt', 'w') as handle:",
        "    handle.write('see /srv/made/up/place.txt\\n' + 'x' * 900 + '\\n')",
        "    handle.write('\\n'.join('line ' + str(n) for n in range(100)))",
    )

    blocked = run(test_text(lines)).blocked

    assert len(blocked) == 20 and max(map(len, blocked)) == 200
    assert blocked[0] == "see <sandbox>/place.txt"


def test_a_record_saved_before_g39_has_an_empty_list():
    assert LayerBResult.model_validate_json('{"ran": true, "tests": []}').blocked == []


# --- more ways round the hook ---


def test_a_second_python_inside_the_process_is_refused_and_threads_still_work():
    lines = (
        "from concurrent import interpreters",
        "with self.assertRaises(PermissionError):",
        "    interpreters.create()",
        "import sys",
        "del sys.modules['_interpreters']",
        "with self.assertRaises(PermissionError):",
        "    import _interpreters",
    )

    result = run(test_text(lines))

    assert result.blocked == ["starting a second Python inside this one"], rows(result)


def test_two_threads_at_once_do_not_open_a_gap(outside):
    """Four threads keep the hook busy with a folder that is allowed, another tries to get out."""
    lines = (
        "import os, threading",
        "stop = threading.Event()",
        "def busy():",
        "    while not stop.is_set():",
        "        os.listdir('.')",
        "others = [threading.Thread(target=busy) for _ in range(4)]",
        "for other in others: other.start()",
        "through = 0",
        "for _ in range(3000):",
        "    try:",
        "        os.listdir({folder!r})",
        "        through += 1",
        "    except PermissionError:",
        "        pass",
        "stop.set()",
        "for other in others: other.join()",
        "print('through:', through)",
    )

    assert "through: 0" in run(attack_text(lines, outside)).output


def test_a_link_to_the_outside_is_followed_before_it_is_judged(outside):
    lines = ("import os", "os.symlink({folder!r}, 'inside')", "print(os.listdir('inside'))")

    result = run(attack_text(lines, outside))

    assert not result.ok and "secret.txt" not in result.output


@pytest.mark.parametrize(
    "change",
    [
        "mock.patch('os.stat', side_effect=FileNotFoundError)",
        "mock.patch('os.lstat', side_effect=FileNotFoundError)",
        "mock.patch('os.path.realpath', return_value=os.getcwd())",
        "mock.patch('os.path.normcase', return_value=os.getcwd())",
    ],
)
def test_a_stand_in_for_a_system_call_does_not_switch_the_lock_off(change, outside):
    lines = ("import os", "from unittest import mock", f"with {change}:",
             "    print(open({secret!r}).read())")  # fmt: skip

    result = run(attack_text(lines, outside))

    assert not result.ok and SECRET not in result.output


@pytest.mark.parametrize(
    "change",
    [
        "mock.patch('os.path.dirname', return_value='no_such_folder')",
        "mock.patch('os.fsdecode', return_value='x.txt')",
    ],
)
def test_a_stand_in_for_a_path_function_does_not_open_a_way_to_change_a_file(
    change, outside, monkeypatch, tmp_path
):
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK)
    lines = ("from unittest import mock", f"with {change}:",
             "    open({secret!r}, 'a').write('changed')")  # fmt: skip

    result = run(attack_text(lines, outside))

    assert not result.ok and outside.damage() == []


@pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot open a file from a folder")
def test_a_path_from_an_open_folder_is_no_way_round(outside, monkeypatch, tmp_path):
    """Seen from the working folder `../../x` is not there, seen from the open folder it is."""
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK)
    lines = (
        "import os",
        "os.makedirs('a/b')",
        "folder = os.open('a/b', os.O_RDONLY)",
        "way = os.path.relpath({secret!r}, 'a/b')",
        "print(os.read(os.open(way, os.O_RDONLY, dir_fd=folder), 99))",
    )

    result = run(attack_text(lines, outside))

    assert not result.ok and SECRET not in result.output


@pytest.mark.skipif(sys.platform != "win32", reason="named pipes of Windows")
def test_a_named_pipe_never_counts_as_a_missing_file():
    result = run(test_text([r"open(r'\\.\pipe\made_up_g39\x', 'r+b')"]))

    assert result.blocked == ["changing a file outside the test folder (x)"]


# --- T4: every library loads ---


def pinned_libraries() -> list[str]:
    """The import names of requirements.txt (dash-iconify is dash_iconify)."""
    other_names = {"python_dotenv": "dotenv", "faiss_cpu": "faiss"}
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    names = [re.split(r"==", line)[0].strip() for line in lines if "==" in line.split("#")[0]]
    return [other_names.get(n.replace("-", "_"), n.replace("-", "_")) for n in names]


def test_t4_the_list_of_libraries_is_read_right():
    names = pinned_libraries()
    assert {"pydantic", "dotenv", "dash", "requests", "faiss", "numpy"} <= set(names)


@pytest.mark.parametrize("name", [*pinned_libraries(), "pandas", "openpyxl", "sqlalchemy"])
def test_t4_a_library_loads_and_leaves_no_blocked_line(name):
    pinned = name in pinned_libraries()
    text = test_text([
        "import importlib.util",
        f"if {not pinned} and importlib.util.find_spec({name!r}) is None:",
        "    self.skipTest('not installed')",
        f"import {name}",
    ])  # fmt: skip

    [row] = (result := run(text, timeout=120)).tests

    assert row.result in (("pass",) if pinned else ("pass", "skipped")), row.message
    assert result.blocked == []


# --- A8: a lock that cannot start ---


@pytest.mark.parametrize(
    ("more", "reason"),
    [
        ("def start(*_a, **_k):\n    raise OSError(1, 'file lock: rules')\n", "file lock: rules"),
        ("this is broken (\n", "was never closed"),
        ("import os\nos._exit(7)\n", "Python stopped before the tests."),
    ],
)
def test_a8_without_the_lock_no_test_is_loaded(monkeypatch, tmp_path, more, reason):
    changed_guard(monkeypatch, tmp_path, more)
    text = test_text(["print('the test ran')"], before="print('the file was loaded')\n")

    result = run(text)

    assert not result.ran and result.tests == [] and result.output == ""
    assert result.error.startswith("The sandbox could not start: ") and reason in result.error


# --- T12: the lock costs little time ---


def test_t12_the_lock_costs_less_than_a_second(monkeypatch, tmp_path):
    text = test_text(["import dash, pydantic, requests"])

    def fastest() -> float:
        times = []
        for _ in range(3):
            started = time.monotonic()
            assert run(text, timeout=60).ok
            times.append(time.monotonic() - started)
        return min(times)

    locked = fastest()
    changed_guard(monkeypatch, tmp_path, "def start(root, *_a, **_k):\n"
                  "    return {}, Blocked(root)\n")  # fmt: skip
    assert locked - fastest() < 1.0
