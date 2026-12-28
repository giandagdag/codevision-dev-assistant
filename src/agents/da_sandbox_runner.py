"""The test runner that is copied INTO the sandbox folder and run by a separate Python process.

It must stay tiny and use only the standard library: it runs with `python -I`, in a folder that
holds only a copy of CodeVision's source, the build's code files and the frozen test. It is never
imported by the Developer Assistant itself.

It runs unittest discovery on tests/<id>/ only, and after EVERY test it rewrites results.json (and
running.txt before each test), so if the time limit ends the process, the server still knows which
tests finished and which one was running. Like a job log that is written line by line, not at the
end of the job.

Fix G39: before it loads any test or code file it puts the lock on (`_da_guard.py`, a copy of
da_sandbox_guard.py). When the lock cannot be put on, no test is loaded.
"""

import json
import os
import sys
import traceback
import unittest
from time import sleep as _sleep  # taken now: a test under it may change time.sleep

WAITS = (0.05, 0.1, 0.2, 0.35, 0.5, 0.8)  # the same as in da_safe_replace.py (Fix G48)
TRACEBACK_LINES = 20
FRAMES_KEPT = 6
GUARD_FILE = "_da_guard.py"
BLOCKED_WORDS = "The test sandbox blocked: "


class RecordingResult(unittest.TestResult):
    """Remembers each finished test and saves the list after each one."""

    def __init__(self, root: str, blocked=None, hidden: str = ""):
        super().__init__()
        self._root = root
        self.outcomes: list[dict] = []
        self._blocked = blocked  # what the lock refused so far (None in a test without the lock)
        self._hidden = hidden  # refused and hidden while a placed file loaded: the first test's
        self._forget_refusals()

    def startTest(self, test):
        super().startTest(test)
        _take_evidence()  # lines left by a sub-test row that was skipped must not leak on
        _write(os.path.join(self._root, "running.txt"), _name(test))

    def stopTest(self, test):
        super().stopTest(test)
        self._forget_refusals()  # they were this test's. A later one may be of the next set-up.

    def _forget_refusals(self) -> None:
        self._before = self._blocked.count if self._blocked else 0

    def _hidden_refusal(self) -> str:
        """What was refused since the last test and hidden by the code (`except Exception: pass`),
        also in the set-up of a class. "" when there is nothing."""
        action, self._hidden = self._hidden, ""
        if self._blocked and self._blocked.count > self._before:
            action = self._blocked.last
        return action

    def addSuccess(self, test):
        super().addSuccess(test)
        action = self._hidden_refusal()
        if action:  # still a failed test
            self._record(test, "fail", BLOCKED_WORDS + action, [])
        else:
            self._record(test, "pass", "", [])

    def close(self) -> None:
        """After the last test: a refusal hidden in the last tear-down fails the last test."""
        action = self._hidden_refusal()
        if action and self.outcomes and self.outcomes[-1]["result"] == "pass":
            self.outcomes[-1] |= {"result": "fail", "message": BLOCKED_WORDS + action}

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "fail", _message(err), _tail(err), err)

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", _message(err), _tail(err), err)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", reason, [])

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._record(test, "expected_failure", _message(err), [])

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._record(test, "unexpected_success", "Passed, but was marked as expected to fail.", [])

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        # A passing sub-test says nothing: the parent gets its own addSuccess if all pass.
        if err is not None:
            self._record(test, "fail", _message(err), _tail(err), err)

    def _record(self, test, result: str, message: str, tail: list[str], err=None) -> None:
        # One row per test: the first non-pass outcome (a failing sub-test) is kept.
        if any(row["name"] == _name(test) for row in self.outcomes):
            return
        row = {
            "name": _name(test),
            "result": result,
            "message": message,
            "traceback_tail": tail,
            "evidence": _take_evidence(),
        }
        if err:
            row["exception_type"] = err[0].__name__
            row["frames"] = _frames(err)
        row.update(_standin(test, err))
        self.outcomes.append(row)
        _write(os.path.join(self._root, "results.json"), json.dumps({"tests": self.outcomes}))


def _take_evidence() -> list[dict]:
    """The evidence lines the test just recorded, then clear them. The helper is only there if a
    test imported it (an older frozen test never does), so it is read from sys.modules."""
    helper = sys.modules.get("da_evidence")
    if helper is None:
        return []
    taken = list(helper.lines)
    helper.lines.clear()
    return taken


def _name(test) -> str:
    return getattr(test, "_testMethodName", str(test))


STANDIN_PREFIXES = ("setUpClass", "setUpModule", "tearDownClass", "tearDownModule")


