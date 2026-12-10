"""G15 L3: one part of the request page may fail without taking the whole page down.

A part is one block the page asks the database for (the Refine bar, the history, the handoff
box...). If its builder throws, the part is left out and a red DA-E line goes to the notices
list; the page and the home shell still draw. A Python throw only: a throw inside the browser
(React) is a different layer (see the plan, step 5).
"""

import uuid
from collections.abc import Callable

from da_logging import get_logger

PART_ERROR_TEXT = (
    "Part of this page ({name}) could not be drawn ({code}). Your work is saved. Send this code "
    "and the terminal lines to the Developer Assistant team."
)


def guarded(name: str, build: Callable, *args, notices: list[str], let_through: tuple):
    """Return build(*args), or None when it throws; the message is added to notices.
    Errors in let_through (the page shows those plainly) and PreventUpdate are not hidden."""
    try:
        return build(*args)
    except Exception as error:
        if isinstance(error, let_through) or type(error).__name__ == "PreventUpdate":
            raise
        code = f"DA-E-{uuid.uuid4().hex[:4].upper()}"
        get_logger(__name__).exception("Page part %s failed (%s)", name, code)
        notices.append(PART_ERROR_TEXT.format(name=name, code=code))
        return None
