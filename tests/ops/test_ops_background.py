"""Phase A fix 1: workers run in the background (AF-1 to AF-12), and Fix G44: never a second worker
while the first one is still alive (G44-1 to G44-11). No real claude, no real process."""

import ctypes
import json
from pathlib import Path
from types import SimpleNamespace

import chief_tick as c
import pytest
import status_board as sb
import usage_guard as g

from tests.ops.fake_claude import FakeClaude

NOW = 1_800_000_000.0
ROOT = Path(__file__).resolve().parents[2]
HOUR = 3600


def usage(five=10, weekly=10):
    return g.Usage(five, weekly, NOW + 3600, NOW + 86400, NOW)


def ok_hooks():
    return None


class FakeGh:
    def __init__(self):
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        return "[]"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("DA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("DA_LEDGER_FILE", str(tmp_path / "ledger.csv"))
    monkeypatch.setenv("DA_WORKER_LOG_DIR", str(tmp_path / "workers"))
    return tmp_path


@pytest.fixture
def status_file(tmp_path):
    f = tmp_path / "STATUS.md"
    f.write_text("# STATUS\nUsage: x\nStopped: no\n## Where we are\n- Next: Phase 7\n## Log\n",
                 encoding="utf-8")
    return f


@pytest.fixture
def ledger_rows(tmp_path):
    def rows():
        f = tmp_path / "ledger.csv"
        return f.read_text(encoding="utf-8").splitlines()[1:] if f.exists() else []
    return rows


def start(status_file, agent="builder", reader=None, spawn=None, hooks=ok_hooks, now=NOW):
    g.state_path().unlink(missing_ok=True)  # every call starts with no saved reading
    return c.start_background(agent, "Run pytest -q " + "x" * 300, "test", "7",
                              reader or (lambda: usage()), FakeGh(), status_file, now, hooks,
                              spawn or (lambda a, p: 4242))


def note():
    return json.loads(c.running_path().read_text(encoding="utf-8"))


def no_chief(prompt, agent="chief"):
    raise AssertionError("no chief may start")


def tick(status_file, launcher=no_chief, now=NOW, alive=lambda pid: True, killer=None,
         reader=lambda: usage(), gh=None):
    killed = []
    result = c.tick(reader, gh or FakeGh(), launcher, status_file, now, ok_hooks, alive,
                    killer or killed.append)
    return result, killed


def write_running(**over):
    data = {"agent": "builder", "stage": "build", "phase": "7", "prompt": "p", "pid": 4242,
            "started": NOW - 10, "five_hour_before": 10, "weekly_before": 11}
    c._write_note(c.running_path(), {**data, **over})


def write_done(**over):
    data = {"agent": "builder", "exit_code": 0, "crash": "", "finished": NOW - 5,
            "reply_file": "20270101-000000-builder.json",
            "stdout": json.dumps({"result": "Pytest: 120 passed.",
                                  "usage": {"input_tokens": 9, "output_tokens": 3}}),
            "stderr": ""}
    c._write_note(c.done_path(), {**data, **over})


# ---- Fix G44: pretend processes, clock and GitHub ----

RUNNER, CLAUDE = 4242, 5151
OVER_LIMIT = NOW - (c.MAX_WORKER_HOURS * HOUR + 1)


class Processes:
    """The pretend process list. A pid in `survives` is still there after a stop."""

    def __init__(self, *running, survives=()):
        self.running, self.survives, self.stopped = set(running), set(survives), []

    def alive(self, pid):
        return pid in self.running

    def stop(self, pid):
        self.stopped.append(pid)
        if pid not in self.survives:
            self.running.discard(pid)


@pytest.fixture
def clock(monkeypatch):
    """Waiting costs no time: `sleep` only moves this clock, then calls `each_sleep`."""
    state = SimpleNamespace(now=0.0, each_sleep=lambda: None)

    def sleep(seconds):
        state.now += seconds
        state.each_sleep()

    monkeypatch.setattr(c.time, "sleep", sleep)
    monkeypatch.setattr(c.time, "monotonic", lambda: state.now)
    return state


class IssueGh(FakeGh):
    """Remembers the issues that were opened, so a second one with the same title shows."""

    def __init__(self):
        super().__init__()
        self.titles, self.bodies, self.down = [], [], False

    def __call__(self, args):
        self.calls.append(args)
        if self.down:
            raise RuntimeError("gh down")
        if args[:2] == ["issue", "create"]:
            self.titles.append(args[args.index("--title") + 1])
            self.bodies.append(args[args.index("--body") + 1])
            return "https://example.invalid/issues/9\n"
        return json.dumps([{"title": t} for t in self.titles])


def write_unreadable(kind="not json"):
    path = c.running_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "cannot be opened":
        path.mkdir()  # a folder with that name: it exists, and reading it fails on every system
    else:
        path.write_text({"not json": "{not json", "not an object": "[1]"}[kind], encoding="utf-8")


def counter_path():
    return g.state_path().parent / "unreadable_note.json"


def fake_windows(monkeypatch, processes):
    """Replace the Windows calls of W4. `processes` maps a pid to its exit code (259 = still
    running), to "denied" or to "no exit code". A pid that is not in it does not exist."""
    last_error = [0]

    class Call:  # a class, because ctypes lets the code set restype and argtypes on a function
        def __init__(self, work):
            self.work = work

        def __call__(self, *args):
            return self.work(*[getattr(a, "value", a) for a in args])

    def open_process(access, inherit, pid):
        if pid in processes and processes[pid] != "denied":
            return pid  # the handle
        last_error[0] = 5 if pid in processes else 87
        return 0

    def get_exit_code(handle, pointer):
        if processes[handle] == "no exit code":
            last_error[0] = 6
            return 0
        pointer._obj.value = processes[handle]
        return 1

    kernel = SimpleNamespace(OpenProcess=Call(open_process), GetExitCodeProcess=Call(get_exit_code),
                             CloseHandle=Call(lambda handle: 1))

    def win_dll(name, use_last_error=False, **options):
        assert name == "kernel32" and use_last_error
        return kernel

    # Linux has neither of the two, so raising=False.
    monkeypatch.setattr(ctypes, "WinDLL", win_dll, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: last_error[0], raising=False)
    monkeypatch.setattr(c.sys, "platform", "win32")


# ---- AF-1, AF-2, AF-10: launch ----

def test_af1_launch_returns_started_and_writes_the_running_note(status_file):
    assert start(status_file) == "started builder"
    data = note()
    assert data["pid"] == 4242 and data["agent"] == "builder" and data["started"] == NOW
    assert data["stage"] == "test" and data["phase"] == "7"
    assert data["five_hour_before"] == 10 and len(data["prompt"]) == 200


def test_af2_launch_while_a_worker_runs_says_busy_and_starts_nothing(status_file):
    start(status_file)

    def boom(agent, prompt):
        raise AssertionError("nothing may start")

    assert start(status_file, agent="spec-writer", spawn=boom) == "busy builder"


@pytest.mark.parametrize("kind", ["stop", "blind", "hooks"])
def test_af10_nothing_starts_when_the_guard_says_stop_or_hooks_are_broken(status_file, kind):
    def boom(agent, prompt):
        raise AssertionError("nothing may start")

    def blind():
        raise g.GuardBlind("down")

    kwargs = {"stop": {"reader": lambda: usage(weekly=100)}, "blind": {"reader": blind},
              "hooks": {"hooks": lambda: "broken"}}[kind]
    expected = "hooks-broken" if kind == "hooks" else "stopped"
    assert start(status_file, spawn=boom, **kwargs) == expected
    assert not c.running_path().exists()


def test_a_start_that_fails_leaves_no_note_and_says_why(status_file):
    def broken(agent, prompt):
        raise FileNotFoundError("python")

    with pytest.raises(RuntimeError, match="could not be started"):
        start(status_file, spawn=broken)
    assert not c.running_path().exists()
    assert "could not be started" in status_file.read_text(encoding="utf-8")


def test_launch_through_main_prints_started_and_refuses_in_plain_words(
    status_file, monkeypatch, capsys
):
    monkeypatch.setattr(c, "STATUS_FILE", status_file)
    monkeypatch.setattr(c.usage_guard, "endpoint_reader", lambda: usage())
    monkeypatch.setattr(c, "hooks_ready", lambda python=None: None)
    monkeypatch.setattr(c, "spawn_runner", lambda a, p: 77)
    args = ["launch", "--agent", "builder", "--stage", "t", "--prompt", "x"]
    assert c.main(args, FakeGh()) == 0
    assert capsys.readouterr().out.strip() == "started builder"
    assert c.main(args, FakeGh()) == 0
    assert capsys.readouterr().out.strip() == "busy builder"


# ---- the runner (F2) ----

def test_the_runner_writes_the_end_message_and_the_reply_file(status_file, isolated):
    seen = []

    def fake(prompt, agent="chief"):
        seen.append((prompt, agent))
        return c.WorkerResult(3, json.dumps({"result": "done"}), stderr="warn")

    c.run_worker("builder", "go", fake)
    done = json.loads(c.done_path().read_text(encoding="utf-8"))
    assert seen == [("go", "builder")]
    assert done["exit_code"] == 3 and done["stderr"] == "warn" and done["finished"] > 0
    assert (isolated / "workers" / done["reply_file"]).exists()


def test_a_runner_whose_claude_cannot_start_still_writes_the_end_message():
    def boom(prompt, agent="chief"):
        raise FileNotFoundError("claude")

    c.run_worker("builder", "go", boom)
    assert json.loads(c.done_path().read_text(encoding="utf-8"))["crash"] == "FileNotFoundError"


def test_run_worker_is_a_command_line_subcommand(monkeypatch):
    seen = []
    monkeypatch.setattr(c, "real_launcher",
                        lambda p, a="chief": seen.append((p, a)) or c.WorkerResult(0, "{}"))
    assert c.main(["run-worker", "--agent", "builder", "--prompt", "hi"], FakeGh()) == 0
    assert seen == [("hi", "builder")] and c.done_path().exists()


# ---- AF-3, AF-4: the tick looks at the queue first ----

def test_af3_a_running_worker_means_busy_and_nothing_changes(status_file, ledger_rows):
    write_running()
    before = status_file.read_text(encoding="utf-8")
    result, killed = tick(status_file)
    assert result == "busy" and killed == []
    assert status_file.read_text(encoding="utf-8") == before
    assert ledger_rows() == [] and c.running_path().exists()


def test_busy_also_with_no_launch_flag(status_file):
    write_running()
    assert tick(status_file, launcher=None)[0] == "busy"


def test_af4_a_finished_worker_is_recorded_once_then_the_chief_starts(status_file, ledger_rows):
    write_running()
    write_done()
    started = []

    def chief(prompt, agent="chief"):
        started.append(agent)
        return c.WorkerResult(0, "{}")

    result, _ = tick(status_file, launcher=chief)
    log = status_file.read_text(encoding="utf-8")
    assert result == "ran" and started == ["chief"]
    assert "builder: Pytest: 120 passed. -> logs/workers/20270101-000000-builder.json" in log
    rows = ledger_rows()
    assert len(rows) == 2  # the builder's line and the chief's line
    assert ",7,build,claude-opus-5-6,10,10,11,10,9,3,,,,ok" in rows[0]
    assert not c.running_path().exists() and not c.done_path().exists()


def test_a_finished_worker_is_recorded_even_with_no_launch_flag(status_file, ledger_rows):
    write_running()
    write_done()
    assert tick(status_file, launcher=None)[0] == "would-start"
    assert len(ledger_rows()) == 1


def test_a_second_tick_records_nothing_more(status_file, ledger_rows):
    write_running()
    write_done()
    tick(status_file, launcher=None)
    tick(status_file, launcher=None)
    assert len(ledger_rows()) == 1
    assert status_file.read_text(encoding="utf-8").count("Pytest: 120 passed.") == 1


def test_an_end_message_without_a_running_note_is_still_recorded(status_file, ledger_rows):
    write_done()
    tick(status_file, launcher=None)
    assert "builder: Pytest: 120 passed." in status_file.read_text(encoding="utf-8")
    assert len(ledger_rows()) == 1 and not c.done_path().exists()


def test_the_worker_note_is_kept_in_the_log(status_file, isolated):
    write_running()
    write_done()
    (isolated / "state").mkdir(exist_ok=True)
    (isolated / "state" / "worker_note.md").write_text("stopped at step 3", encoding="utf-8")
    tick(status_file, launcher=None)
    assert "worker note: stopped at step 3" in status_file.read_text(encoding="utf-8")


# ---- AF-5, AF-6, AF-12: vanished, over the limit, stop ----

def test_af5_a_vanished_worker_is_recorded_and_the_chief_wakes(status_file, ledger_rows):
    write_running()
    started = []
    result, killed = tick(status_file, launcher=lambda p, a="chief": started.append(a) or
                          c.WorkerResult(0, "{}"), alive=lambda pid: False)
    log = status_file.read_text(encoding="utf-8")
    assert "builder ended without a result (vanished)" in log
    assert ledger_rows()[0].endswith(",vanished") and started == ["chief"] and killed == []
    assert not c.running_path().exists() and result == "ran"


def test_a_damaged_running_note_means_busy(status_file, ledger_rows):
    """Until G44 this counted as vanished, and a second worker started."""
    write_unreadable()
    before = status_file.read_text(encoding="utf-8")
    assert tick(status_file)[0] == "busy"
    assert status_file.read_text(encoding="utf-8") == before
    assert c.running_path().exists() and ledger_rows() == []


def test_a_note_still_waiting_for_its_pid_is_busy_for_a_minute_only(status_file):
    write_running(pid=None, started=NOW - 5)
    assert tick(status_file, launcher=None)[0] == "busy"
    assert tick(status_file, launcher=None, now=NOW + 120)[0] == "would-start"


def test_af6_a_worker_over_the_time_limit_is_stopped_and_the_chief_wakes(
    status_file, ledger_rows
):
    write_running(started=OVER_LIMIT)
    processes = Processes(4242)  # G44, W9: it is gone after the stop
    result, _ = tick(status_file, launcher=None, alive=processes.alive, killer=processes.stop)
    killed = processes.stopped
    assert killed == [4242] and result == "would-start"
    assert "builder stopped: over the time limit" in status_file.read_text(encoding="utf-8")
    assert ledger_rows()[0].endswith(",stopped: over the time limit")
    assert not c.running_path().exists()


def test_a_worker_just_under_the_limit_is_left_alone(status_file):
    write_running(started=NOW - (c.MAX_WORKER_HOURS * HOUR - 5))
    result, killed = tick(status_file, launcher=None)
    assert result == "busy" and killed == []


def test_af12_stop_ends_the_worker_and_records_it(status_file, ledger_rows):
    write_running()
    killed = []
    out = c.stop_worker(lambda: usage(), status_file, NOW, alive=lambda pid: True,
                        killer=killed.append)
    assert out == "stopped builder" and killed == [4242]
    assert "builder stopped: by hand" in status_file.read_text(encoding="utf-8")
    assert ledger_rows()[0].endswith(",stopped: by hand") and not c.running_path().exists()
    assert c.stop_worker(lambda: usage(), status_file, NOW) == "nothing running"
    assert len(ledger_rows()) == 1  # a second stop writes nothing


def test_stop_never_kills_a_pid_that_is_gone(status_file, ledger_rows):
    write_running()
    out = c.stop_worker(lambda: usage(), status_file, NOW, alive=lambda pid: False,
                        killer=lambda pid: 1 / 0)
    assert "already gone" in out
    assert "ended without a result (vanished)" in status_file.read_text(encoding="utf-8")
    assert ledger_rows()[0].endswith(",vanished") and not c.running_path().exists()


def test_a_failed_pid_note_stops_the_runner_and_leaves_no_note(status_file, monkeypatch):
    stopped = []
    real_write = c._write_note
    calls = []

    def flaky(path, data):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disk full")
        real_write(path, data)

    monkeypatch.setattr(c, "_write_note", flaky)
    monkeypatch.setattr(c, "stop_tree", stopped.append)
    with pytest.raises(OSError):
        start(status_file)
    assert stopped == [4242] and not c.running_path().exists()


def test_stop_leaves_a_finished_worker_for_the_tick_to_record(status_file, ledger_rows):
    write_running()
    write_done()
    out = c.stop_worker(lambda: usage(), status_file, NOW, killer=lambda pid: 1 / 0)
    assert "already finished" in out and ledger_rows() == [] and c.running_path().exists()


def test_stop_is_a_command_line_subcommand(status_file, monkeypatch, capsys):
    monkeypatch.setattr(c, "STATUS_FILE", status_file)
    monkeypatch.setattr(c.usage_guard, "endpoint_reader", lambda: usage())
    assert c.main(["stop"], FakeGh()) == 0
    assert capsys.readouterr().out.strip() == "nothing running"


# ---- AF-7, AF-8, AF-9 ----

def test_af7_max_turns_come_from_the_table_per_agent():
    def turns(agent):
        cmd = c.worker_command("go", agent)
        return int(cmd[cmd.index("--max-turns") + 1])

    assert turns("builder") == 400 and turns("chief") == 60
    assert turns("spec-writer") == 80 and turns("status-digest") == 20
    assert turns("plan-reviewer") == 80 and turns("code-reviewer") == 80
    assert set(c.AGENT_MAX_TURNS) == set(c.AGENT_MODELS)


def settings():
    return json.loads((ROOT / "ops" / "worker_settings.json").read_text(encoding="utf-8"))


def test_af8_worker_settings_have_the_two_bash_time_outs():
    assert settings()["env"] == {"BASH_DEFAULT_TIMEOUT_MS": "900000",
                                 "BASH_MAX_TIMEOUT_MS": "1800000"}


def test_af9_chief_rulebook_says_a_launch_ends_the_step():
    text = (ROOT / ".claude" / "agents" / "chief.md").read_text(encoding="utf-8")
    # Fix 4 (G1): the tick, not the chief, writes and deletes the Running line.
    assert "already deleted the `Running:` line" in text and "ENDS your step" in text
    assert "Only the tick owns it" in text
    assert "vanished" in text and "over the time limit" in text
    assert "continue from your last commit" in text and "second time" in text
    assert "run-worker" not in text  # only `launch` starts the runner


def test_workers_cannot_call_run_worker_or_stop_in_any_interpreter_spelling():
    cfg = settings()["permissions"]
    interpreters = [a[len("Bash("):-len(" ops/chief_tick.py:*)")] for a in cfg["allow"]
                    if a.endswith(" ops/chief_tick.py:*)")]
    for allow in cfg["allow"]:  # every way of writing the interpreter that the allow list has
        if allow.startswith("Bash(.venv") and allow.endswith("python:*)"):
            interpreters.append(allow[len("Bash("):-len(":*)")])
    assert len(set(interpreters)) >= 4
    for py in set(interpreters):
        for sub in ("run-worker", "stop"):
            assert f"Bash({py} ops/chief_tick.py {sub}:*)" in cfg["deny"], (py, sub)


# ---- AF-11: how the runner is started ----

class FakePopen:
    def __init__(self):
        self.calls = []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))

        class Proc:
            pid = 999

        return Proc()


