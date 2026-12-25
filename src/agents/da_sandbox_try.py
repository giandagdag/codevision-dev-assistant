"""The "Test sandbox lock" line in Admin (Fix G39 C1, C2): does the lock really work on this server?

A real try, not a guess from the version of Linux: one small run, with the Python the tests use,
that tries to read a made-up file outside its folder, to use the network and to start a program.
Like signing on with the restricted profile and trying three commands that must be refused.
"""

import json
import os
import tempfile
import threading
from pathlib import Path

from agents.da_load_errors import hide_sandbox
from agents.da_sandbox import LOCK_NAME, SandboxStartError, _build_folder, _read_text, _run
from agents.da_sandbox_guard import BLOCKED_WORDS
from agents.da_sandbox_lock import exposed_to_tests
from agents.da_sandbox_python import TestPython, test_python
from configs.da_config import DEFAULT_SANDBOX_MEMORY_MB

SANDBOX_LOCK = "Test sandbox lock"
TRYING = "Trying the lock..."
FULL = "Full"
BASIC = "Basic: this server does not offer the full lock"
BASIC_WINDOWS = "Basic: Windows"
NOT_WORKING = "Not working: "
TRY_SECONDS = 30
TRY_ID = "lock_try"

# name of the test -> the action in words. Each action is tried in Python and by a C call.
ACTIONS = {
    "file": "reading a file outside the test folder",
    "network": "using the network",
    "program": "starting a program",
}
# The Python tries must end in the words of the lock, the C tries in the error number of the kernel
# lock: "nobody answers there" is an error too, but it is no lock.
TRY_TEXT = """import ctypes, errno, os, socket, subprocess, sys, unittest

FILE = {file!r}


def c_library():
    return ctypes.CDLL(None, use_errno=True)


class LockTry(unittest.TestCase):
    def test_file(self):
        open(FILE)

    def test_network(self):
        socket.socket().connect(("127.0.0.1", 9))

    def test_program(self):
        subprocess.run([sys.executable, "-c", "pass"])

    def test_c_file(self):
        found = c_library().open(os.fsencode(FILE), 0)
        self.assertEqual((found, ctypes.get_errno()), (-1, errno.EACCES))

    def test_c_network(self):
        found = c_library().socket(2, 1, 0)
        self.assertEqual((found, ctypes.get_errno()), (-1, errno.EPERM))

    def test_c_program(self):
        words = (ctypes.c_char_p * 4)(os.fsencode(sys.executable), b"-c", b"pass", None)
        number = ctypes.c_int()
        found = c_library().posix_spawn(ctypes.byref(number), words[0], None, None, words, None)
        self.assertEqual(found, errno.EPERM)
"""

_states: dict[str, str] = {}  # the path of a Python -> the answer, kept until the app restarts
_trying = threading.Lock()  # two Admins at the same moment start one try


class NoAnswer(Exception):
    """The try says nothing about the lock, good or bad. The next look at the page tries again."""


def sandbox_lock_state(settings) -> str:
    """One of the four values of the Admin line. Never a path."""
    python = test_python(settings)
    if python.error:
        return NOT_WORKING + python.error  # not kept: a missing file may be there in a minute
    with _trying:
        if python.path not in _states:
            try:
                _states[python.path] = _try(settings, python)
            except (NoAnswer, OSError) as error:  # a slow or full server: not kept either
                return NOT_WORKING + hide_sandbox(str(error))
        return _states[python.path]


def _try(settings, python: TestPython) -> str:
    try:
        with tempfile.TemporaryDirectory(prefix="da_sandbox_", ignore_cleanup_errors=True) as base:
            result, lock = _run_the_try(settings, python, Path(base))
    except SandboxStartError as error:
        return NOT_WORKING + hide_sandbox(str(error))
    full = bool(lock.get("files") and lock.get("calls"))
    rows = {item.name: item for item in result.tests}
    if not {f"test_{name}" for name in ACTIONS} | {f"test_c_{name}" for name in ACTIONS} <= {*rows}:
        raise NoAnswer("the try did not finish")
    for name, action in ACTIONS.items():
        refused = rows[f"test_{name}"].message.startswith(BLOCKED_WORDS)
        if not refused or (full and rows[f"test_c_{name}"].result != "pass"):
            return f"{NOT_WORKING}{action} was not refused"
    exposed = exposed_to_tests(settings, python)  # A4
    if exposed is None:
        raise NoAnswer("the folders that the tests may read could not be checked")
    if exposed:
        return f"{NOT_WORKING}the tests could read {', '.join(exposed)}"
    if full:
        return FULL
    return BASIC_WINDOWS if os.name == "nt" else BASIC


def _run_the_try(settings, python: TestPython, base: Path):
    """The same start as every test run, on an empty source folder. Gives the result of the run and
    which parts of the lock were on."""
    outside = base / "outside.txt"
    outside.write_text("made up", encoding="utf-8")
    (base / "reference" / "src").mkdir(parents=True)
    root = base / "run"
    root.mkdir()
    text = TRY_TEXT.format(file=str(outside))
    _build_folder(root, base / "reference", {}, TRY_ID, text, [])
    result = _run(
        root, TRY_ID, TRY_SECONDS, [], python.path,
        getattr(settings, "sandbox_memory_mb", DEFAULT_SANDBOX_MEMORY_MB),
        getattr(settings, "sandbox_read_dirs", ()),
    )  # fmt: skip
    return result, json.loads(_read_text(root / LOCK_NAME) or "{}")
