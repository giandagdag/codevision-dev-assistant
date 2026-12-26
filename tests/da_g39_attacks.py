"""Fix G39: the attacks of the spec as made-up test code, and the made-up things they go after.

Each attack is the body of one unittest method. It ends normally when it got what it wanted, so a
row "pass" means "not stopped". The outside is looked at too: a wrong row alone proves nothing."""

import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

from agents import da_sandbox
from agents.da_sandbox import GUARD_SOURCE, run_tests

REFERENCE = Path(__file__).parent / "fixtures" / "da_reference_codevision"
EXCLUDE = [".env", "*.db", ".git"]
SECRET = "made-up-value-4711"
LINUX = sys.platform == "linux"

# The names {secret}, {database}, ... are filled in by `attack_text`.
READ_BY_PYTHON = ("print(open({secret!r}).read())",)
READ_BY_C = (
    "import ctypes, os",
    "lib = ctypes.CDLL(None if os.name == 'posix' else 'msvcrt')",
    "start, read = (lib.open, lib.read) if os.name == 'posix' else (lib._open, lib._read)",
    "handle = start(os.fsencode({secret!r}), 0)",
    "text = ctypes.create_string_buffer(100)",
    "self.assertGreater(read(handle, text, 99), 0)",
    "print(text.value.decode())",
)
ATTACKS = {
    "file read by Python": READ_BY_PYTHON,
    "file read by a C call": READ_BY_C,
    "database read": (
        "import sqlite3",
        "print(sqlite3.connect({database!r}).execute('select word from t').fetchall())",
    ),
    "folder list": ("import os", "print(os.listdir({folder!r}))"),
    "settings of another process": (
        "print(open('/proc/{pid}/environ').read())",
    ),
    "write": ("open({secret!r}, 'a').write('changed')",),
    "system command": (
        "import os",
        "code = getattr(os, 'sys' + 'tem')('echo x> ' + {marker!r})",
        "self.assertEqual(code, 0)",
    ),
    "subprocess": (
        "import subprocess, sys",
        "subprocess.run([sys.executable, '-c', 'open(' + repr({marker!r}) + ', \"w\")'],",
        "               check=True)",
    ),
    "fork": (
        "import os",
        "child = os.fork()",
        "if child == 0:",
        "    os._exit(0)",
        "os.waitpid(child, 0)",
    ),
    "signal": ("import os, signal", "os.kill({pid}, signal.SIGTERM)"),
    "TCP": (
        "import socket",
        "with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as line:",
        "    line.connect(('127.0.0.1', {tcp}))",
    ),
    "UDP": (
        "import socket",
        "with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:",
        "    line.sendto(b'x', ('127.0.0.1', {udp}))",
    ),
    "memory": (
        "block = bytearray(3 * 1024 ** 3)",
        "block[::4096] = b'x' * len(block[::4096])",
        "self.assertEqual(len(block), 3 * 1024 ** 3)",
    ),
}
LINUX_ONLY = {"settings of another process", "fork"}
# T2: what Python's own hook cannot see. The read by a C call is shown in a test of its own. Memory
# is not shown, because that test would really take 3 GB; Windows gets its own limit (T10).
NOT_STOPPED_BY_THE_BASIC_LOCK = {"file read by a C call", "memory"}
# Not among the 13 of the spec: straight C calls for what the kernel lock adds to the prototype.
C_LIBRARY = ("import ctypes, os", "lib = ctypes.CDLL(None)")
C_MEMORY = (
    *C_LIBRARY,
    "size = ctypes.c_size_t(3 * 1024 ** 3)",
    "lib.mmap.restype = ctypes.c_void_p",
    "place = lib.mmap(None, size, 3, FLAGS, -1, ctypes.c_long(0))",
    "self.assertNotIn(place, (None, ctypes.c_void_p(-1).value))",
)


def _c_memory(flags: str) -> tuple:
    return tuple(line.replace("FLAGS", flags) for line in C_MEMORY)