def test_af11_on_windows_the_runner_gets_the_three_creation_flags():
    popen = FakePopen()
    assert c.spawn_runner("builder", "go", "win32", popen) == 999
    command, kwargs = popen.calls[0]
    assert kwargs["creationflags"] == 0x8 | 0x200 | 0x08000000
    assert "start_new_session" not in kwargs
    assert command[-5:] == ["run-worker", "--agent", "builder", "--prompt", "go"]


def test_on_linux_the_runner_leads_its_own_session_and_holds_no_pipes():
    popen = FakePopen()
    c.spawn_runner("builder", "go", "linux", popen)
    _, kwargs = popen.calls[0]
    assert kwargs["start_new_session"] is True and "creationflags" not in kwargs
    assert kwargs["stdin"] == kwargs["stdout"] == kwargs["stderr"] == c.DEVNULL


def test_stopping_a_tree_uses_taskkill_on_windows_and_the_group_elsewhere():
    ran, groups = [], []
    c.stop_tree(5, "win32", run=lambda cmd, **kw: ran.append(cmd))
    assert ran == [["taskkill", "/PID", "5", "/T", "/F"]]
    c.stop_tree(5, "linux", killpg=lambda pid, sig: groups.append(pid))
    assert groups == [5]
    c.stop_tree(5, "linux", killpg=lambda pid, sig: (_ for _ in ()).throw(ProcessLookupError()))


