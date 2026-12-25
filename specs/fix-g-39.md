# Fix G39: The test sandbox lock (AI-written code cannot reach the server)

Version 1.0 **APPROVED by Gian, 25 Dec 2026 17:10 SGT. Queued 25 Dec 2026.** From Claude chat's review of 25 Dec,
finding 1. Gian: no separate container is available, so the lock is built inside the app.

**Lane: full.** Branch `phase-g-fix-39`, cut from the newest `origin/main`. Builder: commit this spec as
`specs/fix-g-39.md` first. Normal build: plan with `## Steps`, plan review, small steps with tests, code
review (max 3 rounds, results in the plan), full pytest, ruff, smoke check. Commit subjects
"G39 step N". PR into `main`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word**: no
working function may break. This is security code: the reviewer reads every line, not a sample.

**Public repo rule:** made-up data only. Nothing about the work server (its version, folders or whether
the lock works there) in code, tests, PR or issues.

## Assumptions for Gian (yes or no)

1. If the server's Linux does not offer the strong lock, builds **still run** with the basic lock, and
   Admin sees an orange warning. (No = builds stop until it works.) **Recommended: yes while only you
   test. Look at it again before the pilot.**
2. One test run may use up to **2 GB** of memory. **Recommended: yes.**
3. Code under test may **never** use the network or start another program. Tests use a stand-in for the
   AI, a database or a web call. **Recommended: yes.**
4. A blocked action counts as a **failed test**, so the AI gets a fix round to correct it.
   **Recommended: yes.**
5. This is built **next, on its own**, before any other finding. **Recommended: yes.**

Confirmed by Gian, 25 Dec 2026 (17:10 SGT): yes to all five.

## 0. Goal

Code written by the AI can use its own test folder and read Python's libraries. It cannot read or change
anything else, use the network, start a program, or use up the server's memory.

AS400 comparison: today the batch job runs under the app's own user profile. After G39 the job gives up
its authority before the first line of the stranger's program runs, and it cannot get it back.

## 1. Code facts (read and tried 25 Dec at f915e34)

- `src/agents/da_sandbox.py` starts `da_sandbox_runner.py` as a separate process, with an almost empty
  environment and a time limit. Its docstring says it does not block the network or cap memory.
- The process has the **same user** as the app, so file permissions do not protect the app's files.
- Tried with made-up files. Through `run_tests`: code read a file outside the folder, ran a system command
  with a disguised name (`getattr(os, "sys" + "tem")`) and used 1.5 GB. The rule check in
  `da_build_checks.py` flagged neither the file read nor the disguised command.
- **All** sandbox runs go through `run_tests`: requirement tests, code tests, required results, bug tests
  and safety-net tests. One change covers them all.
- `DA_CODEVISION_PYTHON` may be another Python, so the lock uses the standard library only.

**Tried with the prototype in section 9** (Linux, Python 3.14, 13 attacks: file read by Python and by a C
call, database read, folder list, another process's settings, write, system command, subprocess, fork,
signal, TCP, UDP, 3 GB of memory):

