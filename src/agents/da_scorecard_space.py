"""Fix G41 B2 and C2: the AI scorecard's own space, and what is counted in it.

A scorecard run is a thread of the server, next to the threads of the developers. While its space is
set, the index folder and the log of rejected replies are the run's own, and its AI calls are
counted. Only the thread that set it sees it (a context variable), so nobody else notices.

AS400 picture: a library list of its own for one job (QTEMP), so the same programs work on test
files. This file imports no other agent, so every agent may ask it."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Counts:
    """What the AI did during one try."""

    calls: int = 0  # answered or failed
    cut: int = 0
    unusable: int = 0  # an answer the app could not use, or an answer without text
    prompt_tokens: int | None = None  # None: the server gave no counts
    completion_tokens: int | None = None
    models: dict[str, str] = field(default_factory=dict)  # role -> name the server reported

    def add_tokens(self, usage: dict | None) -> None:
        for name in ("prompt_tokens", "completion_tokens"):
            number = (usage or {}).get(name)
            if isinstance(number, int):
                setattr(self, name, (getattr(self, name) or 0) + number)


@dataclass
class Space:
    index_dir: Path
    reply_log: Path
    scorecard_dir: Path  # the real one, next to the real database
    beat: Callable[[], None] = lambda: None  # a sign of life for the job status
    counts: Counts = field(default_factory=Counts)  # a new one for each try
    failed_in_a_row: int = 0  # connection errors, over all tries (B6)


_current: ContextVar[Space | None] = ContextVar("da_scorecard_space", default=None)


def current_space() -> Space | None:
    return _current.get()


@contextmanager
def in_space(space: Space) -> Iterator[Space]:
    token = _current.set(space)
    try:
        yield space
    finally:
        _current.reset(token)


def note_unusable() -> None:
    space = _current.get()
    if space is not None:
        space.counts.unusable += 1
