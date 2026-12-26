"""Layer B: run the frozen tests on the server, in a separate process (spec section 6).

Like SBMJOB into a separate batch subsystem: the job has its own QTEMP (a temporary folder that
vanishes when it ends), no access to the interactive session's secrets, and the system ends it if
it runs too long.

Fix G39: before the first line of the tested code runs, the process gives up its authority
(da_sandbox_guard.py): its own folder and Python's libraries, no network, no other program, limited
memory. Admin, Repository and index, "Test sandbox lock" says what this server really has.

HONEST LIMITS (also in the README):
- Windows has the basic lock only (Python's own hook, and the memory limit). It stops mistakes and
  simple tricks, not a determined attacker. A Linux server without Landlock or seccomp is the same.
  The basic lock does not see a file that an SQL statement names (attach database, vacuum into).
- The tested code shares a process with the test runner, so hostile code could fake its own result.
  It still cannot reach the server.
- A CodeVision module that opens a log file or a connection while it loads is refused too.
- Left open by the full lock: whether a file outside exists, its name, size and extra attributes
  (never its content), and the permissions and times of Python's library files when they belong to
  the user of the app.
- The number of files in the test folder is not limited, only the size of each (100 MB, Linux).
"""

import ast
import json
import os
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
from pathlib import Path

from agents.da_build_checks import find_test_methods
from agents.da_load_errors import (
    EXITS,
    MEMORY_WORDS,
    exit_sentence,
    hide_sandbox,
    load_exit_frames,
    load_exit_place,
)
from agents.da_sandbox_guard import BLOCKED_NAME, MOST_LINES
from agents.da_sandbox_lock import exposed_to_tests
from agents.da_sandbox_python import test_python
from agents.da_workspace_checks import path_problem
from configs.da_config import DEFAULT_SANDBOX_MEMORY_MB
from da_logging import get_logger
from pydantic_classes.da_build_models import LayerBResult, LoadError, TestOutcome

logger = get_logger(__name__)

OUTPUT_LIMIT_BYTES = 200 * 1024
RUNNER_SOURCE = Path(__file__).with_name("da_sandbox_runner.py")
RUNNER_NAME = "_da_runner.py"
GUARD_SOURCE = Path(__file__).with_name("da_sandbox_guard.py")  # the lock (Fix G39)
GUARD_NAME = "_da_guard.py"
# Written by the runner: which parts of the lock are on, or why not. The names of G39 start with
# _da_, because the tested code works in the same folder and may have a lock.json of its own.
LOCK_NAME = "_da_lock.json"
PLACED_NAME = "_da_placed.json"  # which files this run laid over the copy
EVIDENCE_SOURCE = Path(__file__).with_name("da_evidence_helper.py")
EVIDENCE_NAME = "da_evidence.py"
# Always skipped when copying, on top of the policy's `build_sandbox_exclude`.
ALWAYS_SKIPPED = ("__pycache__", "*.pyc")
NOT_PROVEN_MESSAGE = "Not proven: no result recorded"
NOT_RUN_MESSAGE = "Did not run: the test file could not load"
# C6: how Python, a C++ library and Linux say that there is no memory left.
MEMORY_SIGNS = ("MemoryError", "bad_alloc", "Cannot allocate memory")
TAIL_BYTES = 2000
START_FAILED = "The sandbox could not start: "
# How much of a file from the test folder is read. The tested code can write any file there.
RESULTS_LIMIT_BYTES = 20 * 1024 * 1024
SMALL_LIMIT_BYTES = 64 * 1024
# A9: numpy starts one thread per processor, and each one counts for the memory limit.
ONE_THREAD = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}


class SandboxStartError(Exception):
    """The sandbox could not be built or started. Not the code's fault (spec section 6)."""