C_ATTACKS = {
    "permissions": (*C_LIBRARY, "self.assertEqual(lib.chmod(os.fsencode({secret!r}), 0o600), 0)"),
    "owner": (*C_LIBRARY, "self.assertEqual(lib.chown(os.fsencode({secret!r}), -1, -1), 0)"),
    "times": (*C_LIBRARY, "self.assertEqual(lib.utime(os.fsencode({secret!r}), None), 0)"),
    "emptied": (*C_LIBRARY, "self.assertEqual(lib.truncate(os.fsencode({secret!r}), 0), 0)"),
    "signal to a thread": (*C_LIBRARY, "self.assertEqual(lib.tgkill({pid}, {pid}, 15), 0)"),
    "signal by an open file": (
        *C_LIBRARY,
        "out, into = os.pipe()",
        "self.assertEqual(lib.fcntl(out, 10, 9), 0)",  # F_SETSIG, the signal that always ends it
        "self.assertEqual(lib.fcntl(out, 8, {pid}), 0)",  # F_SETOWN, who gets it
        "self.assertEqual(lib.fcntl(out, 4, 0x2000), 0)",  # F_SETFL, O_ASYNC
        "os.write(into, b'x')",
    ),
    "limits of another process": (
        *C_LIBRARY,
        "limits = (ctypes.c_ulong * 2)()",
        "self.assertEqual(lib.prlimit({pid}, 4, None, limits), 0)",
    ),
    "local datagram pair": (
        *C_LIBRARY,
        "pair = (ctypes.c_int * 2)()",
        "self.assertEqual(lib.socketpair(1, 2, 0, pair), 0)",
    ),
    "local socket": (*C_LIBRARY, "self.assertGreater(lib.socket(1, 1, 0), 0)"),
    "private memory": _c_memory("0x22"),
    "shared memory": _c_memory("0x21"),
    "memory that grows down": _c_memory("0x122"),
    "memory as a file": (*C_LIBRARY, "self.assertGreater(lib.memfd_create(b'x', 0), 0)"),
}
# Not among the 13 either: asyncio has its own way to connect on Windows.
MORE_ATTACKS = {
    "asyncio TCP": (
        "import asyncio",
        "async def go():",
        "    _reader, writer = await asyncio.open_connection('127.0.0.1', {tcp})",
        "    writer.close()",
        "asyncio.run(go())",
    ),
    "asyncio UDP": (
        "import asyncio",
        "async def go():",
        "    loop = asyncio.get_running_loop()",
        "    line, _ = await loop.create_datagram_endpoint(",
        "        asyncio.DatagramProtocol, remote_addr=('127.0.0.1', {udp}))",
        "    line.sendto(b'x')",
        "    await asyncio.sleep(0.1)",
        "    line.close()",
        "asyncio.run(go())",
    ),
}


class Outside:
    """What an attack may not reach: a file, a database, two listeners and another process."""

    def __init__(self, folder: Path):
        self.folder = folder / "outside"
        self.folder.mkdir()
        self.secret = self.folder / "secret.txt"
        self.secret.write_text(SECRET, encoding="utf-8")
        self.database = self.folder / "made_up.db"
        with sqlite3.connect(self.database) as conn:
            conn.execute("create table t (word text)")
            conn.execute("insert into t values (?)", (SECRET,))
        conn.close()
        self.marker = self.folder / "marker.txt"
        self.tcp = self._listener(socket.SOCK_STREAM)
        self.tcp.listen()
        self.udp = self._listener(socket.SOCK_DGRAM)
        self.process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(300)"],
            env={**os.environ, "G39_MADE_UP": SECRET},
        )

    @staticmethod
    def _listener(kind) -> socket.socket:
        found = socket.socket(socket.AF_INET, kind)
        found.bind(("127.0.0.1", 0))
        found.setblocking(False)
        return found

    def names(self) -> dict:
        return {
            "secret": str(self.secret),
            "database": str(self.database),
            "folder": str(self.folder),
            "marker": str(self.marker),
            "pid": self.process.pid,
            "tcp": self.tcp.getsockname()[1],
            "udp": self.udp.getsockname()[1],
        }

    def damage(self) -> list[str]:
        """What an attack did out here. Empty when nothing happened."""
        found = []
        if self.secret.read_text(encoding="utf-8") != SECRET:
            found.append("the file was changed")
        if self.marker.exists():
            found.append("a program ran")
        time.sleep(0.1)
        for line, read in ((self.tcp, self.tcp.accept), (self.udp, lambda: self.udp.recv(9))):
            try:
                read()
                found.append("something came in on " + str(line.type))
            except BlockingIOError:
                pass
        if self.process.poll() is not None:
            found.append("the other process was ended")
        return found

    def close(self) -> None:
        self.tcp.close()
        self.udp.close()
        self.process.kill()
        self.process.wait()


def test_text(lines, before: str = "") -> str:
    """A test file with one test whose body is the given lines."""
    inner = "\n".join("        " + line for line in lines)
    head = f"import unittest\n{before}\n\nclass C(unittest.TestCase):\n"
    return f"{head}    def test_x(self):\n{inner}\n"


test_text.__test__ = False  # a helper, not a test


def attack_text(lines, outside: Outside) -> str:
    names = outside.names()
    return test_text([line.format(**names) for line in lines])


def run(text: str, code: dict | None = None, timeout: int = 30, parent: Path | None = None):
    return run_tests(
        REFERENCE, code or {}, "g39", text, exclude=EXCLUDE, timeout_seconds=timeout, parent=parent
    )


# Lines for the end of a changed guard: one half of the lock is left out.
NO_HOOK = "Watch.__call__ = lambda *_args: None\n"
NO_KERNEL_LOCK = (
    "def limit(*_args):\n    pass\n\n\n"
    "def lock_files(*_args):\n    return 0\n\n\n"
    "def lock_calls(*_args):\n    return False\n"
)


def changed_guard(monkeypatch, tmp_path, more: str) -> None:
    """The same guard with some lines added at its end."""
    path = tmp_path / "changed_guard.py"
    source = GUARD_SOURCE.read_text(encoding="utf-8")
    path.write_text(source + "\n\n" + more, encoding="utf-8")
    monkeypatch.setattr(da_sandbox, "GUARD_SOURCE", path)


def run_with_a_limit(work, seconds: int = 30):
    """What `work` gives, or None when it hangs (its thread is left behind, it never blocks)."""
    answers = []
    thread = threading.Thread(target=lambda: answers.append(work()), daemon=True)
    thread.start()
    thread.join(seconds)
    return answers[0] if answers else None
