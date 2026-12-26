"""Fix G39 step 1: what a sandbox run gives today, pinned before the lock is built (Z2, T3).

Every test runs a real separate Python on the made-up reference folder. They must stay green in
every step of G39: code that works today works under the lock, with the same answer."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from agents import da_required_results as required
from agents.da_safety_net_flow import sandbox_runner
from agents.da_sandbox import run_tests

REFERENCE = Path(__file__).parent / "fixtures" / "da_reference_codevision"
EXCLUDE = [".env", "*.db", ".git"]
TEST_ID = "g39_pin"


def sandbox(text, code=None, timeout=30):
    return run_tests(
        REFERENCE, code or {}, TEST_ID, text, exclude=EXCLUDE, timeout_seconds=timeout
    )


def one_test(*lines, before=""):
    """A test file with one test whose body is the given lines."""
    inner = "\n".join("        " + line for line in lines)
    head = f"import unittest\n{before}\n\nclass C(unittest.TestCase):\n"
    return f"{head}    def test_x(self):\n{inner}\n"


def rows(result):
    return [(t.name, t.result, t.message, t.exception_type) for t in result.tests]


# --- the answer of each kind of outcome ---


@pytest.mark.parametrize(
    ("line", "wanted"),
    [
        ("self.assertTrue(True)", ("pass", "", "")),
        ("self.fail('nope')", ("fail", "nope", "AssertionError")),
        ("raise ValueError('bad')", ("error", "bad", "ValueError")),
        ("self.skipTest('later')", ("skipped", "later", "")),
        ("open('no_such_file.txt')", (
            "error", "[Errno 2] No such file or directory: 'no_such_file.txt'",
            "FileNotFoundError")),
    ],
)  # fmt: skip
def test_the_row_of_one_test(line, wanted):
    result = sandbox(one_test(line))

    assert rows(result) == [("test_x", *wanted)]
    assert result.ran and result.strict and not result.timed_out and result.load_error is None
    assert result.ok == (wanted[0] == "pass") and result.error == ""


def test_the_trace_of_an_error_ends_in_the_line_of_the_code():
    code = {"src/agents/g39_calc.py": "def half(n):\n    return 1 / n\n"}
    text = one_test("half(0)", before="from agents.g39_calc import half\n")

    [row] = sandbox(text, code).tests

    assert row.traceback_tail[-1] == "ZeroDivisionError: division by zero"
    assert [(Path(f.file).name, f.line, f.code) for f in row.frames] == [
        ("test_g39_pin.py", 7, "half(0)"),
        ("g39_calc.py", 2, "return 1 / n"),
    ]


def test_a_file_that_cannot_load_a_set_up_that_fails_and_an_exit():
    missing = sandbox(one_test("pass", before="import no_such_module_g39\n"))
    set_up = sandbox(
        "import unittest\n\n\nclass C(unittest.TestCase):\n    @classmethod\n"
        "    def setUpClass(cls):\n        raise ValueError('no set-up')\n\n"
        "    def test_x(self):\n        pass\n"
    )
    leaves = sandbox(one_test("pass", before="import sys\nsys.exit(3)\n"))

    assert (missing.load_error.kind, missing.load_error.error_type) == (
        "import", "ModuleNotFoundError")  # fmt: skip
    assert missing.load_error.message == "No module named 'no_such_module_g39'"
    assert (set_up.load_error.kind, set_up.load_error.message) == ("set_up", "no set-up")
    assert [t.result for t in missing.tests + set_up.tests] == ["not_run", "not_run"]
    assert (leaves.load_error.kind, leaves.load_error.error_type) == ("import", "SystemExit")
    assert not (missing.ok or set_up.ok or leaves.ok) and missing.ran and set_up.ran and leaves.ran


def test_no_tests_a_crash_and_the_time_limit():
    none = sandbox("import unittest\n")
    crash = sandbox(one_test("import os", "os._exit(3)"))
    slow = sandbox(one_test("import time", "time.sleep(60)"), timeout=3)

    assert none.ran and none.tests == [] and none.error == "No tests were found in the test file."
    assert rows(crash) == [("(test run)", "error", "The test run stopped without results. ", "")]
    assert slow.timed_out and slow.running_test == "test_x"
    assert rows(slow) == [("test_x", "error", "Timed out after 3 seconds.", "")]


# --- T3: code that works today still works ---

WORKS = {
    "temporary files": (
        "import os, shutil, tempfile",
        "with tempfile.TemporaryDirectory() as folder:",
        "    path = os.path.join(folder, 'a.txt')",
        "    open(path, 'w').write('one')",
        "    os.utime(path, (1000, 1000))",
        "    shutil.copy2(path, path + '.copy')",
        "    self.assertEqual(os.stat(path + '.copy').st_mtime, 1000)",
        "    shutil.move(path + '.copy', path + '.moved')",
        "    self.assertEqual(sorted(os.listdir(folder)), ['a.txt', 'a.txt.moved'])",
        "self.assertFalse(os.path.exists(folder))",
        "with tempfile.NamedTemporaryFile() as handle:",
        "    handle.write(b'x')",
    ),
    "a read-only file": (
        "import os, stat",
        "open('locked.txt', 'w').write('x')",
        "os.chmod('locked.txt', stat.S_IREAD)",
        "self.assertFalse(os.stat('locked.txt').st_mode & stat.S_IWRITE)",
        "os.chmod('locked.txt', stat.S_IREAD | stat.S_IWRITE)",
        "open('locked.txt', 'w').write('y')",
    ),
    "SQLite": (
        "import sqlite3",
        "for place in (':memory:', 'made_up.db', 'file:made_up.db?mode=ro'):",
        "    with sqlite3.connect(place, uri=place.startswith('file:')) as conn:",
        "        if 'mode=ro' not in place:",
        "            conn.execute('create table t (n int)')",
        "            conn.execute('insert into t values (5)')",
        "        self.assertEqual(conn.execute('select n from t').fetchall(), [(5,)])",
        "    conn.close()",
    ),
    "threads": (
        "from concurrent.futures import ThreadPoolExecutor",
        "with ThreadPoolExecutor(8) as pool:",
        "    self.assertEqual(sum(pool.map(lambda n: n * 2, range(100))), 9900)",
    ),
    "asyncio": (
        "import asyncio",
        "async def work():",
        "    await asyncio.sleep(0.01)",
        "    return await asyncio.to_thread(lambda: 7)",
        "self.assertEqual(asyncio.run(work()), 7)",
    ),
    "times": (
        "import datetime, time",
        "there = datetime.timezone(datetime.timedelta(hours=8))",
        "moment = datetime.datetime(2026, 1, 1, tzinfo=there)",
        "self.assertEqual(moment.timestamp(), 1767196800)",
        "time.localtime()",
    ),
    "a file of the copied source": (
        "import pathlib",
        "text = pathlib.Path('src/agents/upload_validator.py').read_text()",
        "self.assertIn('def validate', text)",
    ),
}


WORKS["a file outside that does not exist"] = (  # found in code review: a common test
    "import os",
    "missing = os.path.join(os.path.dirname(os.getcwd()), 'no_such_folder', 'x.csv')",
    "with self.assertRaises(FileNotFoundError):",
    "    open(missing)",
    "with self.assertRaises(FileNotFoundError):",
    "    os.listdir(missing)",
    "with self.assertRaises(FileNotFoundError):",
    "    open(missing, 'w')",
    "with self.assertRaises(FileNotFoundError):",
    "    os.remove(missing)",
    "with self.assertRaises(FileNotFoundError):",
    "    os.rename(missing, 'mine.csv')",
    "with self.assertRaises(FileNotFoundError):",
    "    open(os.path.join('..', 'no_such_folder', 'x.csv'))",
    "import sqlite3",
    "with self.assertRaises(sqlite3.OperationalError):",
    "    sqlite3.connect(missing)",
)
WORKS["files of the program with common names"] = (
    "for name in ('lock.json', 'blocked.txt'):",
    "    open(name, 'w').write('[17]')",
)


@pytest.mark.parametrize("name", WORKS)
def test_t3_code_that_works_today(name):
    result = sandbox(one_test(*WORKS[name]))

    assert result.ok and result.blocked == [], rows(result)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no zone files of its own")
def test_t3_a_time_zone_by_its_name():
    result = sandbox(one_test(
        "import datetime, zoneinfo",
        "zone = zoneinfo.ZoneInfo('Asia/Singapore')",
        "moment = datetime.datetime(2026, 1, 1, tzinfo=zone)",
        "self.assertEqual(moment.utcoffset(), datetime.timedelta(hours=8))",
    ))  # fmt: skip

    assert result.ok, rows(result)


def test_t3_what_a_test_prints_is_kept():
    result = sandbox(one_test("print('hello from the test')"))

    assert result.ok and "hello from the test" in result.output and not result.output_cut


# --- the other kinds of runs ---

SCRIPT = """import sys
name = sys.argv[1] if len(sys.argv) > 1 else ""
print("NO INPUT PROVIDED" if not name else "HELLO " + name)
if __name__ == "__main__" and not name:
    sys.exit(2)
