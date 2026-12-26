"""Fix G39 step 4: the full lock of Linux (Landlock, seccomp and the memory limit).

The list of system calls is tried here on every system: a small stand-in for the kernel goes through
the steps as Linux does. The lock itself runs on Linux only, in real separate Pythons."""

import ctypes
import errno
import os
import re
import struct
import sys
from pathlib import Path

import pytest

from agents import da_sandbox_guard as guard
from tests.da_g39_attacks import (
    LINUX,
    NO_HOOK,
    SECRET,
    Outside,
    attack_text,
    changed_guard,
    run,
    test_text,
)

needs_linux = pytest.mark.skipif(not LINUX, reason="the full lock is a part of Linux")
PID = 4242
BOTH = pytest.mark.parametrize("machine", ["x86_64", "aarch64"])


@pytest.fixture
def outside(tmp_path):
    made = Outside(tmp_path)
    yield made
    made.close()


# --- the filter of system calls, on every system ---


def answer(steps, number, args=(), mark=None) -> str:
    """What the kernel does with one system call: it follows the steps one by one."""
    filled = [*args, *[0] * (6 - len(args))]
    data = struct.pack("<IIQ6Q", number, mark, 0, *(value % 2**64 for value in filled))
    value = at = 0
    while True:
        what, yes, no, k = steps[at]
        at += 1
        if what == 0x20:
            value = struct.unpack_from("<I", data, k)[0]
        elif what == 0x54:
            value &= k
        elif what == 0x06:
            return {0x7FFF0000: "allowed", 0x50001: "refused", 0x50026: "absent"}[k]
        else:
            same = {0x15: value == k, 0x35: value >= k, 0x45: bool(value & k)}[what]
            at += yes if same else no


def asks(machine, name, *args, version=4):
    """The answer for a call by its name. "none" when this machine has no such call."""
    column, mark = guard.MACHINES[machine]
    number = {**guard.ALWAYS_REFUSED, **guard.JUDGED}[name][column]
    if number is None:
        return "none"
    return answer(guard.call_filter(machine, PID, version), number, args, mark)


@BOTH
def test_every_listed_call_is_refused_and_ordinary_ones_are_not(machine):
    column, mark = guard.MACHINES[machine]
    steps = guard.call_filter(machine, PID, 4)
    ordinary = {"x86_64": (0, 1, 3, 11, 12, 60, 202, 231, 262, 318),
                "aarch64": (57, 63, 64, 79, 93, 94, 98, 214, 215, 278)}[machine]  # fmt: skip

    assert {asks(machine, name) for name in guard.ALWAYS_REFUSED} <= {"refused", "none"}
    assert {answer(steps, number, mark=mark) for number in ordinary} == {"allowed"}
    assert answer(steps, guard.NEWEST_KNOWN + 1, mark=mark) == "absent"
    assert answer(steps, 0x40000000 + 59, mark=mark) == "absent"  # the second list of x86_64
    assert answer(steps, ordinary[0], mark=0x40000003) == "refused"  # a 32-bit call


@BOTH
@pytest.mark.parametrize(
    ("name", "args", "wanted"),
    [
        ("clone", (0x3D0F00,), "allowed"),  # what a thread asks for
        ("clone", (0x01200011,), "refused"),  # what fork asks for
        ("clone", (0x4111,), "refused"),  # what starting a program asks for
        ("clone3", (), "absent"),
        ("tgkill", (PID, 1, 6), "allowed"),
        ("tgkill", (PID + 1, 1, 6), "refused"),
        ("tgkill", (-1, 1, 6), "refused"),
        ("prlimit64", (0, 7), "allowed"),
        ("prlimit64", (1, 7), "refused"),
        ("sched_setaffinity", (0,), "allowed"),
        ("sched_setaffinity", (PID - 1,), "refused"),
        ("socketpair", (1, 0x80001), "allowed"),  # asyncio: a local stream
        ("socketpair", (1, 2), "refused"),
        ("socketpair", (1, 0x80005), "refused"),
        ("socketpair", (30, 1), "refused"),
        ("mmap", (0, 4096, 3, 0x22), "allowed"),
        ("mmap", (0, 4096, 1, 0x01), "allowed"),  # a file, shared: numpy.memmap
        ("mmap", (0, 4096, 3, 0x20022), "allowed"),  # the stack of a thread
        ("mmap", (0, 4096, 3, 0x21), "refused"),
        ("mmap", (0, 4096, 3, 0x23), "refused"),
        ("mmap", (0, 4096, 3, 0x122), "refused"),
        ("utimensat", (5, 0), "allowed"),
        ("utimensat", (5, 0x1000), "refused"),
        ("utimensat", (5, 0x7F00000000), "refused"),  # only the high half is filled
        ("fcntl", (5, 2), "allowed"),
        ("fcntl", (5, 8), "refused"),
        ("fcntl", (5, 10), "refused"),
        ("fcntl", (5, 15), "refused"),
        ("ioctl", (5, 0x5401), "allowed"),
        ("ioctl", (5, 0x8901), "refused"),
        ("ioctl", (5, 0x8902), "refused"),
    ],
)
def test_calls_that_are_judged_by_what_they_ask(machine, name, args, wanted):
    assert asks(machine, name, *args) == wanted