def test_pid_alive_knows_this_process_and_a_missing_one():
    import os
    assert c.pid_alive(os.getpid())
    assert not c.pid_alive(2**22 + 12345)


# ---- Fix G44: never a second worker while the first one is still alive ----

@pytest.mark.parametrize("left", [CLAUDE, RUNNER])
def test_g44_1_one_of_the_two_alive_means_busy_and_nothing_changes(status_file, ledger_rows, left):
    write_running(claude_pid=CLAUDE)
    before = status_file.read_text(encoding="utf-8")
    processes = Processes(left)
    result, _ = tick(status_file, alive=processes.alive, killer=processes.stop)
    assert result == "busy" and processes.stopped == []  # and `no_chief` was not called
    assert status_file.read_text(encoding="utf-8") == before
    assert c.running_path().exists() and ledger_rows() == []


def test_g44_2_both_gone_is_vanished_with_both_reasons(status_file, ledger_rows, monkeypatch):
    write_running(claude_pid=CLAUDE)
    fake_windows(monkeypatch, {CLAUDE: 1})
    started = []
    result, killed = tick(status_file, alive=None, launcher=lambda p, a="chief": started.append(a)
                          or c.WorkerResult(0, "{}"))
    assert result == "ran" and started == ["chief"] and killed == []
    assert ("builder ended without a result (vanished): runner 4242 gone (no such process), "
            "claude 5151 gone (exit code 1)") in status_file.read_text(encoding="utf-8")
    assert ledger_rows()[0].endswith(",vanished") and not c.running_path().exists()