def _standin(test, err) -> dict:
    """Extra keys for a row that is not a real test: unittest's stand-in for a test file that
    could not be imported (`_FailedTest`) or for a failing class/module set-up or tear-down
    (`_ErrorHolder`). The type is checked first, the name second (names differ by version)."""
    kind = type(test).__name__
    if kind == "_FailedTest":
        found = "import"
    elif kind == "_ErrorHolder" or _name(test).startswith(STANDIN_PREFIXES):
        found = "set_up"
    else:
        return {}
    if not err:
        return {"standin": found}
    error_type, text = err[0].__name__, str(err[1]).strip()
    if found == "import" and text.startswith("Failed to import test module"):
        # unittest builds this ImportError from TEXT: the real error is the text's last line,
        # such as "ModuleNotFoundError: No module named 'x'".
        last = text.splitlines()[-1]
        head, _, rest = last.partition(": ")
        if head.isidentifier():
            error_type, text = head, rest or head
    return {"standin": found, "error_type": error_type, "message": (text or error_type)[:500]}


def _message(err) -> str:
    text = str(err[1]).strip()
    return text[:500] if text else err[0].__name__


def _tail(err) -> list[str]:
    lines = "".join(traceback.format_exception(*err)).splitlines()
    return _without_guard(lines)[-TRACEBACK_LINES:]


def _without_guard(lines: list[str]) -> list[str]:
    """The trace without the lines of our own lock, so it ends in the line of the code. Works on
    the text, because unittest gives the trace of a file that cannot load as text only."""
    kept, inside = [], False
    for line in lines:
        if line.startswith('  File "'):
            inside = GUARD_FILE in line
        elif inside and not line.startswith("    "):  # a source line is indented 4 spaces
            inside = False
        if not inside:
            kept.append(line)
    return kept


def _frames(err) -> list[dict]:
    """G15 R1: the last frames of the traceback (file, line, code line), without unittest's own."""
    frames = [
        {"file": item.filename, "line": item.lineno or 0, "code": (item.line or "")[:200]}
        for item in traceback.extract_tb(err[2])
        if os.sep + "unittest" + os.sep not in item.filename
        and os.path.basename(item.filename) != GUARD_FILE
    ]
    return frames[-FRAMES_KEPT:]


def _write(path: str, text: str) -> None:
    # Write to a side file, then replace, so the server never reads half a file.
    side = path + ".part"
    with open(side, "w", encoding="utf-8") as handle:
        handle.write(text)
    # Fix G48: on Windows another program can hold the file for a moment.
    for seconds in WAITS:
        try:
            return os.replace(side, path)
        except PermissionError:
            _sleep(seconds)
    os.replace(side, path)


def _start_lock(root: str, megabytes: int, read_dirs: list[str]):
    """Put the lock on and write down which parts are on. None = it could not start: the reason is
    in _da_lock.json, and the server reports a sandbox that did not start (A8)."""
    path = os.path.join(root, "_da_lock.json")
    try:
        import _da_guard

        state, blocked = _da_guard.start(root, read_dirs, megabytes)
    except Exception as error:
        reason = getattr(error, "strerror", None) or str(error) or type(error).__name__
        _write(path, json.dumps({"error": f"the lock could not be put on ({reason})"}))
        return None
    _write(path, json.dumps(state))
    return blocked


def _hidden_while_loading(root: str, blocked) -> str:
    """The first action that was refused and hidden while a file of this run was loading. A file of
    CodeVision that is only copied along does not count: the AI cannot change it."""
    with open(os.path.join(root, "_da_placed.json"), encoding="utf-8") as handle:
        placed = {os.path.normcase(path).replace("\\", "/") for path in json.load(handle)}
    return min((action for action, file in blocked.files if file in placed), default="")


def main(root: str, test_id: str, megabytes: str, *read_dirs: str) -> int:
    # `python -I` leaves the working folder off sys.path, so add the two places imports come from:
    # src (modules import each other as they do when CodeVision starts from src) and the top
    # folder (for the tests package, and for the lock). src comes after the lock is on: a planned
    # file must never stand in for a library the lock needs.
    sys.path.insert(0, root)
    blocked = _start_lock(root, int(megabytes), list(read_dirs))
    if blocked is None:
        return 1
    sys.path.insert(1, os.path.join(root, "src"))
    suite = unittest.TestLoader().discover(
        start_dir=os.path.join(root, "tests", test_id), pattern="test_*.py", top_level_dir=root
    )
    result = RecordingResult(root, blocked, _hidden_while_loading(root, blocked))
    suite.run(result)
    result.close()
    # A folder with no tests at all still gets a results file, so "found nothing" is visible.
    _write(os.path.join(root, "results.json"), json.dumps({"tests": result.outcomes}))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
