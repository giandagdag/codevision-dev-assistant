"""G15 R2: the plain words for a test that ended in an exception (an Error, not a failed assert).

Pure code. The frames were cleaned by da_load_errors.clean_result when the run was saved, and every
text here goes through hide_sandbox again, so an older or unclean row is safe too.
"""

from pathlib import PurePosixPath

from agents.da_load_errors import EXITS, OWN_SENTENCES, exit_sentence, hide_sandbox
from pydantic_classes.da_build_models import Contract, ErrorFrame

OLD_ERROR_TEXT = "Error (type not recorded: built before 9 Dec)"
COULD_NOT_TEST = "Could not test"  # G21 A1: the Result column for code that exits Python


def result_word(result: str, exception_type: str) -> str:
    """The Tests tab Result column for an Error: 'Error: ValueError'."""
    if exception_type in EXITS:
        return COULD_NOT_TEST
    return f"Error: {exception_type}" if exception_type else OLD_ERROR_TEXT


NOT_COUNTED_LINE = (
    "This build stopped before the tests ran, so it does not count toward escalation."
)


def _all_ended_in_an_exit(layer_b) -> bool:
    failing = [t for t in layer_b.tests if t.result in ("fail", "error")] if layer_b else []
    return bool(failing) and all(t.exception_type in EXITS for t in failing)


def all_could_not_test(layer_b) -> bool:
    """G23 E1: no test really ran. Every failing test ended in an exit (G21 "Could not test"), or
    the test file failed to load at all (any type; Gian, #165 Option A). The one place to decide."""
    if layer_b is None:
        return False
    # a set-up or tear-down stand-in can show up after tests that really ran: those still count (E2)
    ran = any(t.result in ("pass", "fail", "error") for t in layer_b.tests)
    return _all_ended_in_an_exit(layer_b) or (layer_b.load_error is not None and not ran)


def failed_counts(layer_b, cases: int) -> str:
    """The chat/banner count: '7 of 7 tests failed', or for tests that all ended in an exit
    '7 of 7 tests could not run: the code stopped the program (...)' (G21 A1)."""
    if _all_ended_in_an_exit(layer_b):
        return (f"{layer_b.failed} of {cases} tests could not run: the code stopped the program "
                "(sys.exit or command-line parsing)")
    return f"{layer_b.failed if layer_b else 0} of {cases} tests failed"


def what_happened(exception_type: str, message: str) -> str:
    """The Build tab line: 'ValueError: INVALID INPUT (raised, not printed)'."""
    if exception_type in EXITS:
        return exit_sentence()
    if message.startswith(OWN_SENTENCES):  # G39: the sandbox stopped it, the code raised nothing
        return hide_sandbox(message)
    if not exception_type:
        return OLD_ERROR_TEXT + (f": {message}" if message else "")
    return hide_sandbox(f"{exception_type}: {message} (raised, not printed)")


NOT_AGREED_OLD = "not agreed (request made before 9 Dec)"
NOT_AGREED_YET = "agreed when the build starts"


def how_errors_are_reported(contract_text: str | None) -> tuple[list[str], str]:
    """G15 E1/E4: the Approach tab lines from the frozen contract JSON (None = no build yet).
    Returns (lines, note); the note is set only when there are no lines."""
    if contract_text is None:
        return [], NOT_AGREED_YET
    try:
        contract = Contract.model_validate_json(contract_text)
    except ValueError:  # an unreadable old contract: say nothing is agreed, never crash the tab
        return [], NOT_AGREED_OLD
    lines = []
    for entry in contract.files:
        for item in entry.items:
            if item.error_contract:
                extra = f"; {item.cli_output}" if item.cli_output else ""
                lines.append(f"{item.name} {item.error_contract}{extra}")
    return lines, ("" if lines else NOT_AGREED_OLD)


def _name(frame: ErrorFrame) -> str:
    return PurePosixPath(frame.file.replace("\\", "/")).name


def _place(frame: ErrorFrame) -> str:
    return f"{_name(frame)} line {frame.line}"


def _code_frames(frames: list[ErrorFrame]) -> list[ErrorFrame]:
    """The frames that are not in a test file: the written code (the test only calls it)."""
    return [f for f in frames if not _name(f).startswith("test_")]


def same_place(older, newer) -> bool:
    """G15 F2: two outcomes of one test ended in the same type, message and innermost code frame."""

    def key(item):
        code = _code_frames(item.frames) or item.frames
        last = code[-1] if code else None
        return item.exception_type, item.message, (_name(last), last.line) if last else None

    return key(older) == key(newer)


def contract_note(outcome, contract: Contract) -> str:
    """G15 F1: for a test that raised the same Error twice, name the call and what the contract
    says about it ('' when no contract function is on the failing line)."""
    code = _code_frames(outcome.frames)
    if not outcome.exception_type:
        return ""
    # Innermost first: the innermost frame is often the callee's own `raise`, so walk outwards to
    # the line that calls a function with an error contract.
    for frame in reversed(code):
        for entry in contract.files:
            for item in entry.items:
                if item.error_contract and f"{item.name}(" in frame.code:
                    return hide_sandbox(
                        f"- {outcome.name.rsplit('.', 1)[-1]} raised "
                        f"{outcome.exception_type} twice at {_place(frame)}: "
                        f"`{frame.code.strip()}` calls {item.name}, and the "
                        f"contract says {item.name} {item.error_contract}. "
                        "Call it the way the contract says."
                    )
    return ""


def stalled_text(names: list[str], outcome) -> str:
    """G15 F2: the stop text, with the R2 details when the test ended in an exception."""
    many = f"{len(names)} tests" if len(names) != 1 else "1 test"
    text = f"Not passing: the same {many} failed the same way after 2 rounds."
    if outcome is not None and outcome.exception_type in EXITS:  # the sentence once, with its place
        return text + " " + evidence_sentence(outcome.exception_type, outcome.frames)
    if outcome is not None and outcome.exception_type:
        text += f" {what_happened(outcome.exception_type, outcome.message)}."
        text += " " + evidence_sentence(outcome.exception_type, outcome.frames) + "."
    return text


def evidence_sentence(exception_type: str, frames: list[ErrorFrame]) -> str:
    """'Test stopped before it could record evidence: ValueError raised in a.py line 15, called
    from b.py line 14'. With no frames only the type is named."""
    code = _code_frames(frames) or frames
    if exception_type in EXITS:
        code = [f for f in code if _name(f) != "argparse.py"] or code  # his line, not argparse's
        return hide_sandbox(exit_sentence(_place(code[-1]) if code else ""))
    text = f"Test stopped before it could record evidence: {exception_type}"
    if not code:
        return text
    text += f" raised in {_place(code[-1])}"
    if len(code) > 1:
        text += f", called from {_place(code[-2])}"
    return hide_sandbox(text)