@pytest.mark.parametrize(("process", "state"), [
    ({}, "gone"), ({7: 1}, "gone"), ({7: 0}, "gone"), ({7: 259}, "alive"),
    ({7: "denied"}, "unknown"), ({7: "no exit code"}, "unknown")])
def test_g44_3_windows_gives_three_answers(monkeypatch, process, state):
    fake_windows(monkeypatch, process)
    assert c.pid_state(7) == state
    assert c.pid_alive(7) == (state != "gone")


@pytest.mark.parametrize("answer", ["denied", "no exit code"])
def test_g44_3_an_unknown_state_means_busy(status_file, ledger_rows, monkeypatch, answer):
    write_running(claude_pid=CLAUDE)
    fake_windows(monkeypatch, {CLAUDE: answer})
    assert tick(status_file, alive=None) == ("busy", [])
    assert c.running_path().exists() and ledger_rows() == []


@pytest.mark.parametrize(("problem", "state"), [
    (None, "alive"), (PermissionError, "alive"), (ProcessLookupError, "gone")])
def test_g44_3_elsewhere_the_answers_are_as_before(monkeypatch, problem, state):
    def kill(pid, signal_number):
        assert signal_number == 0  # only asks, never stops
        if problem:
            raise problem

    monkeypatch.setattr(c.os, "kill", kill)
    assert c.pid_state(7, "linux") == state