| Setup | Stopped |
|---|---|
| Today | 0 of 13 |
| Full lock (Linux) | 13 of 13 |
| Basic lock only (Python's own hook, the Windows case, tried on Linux) | 11 of 13. Not stopped: a file read by a C call, and memory |

- Still working under the full lock: temporary files, SQLite in the test folder, threads, asyncio, dash,
  requests, pydantic, numpy, pandas, openpyxl, faiss, langgraph, time zones.
- 541 related tests: 538 passed. The 3 that failed must change (section 4, T9).
- **Not tried:** Windows itself, the OCP server, real CodeVision code, and Linux on ARM.

## 2. Pieces

### Part A. The lock

| # | Piece |
|---|---|
| A1 | New file `src/agents/da_sandbox_guard.py`, copied into the test folder like the runner. The runner starts it **before** it loads any test or code file. Standard library only |
| A2 | **Files (Linux):** Landlock. Read and write in the test folder, read only in Python's library folders and a short list of system files. Everything else is refused |
| A3 | Only the **parts** of a Python folder (`lib`, `bin` and so on) are readable, never the whole folder. On some servers the app, its `.env` and its database sit inside it |
| A4 | Before a run, the app checks that its database, `.env`, sign-in key, Admin list, logs and index are not in a readable folder. If one is, the lock counts as **not working** (C1) and the app log says which kind of file, without its path |
| A5 | **Calls (Linux):** seccomp. No new process, no new program, no signal to or look into another process, no network. Threads still work |
| A6 | **Memory:** Linux, a limit on the process. Windows, the limit on the Job Object that `da_sandbox_job.py` already makes. `.env` setting `DA_SANDBOX_MEMORY_MB`, default 2048, allowed 512 to 8192 |
| A7 | **Basic lock (every system):** Python's audit hook refuses the same actions and says why in plain words. On Linux it works on top of A2 and A5 |
| A8 | If a part of the lock that this server **does** offer fails to start, the tests do not run. It is a sandbox error ("The sandbox could not start: ..."), not the code's fault, and uses no fix round |
| A9 | `OPENBLAS_NUM_THREADS` and `OMP_NUM_THREADS` are set to 1 in the sandbox environment, so a server with many processors does not reach the memory limit only by loading numpy |
| A10 | Optional `.env` setting `DA_SANDBOX_READ_DIRS`: extra folders, read only, for a library that needs one. Empty by default. A folder that holds one of the files in A4 is refused at start |

### Part B. The rule check catches disguised commands

| # | Piece |
|---|---|
| B1 | `_risky_call_problems` also flags, on `os`, `sys`, `builtins`, `importlib`, `subprocess` and `ctypes`: `getattr` with a name that is not a plain text, or with a risky name; `vars(os)`, `os.__dict__`; and reading `sys.modules[...]` |
| B2 | A harmless plain name stays allowed: `getattr(os, "O_BINARY", 0)` |
| B3 | On an existing program, a line that was already there is never flagged by B1, the same rule as the exit check (G21 A5) |

### Part C. People can see it

| # | Piece |
|---|---|
| C1 | Admin, Repository and index, Server settings: a new line **"Test sandbox lock"** with one value: "Full", "Basic: this server does not offer the full lock" (orange), "Basic: Windows" or "Not working: <reason>" (red). It fills after the tab shows, like "Tests run with" (G37 C3) |
| C2 | The value comes from a **real try**, with the same Python the tests use: a small run that tries to read a made-up file outside the folder, open a connection and start a program. All three must be refused. The answer is kept until the app restarts |
| C3 | A blocked action shows in the failed test's message: "The test sandbox blocked: <action>". A file shows its name only, never its folder |
| C4 | If the code hides the error (`except Exception: pass`), the run still remembers it. The Build tab shows "Blocked by the test sandbox: <action>" under Layer B. New field `blocked` on `LayerBResult`, an empty list by default |
| C5 | The fix prompt gets one line for a blocked action: use `tempfile` for files, and pass in or replace anything that needs the network, another program or a file outside the test folder |
| C6 | A run that dies at the memory limit says "Stopped: the tests used more than <n> MB of memory", instead of "Not proven" with no reason. Ordinary Python memory errors say the same |
| C7 | The "Honest limits" text in `da_sandbox.py` and the README is rewritten to match section 7. `.env.example` gets the two new settings: the safety hook blocks that file, so Claude chat or Gian adds them |

## 3. Steps (suggested)

1. Tests that pin today's results of every kind of sandbox run.
2. The attack tests (T1), failing first.
3. Part A on Linux. 4. Part A on Windows. 5. Part B. 6. Part C. 7. Full checks, code review, PR.

## 4. Tests

| # | Test |
|---|---|
| T1 | The 13 attacks, each through `run_tests` with made-up files, on Linux |
| T2 | The basic lock alone, on every system: the same attacks, except the C call and memory. Those two are written down as known limits, not skipped silently |
| T3 | Code that works today still works: temporary files, SQLite in memory and in the test folder, threads, asyncio, time zones, printing, reading a file in the copied source |
| T4 | Every library in `requirements.txt` loads under the lock. numpy, pandas and faiss are tried when installed |
| T5 | The app folder inside the Python folder: `.env` still cannot be read (A3), and A4 reports it when it is in a readable part |
| T6 | Landlock not offered (faked): the run goes on with the rest, C1 says "Basic". Landlock offered but failing (faked): the run does not start (A8) |
| T7 | `except Exception: pass` around a blocked action: the Build tab still shows it |
| T8 | Part B: disguised names are flagged, B2 is not, B3 is not |
| T9 | Three old tests change, **and only these**: `test_a_slow_test_is_ended_at_the_time_limit_and_named` and `test_a_child_left_running_by_a_test_that_ended_normally_is_still_ended` start a child process on purpose. They now check that the child is refused, and the clean-up is tested on its own with a harmless process. `test_the_runner_and_the_evidence_helper_stay_standard_library_only` accepts the new guard file and checks it too |
| T10 | Windows: the memory limit works with a `.venv` Python, which starts a second Python. The limit must cover that one too |
| T11 | A build saved before G39 opens as before |
| T12 | A test run is not more than 1 second slower than before (made-up code, wide margin) |

CI (Linux) must really run T1. If Landlock is missing there, the test fails with a clear message instead of
skipping. Windows laptops skip T1 and run T2 and T10.

## Screens and flows this touches

**Admin, Repository and index, Server settings card**

| Item | Mark |
|---|---|
| "Test sandbox lock" line | new |
| "Tests run with" and every other line and button | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Build tab, Layer A and Layer B**

| Item | Mark |
|---|---|
| Layer A problems | changes (value only): new messages from Part B |
| Layer B result, reason block | changes (value only): the memory message (C6) |
| "Blocked by the test sandbox" line | new |
| "Tests run with", progress, files, buttons | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Tests tab and the PDF report**

| Item | Mark |
|---|---|
| A failed test's message | changes (value only): may say "The test sandbox blocked: ..." |
| Every other item | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

- A saved `LayerBResult` has no `blocked`. It reads as an empty list and shows no new line.
- No database table, rulebook field or index changes. A paused build continues, and its next test run uses
  the lock.
- An `.env` without the new settings uses the defaults.

## Protected folders

No step changes `ops/` or `.claude/`. `.env.example` is changed by Claude chat or Gian (C7).

## Out of scope

- A separate container. It stays the better answer if the bank ever offers one.
- Moving the sign-in key away from the database.
- The other findings of 25 Dec.

## 7. Honest limits (also for the README)

- **Windows has the basic lock only.** It stops mistakes and simple tricks, not a determined attacker. Do
  not keep real data or real keys next to a Windows copy that runs AI-written code.
- The code under test shares a process with the test runner, so hostile code could fake its own test
  result. It still cannot reach the server. The Tester's review and the developer's own check stay needed.
- Real CodeVision modules may do something at load time that is now refused, such as opening a log file or
  a connection. The first work test looks for exactly that (line 3 below).
- The lock depends on the server's Linux version. Only C1 on the real server tells which one we have.

## 8. Acceptance criteria (Given / When / Then)

- G39-1 Given a Linux server with the full lock, when code under test tries any of the 13 attacks, then it
  is stopped and nothing outside the test folder is read or changed.
- G39-2 Given normal code and tests, when they run, then the results are the same as before G39.
- G39-3 Given a blocked action, when the run ends, then the developer sees what was blocked, in plain words
  and without a server path.
- G39-4 Given any server, when an Admin opens Server settings, then "Test sandbox lock" shows the result of
  a real try.
- G39-5 Given a server without Landlock, when a build runs, then it finishes with the basic lock and Admin
  sees the warning.
- G39-6 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Work laptop: Admin, Repository and index. "Test sandbox lock" should say "Basic: Windows".
2. **OCP server: open the same line. "Full" is what we want.** If it says anything else, note the words and
   tell Claude chat before the pilot.
3. Run one small build that uses real CodeVision code. If a test says "The test sandbox blocked", note the
   action after it.
4. Run one Enhance request on an existing program, up to the safety-net tests.

## 9. Prototype (tried 25 Dec, Linux x86_64 only)

A starting point, not finished code: it has no Windows memory limit, no A4 check and no screen parts. The
numbers are Linux system call numbers. The plan checks the `aarch64` row against the Linux headers.

```python
"""Copied INTO the sandbox folder. Locks this process before any AI-written code loads.
Standard library only. Prototype by Claude chat, 25 Dec 2026: make it fit the house rules."""

import ctypes
import os
import platform
import struct
import sys

DEVICES = (("/dev/null", 2 | 4), ("/dev/urandom", 4))  # rights: 2 write, 4 read, 8 list
SYSTEM = ("/usr/lib", "/usr/lib64", "/usr/share/zoneinfo", "/lib", "/lib64", "/etc/ld.so.cache",
          "/etc/localtime", "/etc/mime.types")
PARTS = ("lib", "lib64", "bin", "share", "DLLs", "Lib", "Scripts", "pyvenv.cfg")


def readable(extra=()):
    """Python's own library folders. NEVER a whole prefix: the app itself may live inside it."""
    prefixes = {sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix} - {"/usr", "/"}
    found = [os.path.join(prefix, part) for prefix in prefixes for part in PARTS]
    return [p for p in [*found, *SYSTEM, *extra] if os.path.exists(p)]


def limit(megabytes):
    import resource

    resource.setrlimit(resource.RLIMIT_DATA, (megabytes << 20,) * 2)
    resource.setrlimit(resource.RLIMIT_FSIZE, (100 << 20,) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def lock_files(libc, root, folders):
    """Landlock: this process may use its own folder and read Python's folders, nothing else.
    0 = this server does not have it."""
    version = libc.syscall(444, None, ctypes.c_size_t(0), 1)
    if version < 1:
        return 0
    everything = {1: (1 << 13) - 1, 2: (1 << 14) - 1}.get(version, (1 << 15) - 1)
    network = 3 if version >= 4 else 0
    rules = struct.pack("QQ", everything, network)
    handle = libc.syscall(444, rules, ctypes.c_size_t(16 if network else 8), 0)
    if handle < 0:
        raise OSError(ctypes.get_errno(), "file lock: rules")
    for path, rights in [(root, everything & ~1), *((p, 4 | 8) for p in folders), *DEVICES]:
        if not os.path.isdir(path):
            rights &= ~8
        spot = os.open(path, os.O_PATH | os.O_CLOEXEC)
        try:
            if libc.syscall(445, handle, 1, struct.pack("=Qi", rights, spot), 0):
                raise OSError(ctypes.get_errno(), "file lock: folder")
        finally:
            os.close(spot)
    if libc.prctl(38, 1, 0, 0, 0) or libc.syscall(446, handle, 0):
        raise OSError(ctypes.get_errno(), "file lock: start")
    os.close(handle)
    return version


CALLS = {
    "x86_64": (0xC000003E, 41, 56, (57, 58, 59, 62, 101, 200, 310, 311, 322, 424, 425)),
    "aarch64": (0xC00000B7, 198, 220, (221, 129, 117, 130, 270, 271, 281, 424, 425)),
}  # machine: (arch, socket, clone, refused: fork, exec, kill, ptrace, other process, io_uring)


def lock_calls(libc):
    """Seccomp: no new program, no signal to another process, no network. Threads still work."""
    if platform.machine() not in CALLS:
        return False
    arch, socket, clone, refused = CALLS[platform.machine()]
    load, equal, above, bits, end = 0x20, 0x15, 0x35, 0x45, 0x06
    allow, refuse, absent = 0x7FFF0000, 0x00050001, 0x00050026
    steps = [(load, 0, 0, 4), (equal, 1, 0, arch), (end, 0, 0, refuse), (load, 0, 0, 0)]
    if arch == 0xC000003E:
        steps += [(above, 0, 1, 0x40000000), (end, 0, 0, refuse)]
    steps += [(equal, 0, 1, 435), (end, 0, 0, absent)]  # clone3: the library then uses clone
    for number in refused:
        steps += [(equal, 0, 1, number), (end, 0, 0, refuse)]
    steps += [(equal, 0, 4, clone), (load, 0, 0, 16), (bits, 1, 0, 0x10000), (end, 0, 0, refuse),
              (end, 0, 0, allow)]  # a thread is fine, a new process is not
    steps += [(equal, 0, 3, socket), (load, 0, 0, 16), (equal, 1, 0, 1), (end, 0, 0, refuse),
              (end, 0, 0, allow)]
    code = ctypes.create_string_buffer(b"".join(struct.pack("HBBI", *s) for s in steps))
    program = struct.pack("HxxxxxxP", len(steps), ctypes.addressof(code))
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, program, 0, 0):
        raise OSError(ctypes.get_errno(), "call lock")
    return True


REFUSED = {
    "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork",
    "os.forkpty", "os.kill", "os.killpg", "os.startfile", "os.startfile/2", "pty.spawn",
    "socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo",
    "socket.gethostbyname", "winreg.SetValue", "_winapi.CreateProcess",
    "_winapi.OpenProcess", "_winapi.TerminateProcess",
}
LISTS = {"os.listdir", "os.scandir"}
CHANGES = {"os.mkdir", "os.rmdir", "os.remove", "os.chmod", "os.chown", "os.truncate", "os.utime",
           "sqlite3.connect"}
MOVES = {"os.rename", "os.link", "os.symlink"}


def watch(root, folders):
    """Python's own audit hook: works on Windows too, and gives a readable reason."""
    clean = lambda p: os.path.normcase(os.path.realpath(p))  # noqa: E731
    home, reads = clean(root), [clean(p) for p in folders]
    devices = {clean(os.devnull), clean("/dev/urandom")}
    blocked, busy = [], []

    def outside(path, write):
        if path is None or isinstance(path, int):
            return ""
        spot = clean(os.fsdecode(path))
        allowed = [home] if write else [home, *reads]
        if spot in devices or any(spot == a or spot.startswith(a + os.sep) for a in allowed):
            return ""
        return os.path.basename(spot)

    def refuse(what):
        blocked.append(what)
        raise PermissionError(f"The test sandbox blocked: {what}")

    def hook(event, args):
        if event in REFUSED:
            refuse(event)
        if busy or not (event == "open" or event in LISTS | CHANGES | MOVES):
            return
        busy.append(1)
        try:
            if event == "open":
                mode, flags = args[1] or "", args[2] or 0
                write = bool(set(mode) & set("wax+")) or bool(
                    flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
                name = outside(args[0], write)
            elif event in MOVES:
                name = outside(args[0], True) or outside(args[1], True)
            elif event == "sqlite3.connect" and args[0] in (":memory:", ""):
                name = ""
            else:
                name = outside("." if args[0] is None else args[0], event not in LISTS)
        finally:
            busy.pop()
        if name:
            refuse(f"{event} outside the test folder ({name})")

    sys.addaudithook(hook)
    return blocked


def start(root, megabytes, extra=()):
    folders = readable(extra)
    state = {"files": 0, "calls": False}
    if sys.platform == "linux":
        libc = ctypes.CDLL(None, use_errno=True)
        limit(megabytes)
        state = {"files": lock_files(libc, root, folders), "calls": lock_calls(libc)}
    state["blocked"] = watch(root, folders)
    return state
```