"""


def command_line(args, value, exit_code):
    return required.RequiredResult("AC-1", "cli", "tool.py", args, True, value, exit_code)


@pytest.mark.parametrize(
    ("pair", "message"),
    [
        (command_line((), "NO INPUT PROVIDED", "non-zero"), ""),
        (command_line(("Ann",), "HELLO Ann", "0"), ""),
        (command_line(("Ann",), "HELLO Bob", "2"),
         "printed 'HELLO Ann' and exited with code 0"),
    ],
)  # fmt: skip
def test_a_required_result_of_a_command_line_runs_in_the_sandbox(pair, message):
    """The plan's choice 23: this check starts his script, and no test ran it in the sandbox."""
    code = {"src/tool.py": SCRIPT}
    text, _found = required.check_file([pair], code)

    [row] = sandbox(text, code).tests

    assert (row.result, row.message) == ("fail" if message else "pass", message)


def test_a_command_line_that_raises_ends_with_code_1():
    code = {"src/tool.py": "print('start')\nraise ValueError('bad')\n"}
    text, _found = required.check_file([command_line((), "start", "0")], code)

    [row] = sandbox(text, code).tests

    assert (row.result, row.message) == ("fail", "exited with code 1")


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("src/tool.py", ""),  # `python src/tool.py` finds what stands next to it
        ("src/tools/tool.py", "printed '' and exited with code 1"),  # and nothing else
    ],
)
def test_a_command_line_finds_only_the_modules_next_to_it(path, message):
    """The other pair loads the module first, so it is known to the process already."""
    code = {
        path: "from agents import upload_validator\nprint(upload_validator.__name__)\n",
        "src/agents/upload_validator.py": "def check(text):\n    return text\n",
    }
    pairs = [
        required.RequiredResult("AC-1", "function", "check", ("a",), True, "a"),
        command_line((), "agents.upload_validator", "0"),
        required.RequiredResult("AC-1", "function", "check", ("b",), True, "b"),
    ]
    text, _found = required.check_file(pairs, code)

    first, script, last = sandbox(text, code).tests

    assert (first.result, last.result) == ("pass", "pass")
    assert (script.result, script.message) == ("fail" if message else "pass", message)