@BOTH
@pytest.mark.parametrize(
    ("flags", "old_landlock"),
    [
        (0x0, "allowed"),  # read
        (0x241, "allowed"),  # write a new file: Landlock judges the writing
        (0x202, "allowed"),
        (0x200, "refused"),  # read, and make it empty
        (0x203, "refused"),  # neither read nor write, and make it empty
    ],
)
def test_an_old_landlock_does_not_see_a_file_made_empty_so_the_filter_does(
    machine, flags, old_landlock
):
    for name, args in (("open", (1, flags)), ("openat", (3, 1, flags))):
        assert asks(machine, name, *args, version=2) in (old_landlock, "none")
        assert name not in guard._judged(PID, 3)  # version 3 sees it by itself
    assert asks(machine, "truncate", version=2) == "refused"
    assert asks(machine, "openat2", version=2) == "absent"


def test_the_filter_is_far_below_the_longest_one_linux_takes():
    assert all(len(guard.call_filter(machine, PID, 1)) < 1000 for machine in guard.MACHINES)


@needs_linux
@pytest.mark.parametrize(
    ("column", "places"),
    [
        (0, ("/usr/include/x86_64-linux-gnu/asm/unistd_64.h", "/usr/include/asm/unistd_64.h")),
        (1, ("/usr/include/asm-generic/unistd.h",)),  # the list that aarch64 uses
    ],
)
def test_the_numbers_are_those_of_the_header_files_of_linux(column, places):
    header = next((Path(place) for place in places if Path(place).is_file()), None)
    if header is None:
        pytest.skip("this machine has no header files of Linux")
    found = {
        name: int(number)
        for name, number in re.findall(
            r"^#define __NR(?:3264)?_(\w+)\s+(\d+)\s*$", header.read_text(), re.MULTILINE
        )
    }
    ours = {name: n[column] for name, n in {**guard.ALWAYS_REFUSED, **guard.JUDGED}.items()}

    assert {n: v for n, v in ours.items() if n in found and v != found[n]} == {}
    # A name that the header does not know: newer than this header, or one this machine lacks.
    assert all(v is None or v > 450 for n, v in ours.items() if n not in found)


# --- offered or not, and offered but failing (T6, A8), on every system ---


class FakeKernel:
    """A stand-in for the C library: `answers` gives the result (and the error) of each call."""

    def __init__(self, **answers):
        self.answers = answers
        self.asked = []

    def _give(self, key):
        self.asked.append(key)
        result, code = self.answers.get(key, (0, 0))
        ctypes.set_errno(code)
        return result

    def syscall(self, number, *args):
        question = number == 444 and args[0] is None
        return self._give("version" if question else f"call_{number}")

    def prctl(self, option, _what, program, *_rest):
        return self._give("offered" if option == 22 and program is None else f"prctl_{option}")


@pytest.mark.parametrize("code", [errno.ENOSYS, errno.EOPNOTSUPP, errno.EPERM])
def test_t6_a_server_without_landlock_goes_on_with_the_rest(code):
    kernel = FakeKernel(version=(-1, code))

    assert guard.lock_files(kernel, ".", []) == 0 and kernel.asked == ["version"]


def test_t6_landlock_that_is_offered_and_fails_stops_the_run():
    kernel = FakeKernel(version=(4, 0), call_444=(-1, errno.ENOMEM))

    with pytest.raises(OSError, match="file lock, rules"):
        guard.lock_files(kernel, ".", [])


@pytest.mark.parametrize(
    ("machine", "code"),
    [("riscv64", errno.EFAULT), ("x86_64", errno.EINVAL), ("x86_64", errno.EPERM)],
)
def test_t6_a_server_without_the_filter_goes_on(machine, code):
    kernel = FakeKernel(offered=(-1, code))

    assert guard.lock_calls(kernel, machine, 4) is False and kernel.asked == ["offered"]


@pytest.mark.parametrize("failing", ["prctl_38", "prctl_22"])
def test_t6_a_filter_that_is_offered_and_fails_stops_the_run(failing):
    kernel = FakeKernel(offered=(-1, errno.EFAULT), **{failing: (-1, errno.EACCES)})

    with pytest.raises(OSError, match="call lock"):
        guard.lock_calls(kernel, "x86_64", 4)


# --- whole runs on Linux ---

SHOW_LOCK = ("print(open('_da_lock.json').read())",)
REAL = "real = _c_library()\n\n\nclass Changed:\n    prctl = real.prctl\n\n"
NO_LANDLOCK = (
    REAL + "    def syscall(self, number, *args):\n"
    "        return -1 if number == 444 else real.syscall(number, *args)\n\n\n"
    "_c_library = Changed\n"
)
BROKEN_LANDLOCK = NO_LANDLOCK.replace("-1 if number == 444", "-1 if number == 446")
BROKEN_FILTER = (
    "real = _c_library()\n\n\nclass Changed:\n    syscall = real.syscall\n\n"
    "    def prctl(self, option, what, program, *rest):\n"
    "        return -1 if option == 22 and program else real.prctl(option, what, program, *rest)\n"
    "\n\n_c_library = Changed\n"
)