@pytest.mark.parametrize("kind", ["not json", "not an object", "cannot be opened"])
def test_g44_4_an_unreadable_note_is_busy_and_the_third_tick_opens_one_issue(
    status_file, ledger_rows, kind
):
    write_unreadable(kind)
    gh, opened = IssueGh(), []
    for _ in range(4):
        assert tick(status_file, gh=gh)[0] == "busy"
        opened.append(len(gh.titles))
    assert opened == [0, 0, 1, 1]
    assert gh.titles == ["G44: running.json cannot be read"]
    assert "chief_tick.py stop" in gh.bodies[0]  # W7: the way out
    assert c.running_path().exists() and ledger_rows() == []


def test_g44_4_a_good_read_in_between_starts_the_count_again(status_file):
    gh = IssueGh()

    def ticks_on_a_bad_note(count):
        for _ in range(count):
            write_unreadable()
            assert tick(status_file, gh=gh)[0] == "busy"

    ticks_on_a_bad_note(2)
    write_running()
    assert tick(status_file, gh=gh)[0] == "busy"
    ticks_on_a_bad_note(2)
    assert gh.titles == []
    ticks_on_a_bad_note(1)
    assert len(gh.titles) == 1


def test_g44_4_when_gh_fails_the_tick_stays_busy_and_the_next_one_tries_again(status_file):
    write_unreadable()
    gh = IssueGh()
    gh.down = True
    assert [tick(status_file, gh=gh)[0] for _ in range(3)] == ["busy"] * 3
    gh.down = False
    assert tick(status_file, gh=gh)[0] == "busy" and len(gh.titles) == 1


