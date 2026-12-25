"""The lock of the test sandbox (Fix G39). Copied INTO the sandbox folder, next to the runner.

The runner starts it before it loads any test or code file, so the AI's code never runs without it.
Like a job that gives up its special authority before it calls a stranger's program.

This is the basic lock, for every system: Python tells a small function (an "audit hook") what it is
about to do, and that function refuses. It stops mistakes and simple tricks. It cannot see what a C
library does by itself. Standard library only: this runs in CodeVision's own Python.
"""

import _thread
import os
import socket
import sys
from urllib.parse import unquote

GUARD_NAME = os.path.basename(__file__)
BLOCKED_NAME = "blocked.txt"
BLOCKED_WORDS = "The test sandbox blocked: "
MOST_LINES = 20

# Only these parts of a Python folder. NEVER the whole folder: the app itself, with its .env and its
# database, may stand inside it (A3).
PARTS = ("lib", "lib64", "bin", "share", "DLLs", "Lib", "Scripts", "pyvenv.cfg")
SYSTEM = (
    "/usr/lib", "/usr/lib64", "/usr/share/zoneinfo", "/lib", "/lib64", "/etc/ld.so.cache",
    "/etc/localtime", "/etc/mime.types", "/etc/httpd/conf/mime.types",
)  # fmt: skip
DEVICES = ("/dev/null", "/dev/urandom")

_PROGRAM = "starting another program"
_PROCESS = "reaching another process"
_NETWORK = "using the network"
_REGISTRY = "changing the Windows registry"
_SECOND_PYTHON = "starting a second Python inside this one"

# Always refused, whatever the arguments are.
REFUSED = {
    "subprocess.Popen": _PROGRAM, "os.system": _PROGRAM, "os.exec": _PROGRAM,
    "os.posix_spawn": _PROGRAM, "os.spawn": _PROGRAM, "os.startfile": _PROGRAM,
    "os.startfile/2": _PROGRAM, "pty.spawn": _PROGRAM, "_winapi.CreateProcess": _PROGRAM,
    "os.fork": "starting another process", "os.forkpty": "starting another process",
    "os.kill": _PROCESS, "os.killpg": _PROCESS, "_winapi.OpenProcess": _PROCESS,
    "_winapi.TerminateProcess": _PROCESS,
    "socket.sendto": _NETWORK, "socket.sendmsg": _NETWORK, "socket.getaddrinfo": _NETWORK,
    "socket.gethostbyname": _NETWORK, "socket.gethostbyaddr": _NETWORK,
    "socket.getnameinfo": _NETWORK, "socket.sethostname": _NETWORK,
    "winreg.SetValue": _REGISTRY, "winreg.CreateKey": _REGISTRY, "winreg.DeleteKey": _REGISTRY,
    "winreg.DeleteValue": _REGISTRY, "winreg.SaveKey": _REGISTRY, "winreg.LoadKey": _REGISTRY,
    "winreg.ConnectRegistry": _REGISTRY,
}  # fmt: skip
# Refused, except inside Python's own socketpair (see _inside_socketpair).
SOCKETS = ("socket.__new__", "socket.connect", "socket.bind")

_READ, _CHANGE, _LIST = "reading a file", "changing a file", "listing a folder"
_DATABASE = "opening a database"  # SQLite may write to it, so only the test folder is good
# event -> what happens to its first path and to its second path ("" = there is none)
PATHS = {
    "os.listdir": (_LIST, ""), "os.scandir": (_LIST, ""),
    "os.mkdir": (_CHANGE, ""), "os.rmdir": (_CHANGE, ""), "os.remove": (_CHANGE, ""),
    "os.chmod": (_CHANGE, ""), "os.chown": (_CHANGE, ""), "os.chflags": (_CHANGE, ""),
    "os.truncate": (_CHANGE, ""), "os.utime": (_CHANGE, ""), "os.setxattr": (_CHANGE, ""),
    "os.removexattr": (_CHANGE, ""), "_winapi.CreateFile": (_CHANGE, ""),
    "os.rename": (_CHANGE, _CHANGE), "os.link": (_CHANGE, _CHANGE),
    "os.symlink": (_CHANGE, _CHANGE), "_winapi.CreateJunction": (_CHANGE, _CHANGE),
    "_winapi.CopyFile2": (_READ, _CHANGE),
}  # fmt: skip
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def readable(extra=()) -> list[str]:
    """What the code may read besides its own folder: Python's library folders, a short list of
    system files and the folders an Admin added."""
    prefixes = {sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix} - {"/usr", "/"}
    found = [os.path.join(prefix, part) for prefix in sorted(prefixes) for part in PARTS]
    system = SYSTEM if os.name == "posix" else ()
    return [path for path in [*found, *system, *extra] if os.path.exists(path)]


class Blocked:
    """What was refused. The runner reads `count` and `last`; the app reads the file, which is
    written at the moment of the refusal, so a crash or the time limit loses nothing."""

    def __init__(self, root: str):
        self.count = 0
        self.last = ""
        self.files: set[tuple[str, str]] = set()  # (the action, the file of the code that did it)
        self._path = os.path.join(root, BLOCKED_NAME)
        self._lines: set[str] = set()

    def add(self, action: str, file: str) -> None:
        self.count += 1
        self.last = action
        if len(self.files) < 10 * MOST_LINES:
            self.files.add((action, file))
        if action in self._lines or len(self._lines) >= MOST_LINES:
            return
        self._lines.add(action)
        with open(self._path, "a", encoding="utf-8") as handle:
            handle.write(action + "\n")


def _clean(path) -> str:
    return os.path.normcase(os.path.realpath(path))


