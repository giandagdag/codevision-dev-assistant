"""The lock of the test sandbox (Fix G39). Copied INTO the sandbox folder, next to the runner.

The runner starts it before it loads any test or code file, so the AI's code never runs without it.
Like a job that gives up its special authority before it calls a stranger's program.

Two locks, one on top of the other:
- The full lock, Linux only. The kernel itself refuses: Landlock for files, seccomp for system
  calls, and a limit on memory. It cannot be taken off again, not by a C library either.
- The basic lock, every system. Python tells a small function (an "audit hook") what it is about to
  do, and that function refuses in plain words. It stops mistakes and simple tricks, but it cannot
  see what a C library does by itself.
Standard library only: this runs in CodeVision's own Python.
"""

import _thread
import ctypes
import errno
import os
import socket
import struct
import sys
from urllib.parse import unquote

GUARD_NAME = os.path.basename(__file__)
BLOCKED_NAME = "_da_blocked.txt"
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

# A path outside that is not there: nothing can leak or change, so the system gives its own error
# ("no such file"), which many programs handle. What must be missing depends on the action.
_ITSELF, _ITS_FOLDER, _NEVER = "the path itself", "the folder it would stand in", "no matter what"
WHEN_MISSING = {  # for the first path; every other event: _ITSELF
    "os.mkdir": _ITS_FOLDER, "sqlite3.connect": _ITS_FOLDER, "os.symlink": _NEVER,
    "_winapi.CreateJunction": _NEVER, "_winapi.CreateFile": _NEVER,
}  # fmt: skip

# Kept from before the tested code loads: a stand-in for one of these in a test (mock.patch) must
# not change what the lock sees.
_real_path, _norm_case, _look_at = os.path.realpath, os.path.normcase, os.lstat
_folder_of, _is_absolute, _to_text = os.path.dirname, os.path.isabs, os.fsdecode

# The options of an SQLite address without a file. Only these exact texts: SQLite has its own rules
# for a longer list (the last mode counts), so any other text is judged as a file.
IN_MEMORY = ("mode=memory", "mode=memory&cache=shared", "cache=shared&mode=memory")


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
    return _norm_case(_real_path(path))


def _is_missing(path: str, what: str) -> bool:
    """Only when the system itself says so. Any other error counts as "it is there"."""
    if what == _NEVER or (os.name == "nt" and path.replace("/", "\\").startswith("\\\\")):
        return False  # two slashes on Windows: a pipe, a device or another computer
    try:
        _look_at(path if what == _ITSELF else _folder_of(_real_path(path)))
    except (FileNotFoundError, NotADirectoryError):
        return True
    except (OSError, ValueError):
        return False
    return False