SCRIPTS = {
    "its own output stream": (
        "import io, sys",
        "sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')",
        "print('HELLO')",
    ),
    "its own log on the screen": (
        "import logging, sys",
        "logging.basicConfig(stream=sys.stdout, format='%(message)s', level=logging.INFO)",
        "log = logging.getLogger('tool')",
        "if not log.handlers:",
        "    log.addHandler(logging.StreamHandler(sys.stdout))",
        "    log.propagate = False",
        "log.info('HELLO')",
    ),
    "a last line at the end of the program": (
        "import atexit",
        "atexit.register(print, 'HELLO')",
    ),
    "a thread that nobody waits for": (
        "import threading, time",
        "threading.Thread(target=lambda: (time.sleep(0.2), print('HELLO'))).start()",
    ),
    "another working folder": (
        "import os",
        "print('HELLO' if os.path.isdir('src') else 'WRONG FOLDER')",
        "os.chdir('src')",
        "os.environ['MADE_UP'] = '1'",
    ),
    "a pool of threads that is never closed": (
        "from concurrent.futures import ThreadPoolExecutor",
        "pool = ThreadPoolExecutor(2)",
        "def work():",
        "    return pool and 'HELLO'",
        "print(pool.submit(work).result())",
    ),
    "a pool in a module it imports": (
        "import time",
        "from g39_pool import pool",
        "pool.submit(lambda: (time.sleep(0.2), print('HELLO')))",
    ),
}
POOL_MODULE = "from concurrent.futures import ThreadPoolExecutor\n\npool = ThreadPoolExecutor(2)\n"


@pytest.mark.parametrize("name", SCRIPTS)
def test_two_runs_of_a_script_do_not_touch_each_other(name):
    """Each run had a process of its own before G39; now they share one."""
    code = {"src/tool.py": "\n".join(SCRIPTS[name]) + "\n", "src/g39_pool.py": POOL_MODULE}
    text, _found = required.check_file([command_line((), "HELLO", "0")] * 2, code)

    assert [(t.result, t.message) for t in sandbox(text, code).tests] == [("pass", "")] * 2


def test_a_pool_that_was_there_before_the_script_still_works_after_it():
    code = {
        "src/g39_pool.py": POOL_MODULE + "\n\ndef check(text):\n"
        "    return pool.submit(text.upper).result()\n",
        "src/tool.py": "from g39_pool import check\n\nprint(check('hello'))\n",
    }
    function = required.RequiredResult("AC-1", "function", "check", ("a",), True, "A")
    text, _found = required.check_file([function, command_line((), "HELLO", "0"), function], code)

    assert [(t.result, t.message) for t in sandbox(text, code).tests] == [("pass", "")] * 3


def test_a_required_result_of_a_function():
    code = {"src/tool.py": "def check(text):\n    return text.upper()\n"}
    pairs = [
        required.RequiredResult("AC-1", "function", "check", ("a",), True, "A"),
        required.RequiredResult("AC-2", "function", "check", ("a",), True, "B"),
    ]
    text, _found = required.check_file(pairs, code)

    assert [(t.name, t.result, t.message) for t in sandbox(text, code).tests] == [
        ("test_r0", "pass", ""),
        ("test_r1", "fail", "returned 'A'"),
    ]


def test_a_safety_net_proof_run():
    settings = SimpleNamespace(
        codevision_python="", sandbox_source_dir=REFERENCE, llm_provider="fake"
    )
    policy = SimpleNamespace(build_sandbox_exclude=EXCLUDE, build_test_timeout_seconds=30)
    text = one_test("self.assertTrue(validate('a'))",
                    before="from agents.upload_validator import validate\n")  # fmt: skip

    result = sandbox_runner(settings, "CVDA-2026-0001", policy)(text, {})

    assert result.ok and rows(result) == [("test_x", "pass", "", "")]