def run_tests(
    reference_dir: Path,
    code_files: dict[str, str],
    test_id: str,
    test_text: str,
    *,
    exclude: list[str],
    timeout_seconds: int,
    parent: Path | None = None,
    settings=None,
) -> LayerBResult:
    """Build the temporary folder, run the tests in a separate process, and delete the folder.

    `reference_dir` is the CodeVision root that holds `src/` (the reference copy, decision D-A).
    `code_files` maps a path such as src/agents/x.py to this round's text. The folder is deleted
    whatever happened. A run that cannot start returns ran=False, never an exception.
    `settings` picks the Python (Fix G3: DA_CODEVISION_PYTHON); None means this app's own.
    """
    python = test_python(settings)
    if python.error:
        return _could_not_start(python.error)
    try:
        root = Path(tempfile.mkdtemp(prefix="da_sandbox_", dir=parent))
    except OSError as error:
        return _could_not_start(f"the temporary folder could not be made ({error})")
    try:
        if settings is not None:
            exposed_to_tests(settings, python)  # A4: said in the log, the run goes on
        _build_folder(root, Path(reference_dir), code_files, test_id, test_text, exclude)
        return _run(
            root, test_id, timeout_seconds, _expected_names(test_text), python.path,
            getattr(settings, "sandbox_memory_mb", DEFAULT_SANDBOX_MEMORY_MB),
            getattr(settings, "sandbox_read_dirs", ()),
        )  # fmt: skip
    except SandboxStartError as error:
        return _could_not_start(str(error))
    except OSError as error:
        return _could_not_start(f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _expected_names(test_text: str) -> list[str]:
    """The test methods the frozen file holds (F2: each one must report a result)."""
    try:
        return list(find_test_methods(ast.parse(test_text)))
    except SyntaxError:
        return []  # Layer A already refuses an unreadable test file


def _could_not_start(reason: str) -> LayerBResult:
    logger.warning("Sandbox did not start: %s", reason)
    return LayerBResult(ran=False, error=START_FAILED + reason)


def _build_folder(
    root: Path,
    reference_dir: Path,
    code_files: dict[str, str],
    test_id: str,
    test_text: str,
    exclude: list[str],
) -> None:
    source = reference_dir / "src"
    if not source.is_dir():
        raise SandboxStartError(
            f"the reference copy has no src folder ({reference_dir}). Check DA_SANDBOX_SOURCE_DIR."
        )
    # 1. a copy of the source tree, never secrets, databases or .git (policy exclude list)
    shutil.copytree(source, root / "src", ignore=shutil.ignore_patterns(*exclude, *ALWAYS_SKIPPED))
    # 2. this round's version of every planned code file, on top
    for path, text in code_files.items():
        _place(root, path, text)
    # 3. the sandbox's own tests folder (CodeVision has none, spec Q11)
    tests = root / "tests" / test_id
    tests.mkdir(parents=True)
    (root / "tests" / "__init__.py").write_text("")
    (tests / "__init__.py").write_text("")
    (tests / f"test_{test_id}.py").write_bytes(test_text.encode("utf-8"))
    # 4. our small runner, the lock it puts on first, and the names of the files laid on top
    shutil.copyfile(RUNNER_SOURCE, root / RUNNER_NAME)
    shutil.copyfile(GUARD_SOURCE, root / GUARD_NAME)
    placed = [*code_files, f"tests/{test_id}/test_{test_id}.py"]
    (root / PLACED_NAME).write_text(json.dumps(placed), encoding="utf-8")
    # 5. the evidence helper the tests import as `da_evidence` (top folder is on the import path)
    shutil.copyfile(EVIDENCE_SOURCE, root / EVIDENCE_NAME)


def _place(root: Path, path: str, text: str) -> None:
    problem = path_problem(path)
    if problem or path.lower().startswith("tests/") or not path.startswith("src/"):
        raise SandboxStartError(f"the path {path!r} may not be placed in the sandbox")
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))  # bytes, so \r\n line endings stay as they are