def _sqlite_paths(name) -> list[str]:
    """The files an SQLite name can mean; none for a database in memory. Python does not tell the
    hook whether a name that starts with "file:" is meant as an address, so it is read both ways."""
    text = _to_text(name)
    found = [text]
    if text.startswith("file:"):  # an address such as file:///folder/x.db?mode=ro
        place, _, options = text[len("file:"):].partition("#")[0].partition("?")
        place = unquote(place).partition("\0")[0]  # SQLite stops at both signs too
        if place.startswith("//"):  # file://host/folder: the host part is not a folder
            place = "/" + place[2:].partition("/")[2]
        if options not in IN_MEMORY:
            found.append(place)
    if os.name == "nt":  # SQLite reads /C:/folder as C:/folder
        found = [spot[1:] if spot[:1] == "/" and spot[2:3] == ":" else spot for spot in found]
    return [spot for spot in found if spot not in ("", ":memory:")]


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

    def __init__(self, root: str, folders: list[str], blocked: Blocked, full: bool = False):
        self._home = _clean(root)
        # Linux can open a path as seen from an open folder, and does not tell the hook. So without
        # the full lock a relative path is never trusted to be missing.
        self._trust_relative = full or os.open not in os.supports_dir_fd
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
            if _is_write(args):
                return self._outside(args[0], _CHANGE, _ITS_FOLDER)
            return self._outside(args[0], _READ, _ITSELF)
        missing = WHEN_MISSING.get(event, _ITSELF)
        if event == "sqlite3.connect":
            found = [self._outside(p, _DATABASE, missing) for p in _sqlite_paths(args[0])]
            return next(filter(None, found), "")
        first, second = PATHS[event]
        path = "." if args[0] is None and first == _LIST else args[0]
        found = self._outside(path, first, missing)
        return found or (self._outside(args[1], second, _ITS_FOLDER) if second else "")

    def _outside(self, path, what: str, missing: str) -> str:
        """The words for a path that is not allowed, "" for one that is."""
        if path is None or isinstance(path, int):  # an open file was checked when it was opened
            return ""
        path = _to_text(path)
        spot = _clean(path)
        allowed = self._reads if what in (_READ, _LIST) else [self._home]
        if spot in self._devices or any(
            spot == folder or spot.startswith(folder.rstrip(os.sep) + os.sep) for folder in allowed
        ):
            return ""
        if (self._trust_relative or _is_absolute(path)) and _is_missing(path, missing):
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
            if name == __file__:  # our own os.chmod and os.utime: the caller is the one to name
                frame = frame.f_back
                continue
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


# --- the full lock (Linux) ---

MEGABYTE = 1 << 20
STACK_MEGABYTES = 8
FILE_MEGABYTES = 100

# Landlock's rights, one bit each: 1 start, 2 write, 4 read, 8 list; the others remove and make.
_START, _WRITE, _READ_FILE, _READ_FOLDER = 1, 2, 4, 8
# A device file made in the test folder would open a whole disk when the app runs as root.
_MAKE_DEVICE = (1 << 6) | (1 << 11)
_RIGHTS = {1: (1 << 13) - 1, 2: (1 << 14) - 1}  # version -> all rights it knows
_RIGHTS_FROM_3 = (1 << 15) - 1
_LANDLOCK_CREATE, _LANDLOCK_ADD, _LANDLOCK_START = 444, 445, 446  # the same on every machine
_NO_NEW_RIGHTS, _SET_FILTER = 38, 22  # prctl options


def _c_library():
    return ctypes.CDLL(None, use_errno=True)


def _failed(what: str) -> OSError:
    code = ctypes.get_errno()
    return OSError(code, f"{what}: {os.strerror(code)}")


def limit(megabytes: int) -> None:
    """The most memory, stack and file size of this process. It cannot raise them again."""
    import resource

    def at_most(kind, size):
        hard = resource.getrlimit(kind)[1]
        size = size if hard == resource.RLIM_INFINITY else min(size, hard)
        resource.setrlimit(kind, (size, size))

    at_most(resource.RLIMIT_DATA, megabytes * MEGABYTE)
    at_most(resource.RLIMIT_STACK, STACK_MEGABYTES * MEGABYTE)  # not a part of RLIMIT_DATA
    at_most(resource.RLIMIT_FSIZE, FILE_MEGABYTES * MEGABYTE)
    at_most(resource.RLIMIT_CORE, 0)


def lock_files(libc, root: str, folders: list[str]) -> int:
    """Landlock: this process may use its own folder and read Python's folders, nothing else.
    Returns the version of Landlock, 0 when this server does not offer it."""
    version = libc.syscall(_LANDLOCK_CREATE, None, ctypes.c_size_t(0), 1)
    if version < 1:
        return 0
    everything = _RIGHTS.get(version, _RIGHTS_FROM_3)
    network = 3 if version >= 4 else 0  # no rule gives it back, so no TCP at all
    rules = struct.pack("QQ", everything, network)
    handle = libc.syscall(_LANDLOCK_CREATE, rules, ctypes.c_size_t(16 if network else 8), 0)
    if handle < 0:
        raise _failed("file lock, rules")
    own = everything & ~(_START | _MAKE_DEVICE)
    places = [(root, own), *((folder, _READ_FILE | _READ_FOLDER) for folder in folders)]
    places += [("/dev/null", _READ_FILE | _WRITE), ("/dev/urandom", _READ_FILE)]
    for path, rights in places:
        _allow(libc, handle, path, rights)
    if libc.prctl(_NO_NEW_RIGHTS, 1, 0, 0, 0) or libc.syscall(_LANDLOCK_START, handle, 0):
        raise _failed("file lock, start")
    os.close(handle)
    return version


