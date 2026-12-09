"""G15 R2: the plain words for a test that ended in an exception (an Error, not a failed assert).

Pure code. The frames were cleaned by da_load_errors.clean_result when the run was saved, and every
text here goes through hide_sandbox again, so an older or unclean row is safe too.
"""

from pathlib import PurePosixPath

from agents.da_load_errors import hide_sandbox
from pydantic_classes.da_build_models import ErrorFrame

OLD_ERROR_TEXT = "Error (type not recorded: built before 9 Dec)"


def result_word(result: str, exception_type: str) -> str:
    """The Tests tab Result column for an Error: 'Error: ValueError'."""
    return f"Error: {exception_type}" if exception_type else OLD_ERROR_TEXT


def what_happened(exception_type: str, message: str) -> str:
    """The Build tab line: 'ValueError: INVALID INPUT (raised, not printed)'."""
    if not exception_type:
        return OLD_ERROR_TEXT + (f": {message}" if message else "")
    return hide_sandbox(f"{exception_type}: {message} (raised, not printed)")


def _name(frame: ErrorFrame) -> str:
    return PurePosixPath(frame.file.replace("\\", "/")).name


def _place(frame: ErrorFrame) -> str:
    return f"{_name(frame)} line {frame.line}"


def _code_frames(frames: list[ErrorFrame]) -> list[ErrorFrame]:
    """The frames that are not in a test file: the written code (the test only calls it)."""
    return [f for f in frames if not _name(f).startswith("test_")]


def evidence_sentence(exception_type: str, frames: list[ErrorFrame]) -> str:
    """'Test stopped before it could record evidence: ValueError raised in a.py line 15, called
    from b.py line 14'. With no frames only the type is named."""
    text = f"Test stopped before it could record evidence: {exception_type}"
    code = _code_frames(frames) or frames
    if not code:
        return text
    text += f" raised in {_place(code[-1])}"
    if len(code) > 1:
        text += f", called from {_place(code[-2])}"
    return hide_sandbox(text)