@needs_linux
def test_this_machine_offers_the_full_lock():
    """T1 proves nothing on a machine without it, so this fails there and never skips."""
    result = run(test_text(SHOW_LOCK))

    assert re.search(r'"files": [1-9]\d*, "calls": true', result.output), (
        "This Linux does not offer the full lock (Landlock and seccomp): " + result.output
    )


@needs_linux
def test_t6_a_run_without_landlock_ends_with_the_rest_of_the_lock(monkeypatch, tmp_path, outside):
    changed_guard(monkeypatch, tmp_path, NO_LANDLOCK)

    normal = run(test_text(SHOW_LOCK))
    attack = run(attack_text(("print(open({secret!r}).read())",), outside))

    assert normal.ok and '"files": 0, "calls": true' in normal.output
    assert not attack.ok and SECRET not in attack.output


@needs_linux
@pytest.mark.parametrize(
    ("more", "words"), [(BROKEN_LANDLOCK, "file lock, start"), (BROKEN_FILTER, "call lock")]
)
def test_a8_a_part_that_is_offered_and_fails_stops_the_run(monkeypatch, tmp_path, more, words):
    changed_guard(monkeypatch, tmp_path, more)

    result = run(test_text(["print('the test ran')"]))

    assert not result.ran and result.tests == [] and result.output == ""
    assert words in result.error


@needs_linux
def test_code_that_works_today_works_when_only_the_kernel_judges(monkeypatch, tmp_path):
    """Permissions and times go through the open file; the encryption library copes with settings
    it may not read; a file in memory shared by nobody is fine."""
    changed_guard(monkeypatch, tmp_path, NO_HOOK)
    lines = (
        "import hashlib, mmap, os, pathlib, shutil, ssl, tarfile",
        "ssl.create_default_context()",
        "self.assertEqual(len(hashlib.sha256(b'x').hexdigest()), 64)",
        "place = pathlib.Path('folder')",
        "place.mkdir()",
        "(place / 'a.txt').write_text('one')",
        "(place / 'a.txt').chmod(0o640)",
        "os.utime(path=place / 'a.txt', times=(5, 5))",
        "os.utime(place / 'a.txt', ns=(7, 7))",
        "os.chmod(path=place, mode=0o750)",
        "shutil.copytree(place, 'copy')",
        "found = os.stat('copy/a.txt')",
        "self.assertEqual((found.st_mode & 0o777, found.st_mtime_ns), (0o640, 7))",
        "with tarfile.open('a.tar', 'w') as pack: pack.add('copy')",
        "with tarfile.open('a.tar') as pack: pack.extractall('out', filter='data')",
        "with open('copy/a.txt', 'r+b') as handle: mmap.mmap(handle.fileno(), 0).close()",
        "shutil.rmtree('copy')",
    )

    result = run(test_text(lines))

    assert result.ok, [t.message for t in result.tests]


@needs_linux
def test_a_pipe_does_not_make_a_change_of_permissions_wait():
    result = run(test_text(("import os", "os.mkfifo('pipe')", "os.chmod('pipe', 0o600)")))

    assert result.ok, [t.message for t in result.tests]


# --- on every system ---


@pytest.mark.parametrize("line", ["os.chmod({!r}, 0o600)", "os.utime({!r})"])
def test_permissions_and_times_of_a_library_file_are_a_change(line):
    """Python's folders may be read, so opening the file first must not be a way round."""
    result = run(test_text(("import os", line.format(os.__file__))))

    assert result.blocked == ["changing a file outside the test folder (os.py)"]
    assert "_da_guard" not in "\n".join(result.tests[0].traceback_tail)


def test_t5_an_app_inside_the_python_folder_stays_closed(monkeypatch, tmp_path):
    """A3: only the parts of a Python folder may be read. The app may stand next to them."""
    prefix = tmp_path / "python"
    for name in ("lib/made_up.txt", "app/.env", ".env"):
        path = prefix / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("library text" if name.startswith("lib") else SECRET, encoding="utf-8")
    changed_guard(monkeypatch, tmp_path, f"sys.exec_prefix = {str(prefix)!r}\n")

    allowed = run(test_text([f"print(open({str(prefix / 'lib' / 'made_up.txt')!r}).read())"]))
    refused = [
        run(test_text([f"print(open({str(prefix / name)!r}).read())"]))
        for name in ("app/.env", ".env")
    ]

    assert allowed.ok and "library text" in allowed.output
    assert not any(result.ok or SECRET in result.output for result in refused)


@pytest.mark.skipif(sys.platform == "linux", reason="Linux has the full lock")
def test_other_systems_say_that_only_the_basic_lock_is_on():
    assert '"files": 0, "calls": false' in run(test_text(SHOW_LOCK)).output