def _allow(libc, handle: int, path: str, rights: int) -> None:
    if not os.path.isdir(path):
        rights &= ~_READ_FOLDER  # the kernel refuses a folder right on a file
    spot = os.open(path, os.O_PATH | os.O_CLOEXEC)
    try:
        if libc.syscall(_LANDLOCK_ADD, handle, 1, struct.pack("=Qi", rights, spot), 0):
            raise _failed("file lock, folder")
    finally:
        os.close(spot)


# The numbers of the system calls: name -> (x86_64, aarch64), None = that machine has no such call.
# A test compares them with the header files of Linux.
ALWAYS_REFUSED = {
    # a new program or process (clone has a rule of its own: threads are fine)
    "fork": (57, None), "vfork": (58, None), "execve": (59, 221), "execveat": (322, 281),
    # a signal to another process
    "kill": (62, 129), "tkill": (200, 130), "rt_sigqueueinfo": (129, 138),
    "rt_tgsigqueueinfo": (297, 240), "pidfd_send_signal": (424, 424),
    # look into or change another process
    "ptrace": (101, 117), "process_vm_readv": (310, 270), "process_vm_writev": (311, 271),
    "process_madvise": (440, 440), "process_mrelease": (448, 448), "pidfd_open": (434, 434),
    "pidfd_getfd": (438, 438), "kcmp": (312, 272), "perf_event_open": (298, 241),
    "setpriority": (141, 140), "sched_setparam": (142, 118), "sched_setscheduler": (144, 119),
    "sched_setattr": (314, 274), "ioprio_set": (251, 30), "migrate_pages": (256, 238),
    "move_pages": (279, 239),
    # memory and queues that are shared between processes, and the key ring
    "shmget": (29, 194), "shmat": (30, 196), "shmctl": (31, 195), "semget": (64, 190),
    "semop": (65, 193), "semctl": (66, 191), "semtimedop": (220, 192), "msgget": (68, 186),
    "msgsnd": (69, 189), "msgrcv": (70, 188), "msgctl": (71, 187), "mq_open": (240, 180),
    "mq_unlink": (241, 181), "add_key": (248, 217), "request_key": (249, 218),
    "keyctl": (250, 219),
    # memory that the limit does not count
    "memfd_create": (319, 279), "memfd_secret": (447, 447),
    # more authority, or a way round this filter
    "bpf": (321, 280), "userfaultfd": (323, 282), "unshare": (272, 97), "setns": (308, 268),
    "io_uring_setup": (425, 425), "io_uring_enter": (426, 426), "io_uring_register": (427, 427),
    # the network: without a socket the others have nothing to work on
    "socket": (41, 198), "connect": (42, 203),
    # what happens elsewhere on the server
    "syslog": (103, 116), "inotify_add_watch": (254, 27), "fanotify_init": (300, 262),
    # permissions, owner, times and attributes by path: Landlock does not look at them
    "chmod": (90, None), "fchmodat": (268, 53), "fchmodat2": (452, 452), "chown": (92, None),
    "lchown": (94, None), "fchownat": (260, 54), "utime": (132, None), "utimes": (235, None),
    "futimesat": (261, None), "setxattr": (188, 5), "lsetxattr": (189, 6),
    "removexattr": (197, 14), "lremovexattr": (198, 15), "setxattrat": (463, 463),
    "removexattrat": (466, 466), "file_setattr": (469, 469),
}  # fmt: skip
# Refused or not by what they are asked to do (see _judged).
JUDGED = {
    "clone": (56, 220), "clone3": (435, 435), "socketpair": (53, 199), "mmap": (9, 222),
    "utimensat": (280, 88), "fcntl": (72, 25), "ioctl": (16, 29), "tgkill": (234, 131),
    "prlimit64": (302, 261), "sched_setaffinity": (203, 122), "open": (2, None),
    "openat": (257, 56), "openat2": (437, 437), "truncate": (76, 45),
}  # fmt: skip
NEWEST_KNOWN = 469  # a call that is newer than this list "does not exist"
MACHINES = {"x86_64": (0, 0xC000003E), "aarch64": (1, 0xC00000B7)}  # column, the kernel's mark