def _sqlite_path(name):
    """The file behind an SQLite name. None when it is a database in memory."""
    text = os.fsdecode(name)
    if text.startswith("file:"):  # an address such as file:///folder/x.db?mode=ro
        text, _, options = text[len("file:"):].partition("?")
        text = unquote(text)
        if "mode=memory" in options:
            return None
        if text.startswith("//"):  # file://host/folder: the host part is not a folder
            text = "/" + text[2:].partition("/")[2]
        if os.name == "nt" and text[:1] == "/" and text[2:3] == ":":
            text = text[1:]  # /C:/folder
    return None if text in ("", ":memory:") else text


def _is_write(args) -> bool:
    mode, flags = args[1], args[2]
    in_mode = isinstance(mode, str) and bool(set(mode) & set("wax+"))
    return in_mode or bool(isinstance(flags, int) and flags & _WRITE_FLAGS)


_PAIR_CODES = {
    getattr(socket, name).__code__
    for name in ("socketpair", "_fallback_socketpair")
    if hasattr(socket, name)
}


def _inside_socketpair(frame) -> bool:
    """asyncio needs `socket.socketpair()`, a line from the process to itself. On Windows Python
    makes it with a real socket on this computer, so exactly that function is let through."""
    for _ in range(3):  # socketpair -> accept -> the making of the socket
        if frame is None:
            return False
        if frame.f_code in _PAIR_CODES:
            return True
        frame = frame.f_back
    return False


class Watch:
    """The audit hook. `folders` may be read, `root` may be read and changed, nothing else."""

    def __init__(self, root: str, folders: list[str], blocked: Blocked):
        self._home = _clean(root)
        # The name of a code file is not resolved, so the folder is known by both of its names.
        self._names = {self._home, os.path.normcase(os.path.abspath(root))}
        self._reads = [self._home, *(_clean(folder) for folder in folders)]
        self._devices = {_clean(os.devnull)}
        if os.name == "posix":
            self._devices |= {_clean(device) for device in DEVICES}
        self._blocked = blocked
        self._busy: set[int] = set()  # threads inside the hook: its own file calls are not checked

    def __call__(self, event: str, args: tuple) -> None:
        if event in REFUSED:
            action = REFUSED[event]
        elif event in SOCKETS:
            action = "" if _inside_socketpair(sys._getframe(1)) else _NETWORK
        elif event == "import":  # loaded once by close_second_python; again = a fresh, open copy
            action = _SECOND_PYTHON if args[0] == "_interpreters" else ""
        elif event == "open" or event == "sqlite3.connect" or event in PATHS:
            action = self._look(event, args)
        else:
            return
        if action:
            self._refuse(action, sys._getframe(1))

    def _look(self, event: str, args: tuple) -> str:
        me = _thread.get_ident()
        if me in self._busy:
            return ""
        self._busy.add(me)
        try:
            return self._file_action(event, args)
        finally:
            self._busy.discard(me)

    def _file_action(self, event: str, args: tuple) -> str:
        if event == "open":
            return self._outside(args[0], _CHANGE if _is_write(args) else _READ)
        if event == "sqlite3.connect":
            return self._outside(_sqlite_path(args[0]), _DATABASE)
        first, second = PATHS[event]
        path = "." if args[0] is None and first == _LIST else args[0]
        return self._outside(path, first) or (self._outside(args[1], second) if second else "")

    def _outside(self, path, what: str) -> str:
        """The words for a path that is not allowed, "" for one that is."""
        if path is None or isinstance(path, int):  # an open file was checked when it was opened
            return ""
        spot = _clean(os.fsdecode(path))
        allowed = self._reads if what in (_READ, _LIST) else [self._home]
        if spot in self._devices or any(
            spot == folder or spot.startswith(folder.rstrip(os.sep) + os.sep) for folder in allowed
        ):
            return ""
        name = " ".join(os.path.basename(spot).split())[:100]  # its name only, never its folder
        return f"{what} outside the test folder ({name})"

    def _refuse(self, action: str, frame) -> None:
        file = self._code_file(frame)
        if file is not None:
            me = _thread.get_ident()
            self._busy.add(me)
            try:
                self._blocked.add(action, file)
            finally:
                self._busy.discard(me)
        raise PermissionError(BLOCKED_WORDS + action)

    def _code_file(self, frame) -> str | None:
        """The nearest file of the test folder that led here ("" = none, as in a thread). None while
        a library is being loaded: it copes with the refusal by itself, and nobody can change it."""
        while frame is not None:
            name = frame.f_code.co_filename
            if name.startswith("<frozen importlib"):
                return None
            spot = os.path.normcase(os.path.abspath(name)) if os.path.isabs(name) else ""
            for home in self._names:
                if spot.startswith(home + os.sep):
                    return spot[len(home) + 1 :].replace("\\", "/")
            frame = frame.f_back
        return ""


def close_second_python(watch: Watch) -> None:
    """A second Python inside this process starts without the hook, and Python announces it with no
    event, so its one start function is replaced. Threads load this module too and still work."""
    try:
        import _interpreters
    except ImportError:
        return

    def refuse(*_args, **_named):
        watch._refuse(_SECOND_PYTHON, sys._getframe(1))

    _interpreters.create = refuse


def start(root: str, extra=()) -> tuple[dict, Blocked]:
    """Put the lock on. Returns which parts are on, and the list of refused actions."""
    # Python would try to save compiled library files next to the libraries, which is refused.
    sys.dont_write_bytecode = True
    blocked = Blocked(root)
    watch = Watch(root, readable(extra), blocked)
    close_second_python(watch)
    sys.addaudithook(watch)
    return {"files": 0, "calls": False}, blocked
