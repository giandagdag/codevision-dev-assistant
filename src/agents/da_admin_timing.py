"""How long an Admin tab took to open, and which part was slow (Fix G37, Part A).

One log line for each open: the tab, the total and the seconds of each part. Names and seconds only:
never a path, a person or rule text. The parts are fixed words written in the code.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

from da_logging import get_logger

logger = get_logger(__name__)
# The parts of the line that is open now. Each request has its own, so two people opening Admin at
# the same moment never mix their numbers. None: no line is open, and `part` measures nothing.
_parts: ContextVar[dict[str, float] | None] = ContextVar("admin_tab_parts", default=None)


@contextmanager
def tab_log(tab: str):
    """Times everything inside it and writes the line at the end."""
    parts: dict[str, float] = {}
    token = _parts.set(parts)
    start = perf_counter()
    try:
        yield
    finally:
        _parts.reset(token)
        total = perf_counter() - start
        shown = ", ".join(f"{name} {seconds:.2f} s" for name, seconds in parts.items())
        logger.info("Admin tab %s: total %.2f s%s", tab, total, f" ({shown})" if shown else "")


@contextmanager
def part(name: str):
    """Adds the seconds inside it to the open line, under `name` (a part used twice adds up)."""
    parts = _parts.get()
    if parts is None:
        yield
        return
    start = perf_counter()
    try:
        yield
    finally:
        parts[name] = parts.get(name, 0.0) + perf_counter() - start