def test_g44_4_an_end_message_next_to_an_unreadable_note_is_recorded_first(
    status_file, ledger_rows
):
    write_unreadable()
    write_done()
    assert tick(status_file, launcher=None)[0] == "would-start"
    assert "builder: Pytest: 120 passed." in status_file.read_text(encoding="utf-8")
    assert len(ledger_rows()) == 1 and not c.running_path().exists()


@pytest.mark.parametrize("running", [(RUNNER, CLAUDE), (CLAUDE,)])
def test_g44_5_over_the_limit_both_are_stopped_before_the_chief_wakes(
    status_file, ledger_rows, clock, running
):
    write_running(claude_pid=CLAUDE, started=OVER_LIMIT)
    processes, left_at_start = Processes(*running), []

    def chief(prompt, agent="chief"):
        left_at_start.append(set(processes.running))
        return c.WorkerResult(0, "{}")

    result, _ = tick(status_file, launcher=chief, alive=processes.alive, killer=processes.stop)
    assert result == "ran" and left_at_start == [set()]
    assert processes.stopped == list(running)  # a pid that is gone is never stopped
    assert "builder stopped: over the time limit" in status_file.read_text(encoding="utf-8")
    assert ledger_rows()[0].endswith(",stopped: over the time limit")


def test_g44_5_stop_by_hand_also_stops_claude_when_the_runner_is_gone(status_file, ledger_rows):
    write_running(claude_pid=CLAUDE)
    processes = Processes(CLAUDE)
    out = c.stop_worker(lambda: usage(), status_file, NOW, alive=processes.alive,
                        killer=processes.stop)
    assert out == "stopped builder" and processes.stopped == [CLAUDE]
    assert ledger_rows()[0].endswith(",stopped: by hand") and not c.running_path().exists()


