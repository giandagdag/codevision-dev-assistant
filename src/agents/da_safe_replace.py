"""Fix G48 P1: replace a file that another program may hold for a moment.

On Windows an antivirus or a backup can hold a file just when we replace it, and Windows then
refuses. A moment later it works.

AS400 picture: a record lock with a wait time (WAITRCD). The job waits before it gives up."""

import os
import time
from collections.abc import Callable
from pathlib import Path

# Seconds, 2 together. `da_sandbox_runner.py` has its own copy, because it stands alone.
WAITS = (0.05, 0.1, 0.2, 0.35, 0.5, 0.8)
_sleep = time.sleep  # the tests put a wait without waiting here


def try_again[T](action: Callable[[], T]) -> T:
    """Do it, and again after each wait as long as the file is refused. The last refusal comes out
    as it is, and every other error comes out at once."""
    for seconds in WAITS:
        try:
            return action()
        except PermissionError:
            _sleep(seconds)
    return action()


def replace_file(side: Path, target: Path) -> None:
    try_again(lambda: os.replace(side, target))
