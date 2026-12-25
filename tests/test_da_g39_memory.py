"""Fix G39 step 5: the memory limit (A6, T10), and a sandbox that cannot be put under it."""

import dataclasses
import os
import sys

import pytest

from agents import da_sandbox, da_sandbox_job
from agents.da_sandbox import run_tests
from tests.da_g39_attacks import EXCLUDE, REFERENCE, run, test_text

needs_windows = pytest.mark.skipif(os.name != "nt", reason="the Job Object is a part of Windows")


def takes(megabytes: int) -> str:
    """One test that asks for this much memory. It is not filled, so the computer stays quick."""
    return test_text([
        "import sys",
        "print('second Python:', sys._base_executable != sys.executable)",
        f"block = bytearray({megabytes} * 1024 ** 2)",
        f"self.assertEqual(len(block), {megabytes} * 1024 ** 2)",
    ])  # fmt: skip


def with_settings(text, settings):
    return run_tests(
        REFERENCE, {}, "g39", text, exclude=EXCLUDE, timeout_seconds=30, settings=settings
    )


def test_t10_three_gigabytes_are_refused():
    """On Windows `.venv` starts a second Python, and that one runs the tests: the limit must cover
    it too. This suite itself runs in a `.venv`, so that is what is tried here."""
    result = run(takes(3 * 1024))

    [row] = result.tests
    assert (row.result, row.exception_type) == ("error", "MemoryError")
    if os.name == "nt" and sys.prefix != sys.base_prefix:
        assert "second Python: True" in result.output


@pytest.mark.parametrize(("limit", "wanted"), [(512, "error"), (2048, "pass")])
def test_the_setting_is_the_limit(limit, wanted, make_settings):
    settings = dataclasses.replace(make_settings(), sandbox_memory_mb=limit)

    [row] = with_settings(takes(1024), settings).tests

    assert row.result == wanted, row.message


# --- Windows gives no job, or the runner cannot join it (choice 12) ---


@needs_windows
def test_a_windows_without_jobs_runs_as_before(monkeypatch):
    monkeypatch.setattr(da_sandbox_job.KillOnCloseJob, "_make", lambda _kernel32: None)

    assert run(test_text(["pass"])).ok  # woken all the same, and ended with taskkill


@needs_windows
def test_a_job_that_cannot_be_joined_stops_the_run(monkeypatch):
    started = []
    real = da_sandbox.subprocess.Popen

    def remember(*args, **named):
        started.append(real(*args, **named))
        return started[-1]

    monkeypatch.setattr(da_sandbox.subprocess, "Popen", remember)
    monkeypatch.setattr(da_sandbox_job.KillOnCloseJob, "_join", lambda *_args: False)

    result = run(test_text(["print('the test ran')"]))

    assert not result.ran and result.tests == []
    assert result.error == "The sandbox could not start: the memory limit could not be put on"
    assert started[0].poll() is not None  # not left behind, asleep


@needs_windows
def test_a_runner_that_does_not_wake_up_is_ended(monkeypatch):
    def refuse(_pid):
        raise OSError("made up")

    monkeypatch.setattr(da_sandbox_job, "wake", refuse)

    result = run(test_text(["pass"]))

    assert not result.ran and "The sandbox could not start: " in result.error
