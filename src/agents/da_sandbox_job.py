"""Windows only: a Job Object that ends every process in it when it is closed (fix batch C, P27).

AS400 comparison: like ending a subsystem, every job running in it ends with it. `taskkill /T`
walks the tree from the parent, so it finds nothing once the runner has exited and left an orphan
child. A job does not care who the parent was. Standard library only (`ctypes`).
"""

import ctypes
from ctypes import wintypes

from da_logging import get_logger

logger = get_logger(__name__)

JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
KILL_ON_JOB_CLOSE, LIMIT_JOB_MEMORY = 0x2000, 0x0200
PROCESS_SET_QUOTA, PROCESS_TERMINATE, PROCESS_SUSPEND_RESUME = 0x0100, 0x0001, 0x0800
# Popen flag: the process is made but does not run yet, so it is in the job before its first step.
START_ASLEEP = 0x00000004


class _Basic(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _Extended(ctypes.Structure):
    _fields_ = [
        ("Basic", _Basic),
        ("IoCounters", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def _kernel32():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    return kernel32


def wake(pid: int) -> None:
    """Let a process that was started asleep run. OSError when Windows refuses."""
    kernel32 = _kernel32()
    process = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
    if not process:
        raise OSError("the runner could not be reached")
    try:
        ntdll = ctypes.WinDLL("ntdll")
        ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
        if ntdll.NtResumeProcess(process) != 0:
            raise OSError("the runner could not be woken")
    finally:
        kernel32.CloseHandle(process)


class KillOnCloseJob:
    """`KillOnCloseJob.start(pid)` returns a job holding that process, or None when this Windows
    gives no job (the caller then falls back to taskkill). `close()` ends every process in it.

    Fix G39 (A6): `megabytes` is the most memory of all processes in the job together, because the
    Python of a `.venv` starts a second Python and that one runs the tests. When there is a job but
    the process cannot join it, that is an OSError: a run without its limit must not start."""

    def __init__(self, kernel32, handle):
        self._kernel32 = kernel32
        self._handle = handle

    @classmethod
    def start(cls, pid: int, megabytes: int | None = None) -> KillOnCloseJob | None:
        kernel32 = _kernel32()
        handle = cls._make(kernel32)
        if not handle:
            logger.warning("Job Object not available: the tests run without a memory limit")
            return None
        job = cls(kernel32, handle)
        if not (job._set_limits(megabytes) and job._join(pid)):
            job.close()
            raise OSError("the memory limit could not be put on")
        return job

    @staticmethod
    def _make(kernel32):
        return kernel32.CreateJobObjectW(None, None)

    def _set_limits(self, megabytes: int | None) -> bool:
        info = _Extended()
        info.Basic.LimitFlags = KILL_ON_JOB_CLOSE
        if megabytes:
            info.Basic.LimitFlags |= LIMIT_JOB_MEMORY
            info.JobMemoryLimit = megabytes << 20
        return bool(self._kernel32.SetInformationJobObject(
            self._handle, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
            ctypes.sizeof(info)))  # fmt: skip

    def _join(self, pid: int) -> bool:
        process = self._kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not process:
            return False
        try:
            return bool(self._kernel32.AssignProcessToJobObject(self._handle, process))
        finally:
            self._kernel32.CloseHandle(process)

    def close(self) -> None:
        if self._handle:
            self._kernel32.CloseHandle(self._handle)  # kill-on-close: every process in it ends
            self._handle = None