def test_g44_5_off_windows_claude_is_stopped_through_the_group_of_the_runner(
    status_file, clock, monkeypatch
):
    groups = []
    c.stop_tree(CLAUDE, "linux", killpg=lambda pid, sig: groups.append(pid), group=RUNNER)
    assert groups == [RUNNER]

    processes, asked = Processes(CLAUDE), []

    def stop_tree(pid, *args, group=None, **options):
        asked.append((pid, group))
        processes.stop(pid)

    monkeypatch.setattr(c, "stop_tree", stop_tree)
    write_running(claude_pid=CLAUDE, started=OVER_LIMIT)
    c.tick(lambda: usage(), FakeGh(), None, status_file, NOW, ok_hooks, processes.alive)
    processes.running.add(CLAUDE)
    write_running(claude_pid=CLAUDE)
    c.stop_worker(lambda: usage(), status_file, NOW, alive=processes.alive)
    assert asked == [(CLAUDE, RUNNER)] * 2


@pytest.mark.parametrize("survivor", [RUNNER, CLAUDE])
def test_g44_6_still_there_after_the_stop_means_busy_and_one_issue(
    status_file, ledger_rows, clock, survivor
):
    write_running(claude_pid=CLAUDE, started=OVER_LIMIT)
    processes, gh = Processes(RUNNER, CLAUDE, survives=[survivor]), IssueGh()
    before = status_file.read_text(encoding="utf-8")
    for _ in range(2):
        assert tick(status_file, alive=processes.alive, killer=processes.stop, gh=gh)[0] == "busy"
    assert gh.titles == ["G44: a worker over the time limit could not be stopped"]
    assert 0 < clock.now <= 20  # up to 10 seconds per tick
    assert c.running_path().exists() and ledger_rows() == []
    assert status_file.read_text(encoding="utf-8") == before


def test_g44_6_when_gh_fails_the_tick_still_says_busy(status_file, clock):
    write_running(claude_pid=CLAUDE, started=OVER_LIMIT)
    processes, gh = Processes(CLAUDE, survives=[CLAUDE]), IssueGh()
    gh.down = True
    assert tick(status_file, alive=processes.alive, killer=processes.stop, gh=gh)[0] == "busy"
    assert c.running_path().exists()


def test_g44_6_a_worker_that_needs_a_few_seconds_to_end_is_recorded(
    status_file, ledger_rows, clock
):
    write_running(claude_pid=CLAUDE, started=OVER_LIMIT)
    processes, gh = Processes(CLAUDE, survives=[CLAUDE]), IssueGh()
    clock.each_sleep = lambda: clock.now >= 3 and processes.running.clear()
    result, _ = tick(status_file, launcher=None, alive=processes.alive, killer=processes.stop,
                     gh=gh)
    assert result == "would-start" and gh.titles == []
    assert ledger_rows()[0].endswith(",stopped: over the time limit")


# G44-7: the runner and `launch` both write running.json.

def claude_starts(monkeypatch, at_start=lambda: None, pid=CLAUDE):
    """Replace the start of claude. Returns the processes that were "started"."""
    started = []

    def popen(command, **options):
        at_start()
        started.append(FakeClaude(pid))
        return started[-1]

    monkeypatch.setattr(c.subprocess, "Popen", popen)
    return started


def test_g44_7_both_pids_when_launch_writes_first(status_file, clock, monkeypatch):
    started = claude_starts(monkeypatch)
    start(status_file)
    c.run_worker("builder", "go")
    assert len(started) == 1
    assert note()["pid"] == RUNNER and note()["claude_pid"] == CLAUDE
    assert note()["agent"] == "builder" and note()["started"] == NOW  # the rest of it stays
    assert json.loads(c.done_path().read_text(encoding="utf-8"))["stdout"] == "{}"