# One step of the filter: (what, steps to skip when yes, steps to skip when no, value).
_LOAD, _EQUAL, _AT_LEAST, _HAS_BIT, _AND, _END = 0x20, 0x15, 0x35, 0x45, 0x54, 0x06
_ALLOW = (_END, 0, 0, 0x7FFF0000)
_REFUSE = (_END, 0, 0, 0x00050000 | 1)  # "operation not permitted" (EPERM)
_ABSENT = (_END, 0, 0, 0x00050000 | 38)  # "no such call" (ENOSYS): the caller takes another way
_NUMBER, _MACHINE = 0, 4  # where the kernel puts them


def _argument(place: int) -> tuple:
    """Load the low half of an argument (0 = the first one)."""
    return (_LOAD, 0, 0, 16 + 8 * place)


def _only(place: int, values) -> list[tuple]:
    """Allowed only when the argument is one of these."""
    checks = [(_EQUAL, len(values) - at, 0, value) for at, value in enumerate(values)]
    return [_argument(place), *checks, _REFUSE, _ALLOW]


def _never(place: int, values) -> list[tuple]:
    """Refused when the argument is one of these."""
    return [*_only(place, values)[:-2], _ALLOW, _REFUSE]


def _judged(pid: int, files_version: int) -> dict[str, list[tuple]]:
    """The calls that are fine for one use and refused for another."""
    own = _only(0, (0, pid))  # this process itself: Python and numpy use these
    rules = {
        "clone": [_argument(0), (_HAS_BIT, 1, 0, 0x10000), _REFUSE, _ALLOW],  # a thread only
        "clone3": [_ABSENT],  # its wish is out of sight; the C library then uses clone
        "tgkill": own, "prlimit64": own, "sched_setaffinity": own,
        # Local, and a stream: a datagram pair can still send to another program's local socket.
        "socketpair": [_argument(0), (_EQUAL, 0, 3, 1), _argument(1), (_AND, 0, 0, 0xF),
                       (_EQUAL, 1, 0, 1), _REFUSE, _ALLOW],
        # The memory limit leaves out "grows down" memory, and shared memory without a file.
        "mmap": [_argument(3), (_HAS_BIT, 3, 0, 0x100), (_HAS_BIT, 0, 1, 0x20),
                 (_HAS_BIT, 1, 0, 1), _ALLOW, _REFUSE],
        # Times: fine for an open file (no path, so both halves of the address are 0).
        "utimensat": [_argument(1), (_EQUAL, 0, 2, 0), (_LOAD, 0, 0, 28), (_EQUAL, 1, 0, 0),
                      _REFUSE, _ALLOW],
        # "Tell process N with signal S when this line has data" is a way to end another process.
        "fcntl": _never(1, (8, 10, 15)),  # F_SETOWN, F_SETSIG, F_SETOWN_EX
        "ioctl": _never(1, (0x8901, 0x8902)),  # FIOSETOWN, SIOCSPGRP
    }  # fmt: skip
    if files_version < 3:  # an older Landlock does not see that a file is made empty
        def no_emptying(place):  # opening for reading (or for nothing) with "make it empty"
            return [_argument(place), (_HAS_BIT, 0, 4, 0x200), (_AND, 0, 0, 3),
                    (_EQUAL, 2, 0, 1), (_EQUAL, 1, 0, 2), _REFUSE, _ALLOW]  # fmt: skip

        rules |= {"truncate": [_REFUSE], "open": no_emptying(1), "openat": no_emptying(2),
                  "openat2": [_ABSENT]}  # fmt: skip
    return rules