def sandbox_environment(root: Path) -> dict[str, str]:
    """A fresh, nearly empty environment: only what Python needs to start. No DA_* settings, no
    API keys, nothing from the server's own environment except PATH (and SYSTEMROOT on Windows)."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(root),
        "TMPDIR": str(root),
        "TEMP": str(root),
        "TMP": str(root),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
    return env


class _Capture:
    """Reads the process output on its own thread and keeps only the first 200 KB, so a test that
    prints without end can neither fill memory nor block on a full pipe. The last words are kept
    apart: they say why a process died."""

    def __init__(self, stream):
        self.data = bytearray()
        self.tail = b""
        self.cut = False
        self._thread = threading.Thread(target=self._drain, args=(stream,), daemon=True)
        self._thread.start()

    def _drain(self, stream) -> None:
        while chunk := stream.read(65536):
            self.tail = (self.tail + chunk)[-TAIL_BYTES:]
            room = OUTPUT_LIMIT_BYTES - len(self.data)
            if room > 0:
                self.data += chunk[:room]
            if len(chunk) > room:
                self.cut = True

    def finish(self) -> str:
        self._thread.join(timeout=5)
        return bytes(self.data).decode("utf-8", errors="replace")


def _run(
    root: Path, test_id: str, timeout_seconds: int, expected: list[str], python: str,
    megabytes: int = DEFAULT_SANDBOX_MEMORY_MB, read_dirs: tuple[str, ...] = (),
) -> LayerBResult:  # fmt: skip
    command = [python, "-I", str(root / RUNNER_NAME), str(root), test_id, str(megabytes)]
    command += read_dirs
    if os.name == "nt":
        from agents.da_sandbox_job import START_ASLEEP

        options = {"creationflags": START_ASLEEP}  # _start_job wakes it
    else:
        options = {"start_new_session": True}
    try:
        process = subprocess.Popen(
            command,
            cwd=root,
            env=sandbox_environment(root) | ONE_THREAD,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            **options,
        )
    except OSError as error:
        raise SandboxStartError(f"Python could not be started ({error})") from error
    capture = _Capture(process.stdout)
    try:
        job = _start_job(process, megabytes)
    except OSError as error:
        _end_process_tree(process)  # it is still asleep
        raise SandboxStartError(str(error)) from error
    timed_out = False
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        # Always end the whole group, not only on a timeout: a test that exits normally but
        # leaves a background child must not leave it running on the shared server.
        _end_process_tree(process, job)
    output = capture.finish()
    problem = _lock_problem(root, output, timed_out)
    if problem:
        raise SandboxStartError(problem)
    memory = f"{MEMORY_WORDS} {megabytes} MB of memory"
    last_words = capture.tail.decode("utf-8", errors="replace")
    result = _read_results(
        root, output, capture.cut, timed_out, timeout_seconds, process.returncode, expected,
        memory if any(sign in last_words for sign in MEMORY_SIGNS) else "",
    )  # fmt: skip
    _name_memory_errors(result, memory)
    result.blocked = _read_blocked(root)
    return result


def _name_memory_errors(result: LayerBResult, sentence: str) -> None:
    """C6: Python's MemoryError has no text of its own, and numpy's (another name) talks of
    arrays. Both say the sentence instead."""
    for item in result.tests:
        if item.result == "error" and item.exception_type.endswith("MemoryError"):
            item.message = sentence
    if result.load_error is not None and result.load_error.error_type.endswith("MemoryError"):
        result.load_error.message = sentence


def _lock_problem(root: Path, output: str, timed_out: bool) -> str:
    """Why the lock is not on, so no test was loaded (A8). "" when it is on."""
    try:
        lock = json.loads(_read_text(root / LOCK_NAME))
        error = str(lock.get("error", ""))
    except (ValueError, AttributeError, RecursionError):
        # The runner writes this file before it loads a test, so without it nothing ran.
        error = "" if timed_out else f"Python stopped before the tests. {output[-300:]}".strip()
    return hide_sandbox(error)


def _read_blocked(root: Path) -> list[str]:
    """What the lock refused, each action once. The tested code can write here too, so every line
    is cut and cleaned like any other text from the sandbox."""
    lines = _read_text(root / BLOCKED_NAME).splitlines()
    cleaned = [hide_sandbox(" ".join(line.split())[:200]) for line in lines]
    return list(dict.fromkeys(line for line in cleaned if line))[:MOST_LINES]


def _start_job(process: subprocess.Popen, megabytes: int | None = None):
    """Windows: put the runner in a kill-on-close Job Object with the memory limit, then wake it.
    None elsewhere, or when this Windows gives no job. OSError when it could not join or wake."""
    if os.name != "nt":
        return None
    from agents import da_sandbox_job

    job = da_sandbox_job.KillOnCloseJob.start(process.pid, megabytes)
    try:
        da_sandbox_job.wake(process.pid)
    except OSError:
        if job is not None:
            job.close()
        raise
    return job


def _end_process_tree(process: subprocess.Popen, job=None) -> None:
    """End the runner and everything it started. Linux: the whole process group. Windows: closing
    the job ends every process in it, even an orphan (taskkill /T cannot find one); taskkill with
    /T stays as the fallback when no job could be made."""
    if job is not None:
        job.close()
    elif os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, check=False
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass  # it ended by itself a moment ago
    process.wait()


def _read_results(
    root: Path,
    output: str,
    cut: bool,
    timed_out: bool,
    timeout_seconds: int,
    returncode,
    expected: list[str],
    memory: str = "",
) -> LayerBResult:
    """`memory` is the sentence for a memory stop, given when the last words of the process speak
    of memory. It counts only when the process died before every test had a result."""
    tests, stand_ins = _read_outcomes(root / "results.json")
    running = _read_text(root / "running.txt")
    if timed_out:
        # The test that was running when time ran out counts as failed and is named.
        finished = {item.name for item in tests}
        if running and running not in finished:
            tests.append(
                TestOutcome(
                    name=running,
                    result="error",
                    message=f"Timed out after {timeout_seconds} seconds.",
                )
            )
        return LayerBResult(
            timed_out=True, running_test=running, output_cut=cut, output=output, tests=tests,
            strict=True,
        )
    error = ""
    finished = {item.name for item in tests}
    missing = [name for name in expected if name not in finished]
    # Fix NP: a stand-in row means the file (or its set-up) could not load. The first one is the
    # reason; only the methods with no real result of their own did not run.
    load_error = stand_ins[0] if stand_ins else None
    if load_error is not None:
        reported = {item.name for item in tests}
        # G21 A1: code that exits Python at import: each row says so (type and frames), not just
        # "could not load", so the Tests tab and the PDF can name the cause.
        exits = load_error.error_type in EXITS
        extra = (
            {"exception_type": load_error.error_type, "frames": load_exit_frames(load_error)[-10:],
             "message": exit_sentence(load_exit_place(load_error), many=True)}
            if exits else {}
        )  # fmt: skip
        tests += [
            TestOutcome(result="not_run", name=name, **({"message": NOT_RUN_MESSAGE} | extra))
            for name in expected
            if name not in reported
        ]
    elif memory and returncode not in (0, None) and (missing or not tests):
        # Like the time limit: the test that was running failed, the ones after it did not run.
        stopped = running if running in missing else "(test run)"
        tests.append(
            TestOutcome(
                name=stopped, result="error", message=memory, exception_type="MemoryError"
            )
        )
        tests += [
            TestOutcome(name=name, result="not_run", message=memory)
            for name in missing
            if name != stopped
        ]
    elif not tests and returncode not in (0, None):
        tests = [
            TestOutcome(
                name="(test run)",
                result="error",
                message="The test run stopped without results. " + output[-300:].strip(),
            )
        ]
    elif not tests:
        error = "No tests were found in the test file."
    else:
        # A frozen test with no result is "Not proven", never a quiet pass.
        reported = {item.name for item in tests}
        tests += [
            TestOutcome(name=name, result="not_proven", message=NOT_PROVEN_MESSAGE)
            for name in expected
            if name not in reported
        ]
    return LayerBResult(
        output_cut=cut, output=output, tests=tests, error=error, strict=True,
        load_error=load_error,
    )


def _read_outcomes(path: Path) -> tuple[list[TestOutcome], list[LoadError]]:
    """Real test rows, and the stand-in rows (a file that could not load) apart from them.
    The runner's extra keys are taken off before validation: TestOutcome refuses unknown keys."""
    tests: list[TestOutcome] = []
    stand_ins: list[LoadError] = []
    try:
        data = json.loads(_read_text(path, RESULTS_LIMIT_BYTES))
        for item in data["tests"]:
            kind = item.pop("standin", "")
            error_type = item.pop("error_type", "")
            row = TestOutcome.model_validate(item)
            if kind:
                stand_ins.append(
                    LoadError(
                        kind=kind,
                        error_type=error_type,
                        message=row.message,
                        traceback_tail=row.traceback_tail,
                    )
                )
            else:
                tests.append(row)
    except ValueError, KeyError, TypeError, AttributeError, RecursionError:
        return [], []
    return tests, stand_ins


def _read_text(path: Path, limit: int = SMALL_LIMIT_BYTES) -> str:
    """A file from the test folder, "" when it is missing or not what it should be.

    The app is not locked, and the tested code can put anything here: a link to the app's own
    settings, a pipe that never answers, a file without end. So only an ordinary file that belongs
    to this folder alone is read, and only when it is small enough."""
    flags = os.O_RDONLY
    for name in ("O_NOFOLLOW", "O_NONBLOCK", "O_BINARY"):  # not every system has all three
        flags |= getattr(os, name, 0)
    try:
        if path.is_symlink():  # Windows has no O_NOFOLLOW
            return ""
        with os.fdopen(os.open(path, flags), "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1 or info.st_size > limit:
                return ""
            return handle.read(limit).decode("utf-8", errors="replace").strip()
    except OSError:
        return ""