def test_g44_7_both_pids_when_the_runner_is_first(clock, monkeypatch):
    seen = []
    claude_starts(monkeypatch, at_start=lambda: seen.append(note()["pid"]))
    write_running(pid=None)
    clock.each_sleep = lambda: clock.now >= 3 and write_running()  # launch writes its pid late
    c.run_worker("builder", "go")
    assert seen == [RUNNER]  # claude started only after that
    assert note()["pid"] == RUNNER and note()["claude_pid"] == CLAUDE


def test_g44_7_no_runner_pid_after_30_seconds_starts_nothing_and_says_why(clock, monkeypatch):
    started = claude_starts(monkeypatch)
    write_running(pid=None)
    c.run_worker("builder", "go")
    done = json.loads(c.done_path().read_text(encoding="utf-8"))
    assert started == [] and 29 <= clock.now <= 31
    assert done["exit_code"] != 0 and "pid" in done["crash"]


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_g44_7_claude_is_stopped_when_its_pid_cannot_be_saved(clock, monkeypatch, platform):
    started, trees = claude_starts(monkeypatch), []
    write_running()
    real_replace = c.os.replace

    def replace(source, target):
        if Path(target) == c.running_path():
            raise OSError("disk full")
        real_replace(source, target)

    monkeypatch.setattr(c.os, "replace", replace)
    monkeypatch.setattr(c, "stop_tree", lambda pid, *args, **options: trees.append(pid))
    monkeypatch.setattr(c.sys, "platform", platform)
    c.run_worker("builder", "go")
    if platform == "win32":
        assert trees == [CLAUDE]
    else:  # claude leads no group there, and the group of the runner would end the runner too
        assert trees == [] and started[0].killed
    assert json.loads(c.done_path().read_text(encoding="utf-8"))["exit_code"] != 0


def test_g44_7_a_note_that_windows_refuses_for_a_moment_is_written_again(clock, monkeypatch):
    # Windows refuses to replace a file that another process is reading at that moment.
    started, refusals = claude_starts(monkeypatch), [PermissionError(), PermissionError()]
    write_running()
    real_replace = c.os.replace

    def replace(source, target):
        if Path(target) == c.running_path() and refusals:
            raise refusals.pop()
        real_replace(source, target)

    monkeypatch.setattr(c.os, "replace", replace)
    c.run_worker("builder", "go")
    assert refusals == [] and note()["claude_pid"] == CLAUDE
    assert len(started) == 1 and not started[0].killed


def test_g44_8_the_chiefs_own_run_never_writes_its_pid_into_the_builders_note(
    status_file, ledger_rows, monkeypatch
):
    # The builder's note is there from the moment the chief's claude starts: the worst case.
    started = claude_starts(monkeypatch, at_start=write_running, pid=999)
    assert tick(status_file, launcher=c.real_launcher)[0] == "ran"
    assert len(started) == 1 and ledger_rows()[0].endswith(",ok")
    assert note()["pid"] == RUNNER and "claude_pid" not in note()


def test_g44_9_an_older_note_without_claudes_pid_still_works(status_file, clock):
    write_running()
    gh = IssueGh()
    assert [tick(status_file, gh=gh)[0] for _ in range(3)] == ["busy"] * 3
    assert gh.titles == []  # it does not count as unreadable
    assert sb.read_running(lambda pid: True, NOW)["agent"] == "builder"
    assert sb.read_running(lambda pid: False, NOW) is None
    assert tick(status_file, launcher=None, alive=lambda pid: False)[0] == "would-start"
    assert ("(vanished): runner 4242 gone (no such process), claude pid not saved"
            in status_file.read_text(encoding="utf-8"))


@pytest.mark.parametrize("kind", ["not json", "not an object"])
def test_g44_10_stop_is_the_way_out_of_an_unreadable_note(status_file, kind):
    write_unreadable(kind)
    tick(status_file)
    assert counter_path().exists()
    out = c.stop_worker(lambda: usage(), status_file, NOW, killer=lambda pid: 1 / 0)
    assert "no process" in out.lower() and "pid" in out
    assert not c.running_path().exists() and not counter_path().exists()
    assert tick(status_file, launcher=None)[0] == "would-start"


def test_g44_11_the_board_says_working_while_only_claude_is_alive():
    def top_line(*running):
        return sb.top_line(sb.Inputs("busy", NOW, next_text="Phase 7",
                                     running=sb.read_running(Processes(*running).alive, NOW)))

    write_running(claude_pid=CLAUDE)
    assert "WORKING: builder" in top_line(CLAUDE)
    assert "WORKING: builder" in top_line(RUNNER)
    assert "WORKING" not in top_line()