def call_filter(machine: str, pid: int, files_version: int) -> list[tuple]:
    """The whole list of steps the kernel goes through for every system call."""
    column, mark = MACHINES[machine]
    steps = [(_LOAD, 0, 0, _MACHINE), (_EQUAL, 1, 0, mark), _REFUSE, (_LOAD, 0, 0, _NUMBER),
             (_AT_LEAST, 0, 1, NEWEST_KNOWN + 1), _ABSENT]  # fmt: skip
    rules = [(numbers[column], [_REFUSE]) for numbers in ALWAYS_REFUSED.values()]
    rules += [(JUDGED[name][column], rule) for name, rule in _judged(pid, files_version).items()]
    for number, rule in rules:
        if number is not None:
            steps += [(_EQUAL, 0, len(rule), number), *rule]
    return [*steps, _ALLOW]


def lock_calls(libc, machine: str, files_version: int) -> bool:
    """Seccomp: no new program, no signal to another process, no network. Threads still work.
    False when this server does not offer it."""
    # An empty question: a kernel that knows filters says "bad address", another "not valid".
    libc.prctl(_SET_FILTER, 2, None, 0, 0)
    if machine not in MACHINES or ctypes.get_errno() != errno.EFAULT:
        return False
    steps = call_filter(machine, os.getpid(), files_version)
    code = ctypes.create_string_buffer(b"".join(struct.pack("HBBI", *step) for step in steps))
    program = struct.pack("HxxxxxxP", len(steps), ctypes.addressof(code))
    if libc.prctl(_NO_NEW_RIGHTS, 1, 0, 0, 0) or libc.prctl(_SET_FILTER, 2, program, 0, 0):
        raise _failed("call lock")
    return True


def _through_the_open_file(event: str, change):
    """os.chmod or os.utime, but on the opened file. The kernel lock refuses both by path, because
    Landlock does not look at them; a file that it lets this process open may be changed."""

    def on_open_file(path, *args, dir_fd=None, follow_symlinks=True, **named):
        if isinstance(path, int):
            return change(path, *args, **named)
        sys.audit(event, path)  # the basic lock judges it as a change, not only as a read
        flags = os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC  # a pipe must not make it wait
        spot = os.open(path, flags | (0 if follow_symlinks else os.O_NOFOLLOW), dir_fd=dir_fd)
        try:
            return change(spot, *args, **named)
        finally:
            os.close(spot)

    return on_open_file


def start(root: str, extra, megabytes: int) -> tuple[dict, Blocked]:
    """Put the lock on. Returns which parts are on, and the list of refused actions."""
    # Python would try to save compiled library files next to the libraries, which is refused.
    sys.dont_write_bytecode = True
    folders = readable(extra)
    state = {"files": 0, "calls": False}
    if sys.platform == "linux":
        libc = _c_library()
        limit(megabytes)
        state["files"] = lock_files(libc, root, folders)
        state["calls"] = lock_calls(libc, os.uname().machine, state["files"])
        os.chmod = _through_the_open_file("os.chmod", os.chmod)
        os.utime = _through_the_open_file("os.utime", os.utime)
    blocked = Blocked(root)
    watch = Watch(root, folders, blocked, full=bool(state["files"] and state["calls"]))
    close_second_python(watch)
    sys.addaudithook(watch)
    return state, blocked
