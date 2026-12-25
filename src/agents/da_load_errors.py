"""Fix NP: whose fault is a test file that cannot load? Decided once, from the error itself.

Like reading the message in a failed CALL: "object not found in library list" is the system
administrator's job; "program ended with a wrong parameter" is the programmer's. Plain code, no AI.
"""

import re
from pathlib import Path

from agents.da_check_words import FROZEN_TEST_TEXT, MISSING_LIBRARY_TEXT, NOT_PROVEN_TEXT
from agents.da_evidence_helper import hide_secret
from agents.da_sandbox_guard import BLOCKED_WORDS
from pydantic_classes.da_build_models import ErrorFrame, LayerBResult, LoadError

_MISSING = re.compile(r"No module named '([^']+)'")
_FROM = re.compile(r"cannot import name '[^']+' from '([^']+)'")
# G13 K6: pydantic says "email-validator is not installed, run ..." (no "No module named")
_NOT_INSTALLED = re.compile(r"(?:^|[\s'\"`])([A-Za-z0-9_][\w.\-]*) is not installed\b")
SYSTEM_FAULTS = ("missing_library", "frozen_test")  # the Developer Assistant / server's problem

# G21 A1: code that stops Python itself (sys.exit, argparse). Only SystemExit shows up as a test
# row: unittest re-raises KeyboardInterrupt, so it is listed for the spec's wording only.
EXITS = ("SystemExit", "KeyboardInterrupt")
EXIT_WORDS = "Code stopped the program (sys.exit or command-line parsing)"
# Fix G39 C6: the first words of a memory stop. The sandbox adds the limit.
MEMORY_WORDS = "Stopped: the tests used more than"
# These messages are whole sentences for a person, so no screen puts an exception name around them.
OWN_SENTENCES = (BLOCKED_WORDS, MEMORY_WORDS)
_FILE_LINE = re.compile(r'File "([^"]+)", line (\d+)')


def exit_sentence(place: str = "", many: bool = False) -> str:
    """The one plain sentence for code that exits Python (spec G21 A1). `many`: the whole test
    file could not run (import time), not one test."""
    end = "so the tests could not run" if many else "so this test could not run"
    return f"{EXIT_WORDS} at {place}, {end}." if place else f"{EXIT_WORDS}, {end}."


def load_exit_frames(error: LoadError) -> list[ErrorFrame]:
    """The `File "x", line N` lines of a load error's trace as frames (the source line under each
    one is the frame's code). The trace tail is already cut by the sandbox."""
    frames: list[ErrorFrame] = []
    for line in error.traceback_tail:
        found = _FILE_LINE.search(line)
        if found:
            frames.append(ErrorFrame(file=found.group(1), line=int(found.group(2))))
        elif frames and not frames[-1].code and line.startswith("    "):
            frames[-1].code = line.strip()  # a source line is indented 4 spaces under its File line
    return frames


def load_exit_place(error: LoadError) -> str:
    """'x.py line 43' from the end of a load error's trace, a test file only as a last choice."""
    hits = [(f.file.replace("\\", "/").rsplit("/", 1)[-1], f.line) for f in load_exit_frames(error)]
    code = [hit for hit in hits if not hit[0].startswith("test_")] or hits
    code = [hit for hit in code if hit[0] != "argparse.py"] or code  # his line, not argparse's
    return f"{code[-1][0]} line {code[-1][1]}" if code else ""


def load_error_line(error: LoadError) -> str:
    """'The test file could not load. ImportError: ...', or the exit sentence for an exit."""
    if error.error_type in EXITS:
        return exit_sentence(load_exit_place(error), many=True)
    return f"The test file could not load. {error.error_type}: {error.message}".strip()


def classify_load_error(
    error: LoadError, reference_src: Path, planned_paths: list[str]
) -> tuple[str, str]:
    """(fault, module). fault is missing_library, planned_code or frozen_test; module names the
    missing library (empty otherwise).

    planned_code: the AI can fix it (a wrong name or path in the written code). missing_library:
    the server's Python lacks something nobody here can add. frozen_test: the frozen test itself
    cannot run, and it is never rewritten silently."""
    planned = [path.replace("\\", "/") for path in planned_paths]
    stems = {Path(path).stem for path in planned}
    trace = "\n".join(error.traceback_tail).replace("\\", "/")
    in_planned = any(path in trace for path in planned)
    if error.kind != "import":  # a set-up that fails inside the written code is the AI's to fix
        return ("planned_code" if in_planned else "frozen_test"), ""
    wanted = _MISSING.search(error.message)
    wrong_name = _FROM.search(error.message)
    unlisted = _NOT_INSTALLED.search(error.message)
    if unlisted and not (wanted or wrong_name):  # a package the library itself needs (K6)
        return "missing_library", unlisted.group(1)
    name = (wanted or wrong_name).group(1) if (wanted or wrong_name) else ""
    if name:
        known = name.rsplit(".", 1)[-1] in stems or _in_source(name, reference_src)
        if known:
            return "planned_code", ""
        return "missing_library", name.split(".")[0]
    # Some other error while the file loaded: planned code if its file is in the trace, else the
    # frozen test's own code.
    return ("planned_code" if in_planned else "frozen_test"), ""


# --- what the developer may see (N3): no server path, no secret ---

SANDBOX = "<sandbox>"
TAIL_LINES = 20
# A path: starts at a non-word character, so "and/or" is not one. Brackets and commas end it.
_PART = r"[^\s'\"<>:|*?()\[\]\\/,]"
_PATH = re.compile(rf"(?<![\w.])(?:[A-Za-z]:)?[\\/](?:{_PART}+[\\/])*{_PART}*")


def _swap_path(match: re.Match) -> str:
    parts = match.group(0).replace("\\", "/").split("/")
    named = [i for i, part in enumerate(parts) if part.startswith("da_sandbox_")]
    if named:
        rest = parts[named[0] + 1 :]
    elif "src" in parts:  # keep the tail from src on, so the file can still be found
        rest = parts[parts.index("src") :]
    else:
        rest = parts[-1:]
    rest = [part for part in rest if part]
    return f"{SANDBOX}/{'/'.join(rest)}" if rest else SANDBOX


def hide_sandbox(text: str) -> str:
    """Server paths become `<sandbox>/...` (the part from src on is kept) and a line that looks
    like a secret becomes [hidden] (the same patterns D1 uses, one line at a time)."""
    return "\n".join(hide_secret(_PATH.sub(_swap_path, line)) for line in text.split("\n"))


def clean_result(result: LayerBResult) -> None:
    """Hide paths and secrets in what Layer B saved, so nothing unsafe is stored or drawn."""
    error = result.load_error
    if error is not None:
        error.message = hide_sandbox(error.message)
        error.traceback_tail = [hide_sandbox(line) for line in error.traceback_tail][-TAIL_LINES:]
    for item in result.tests:
        item.message = hide_sandbox(item.message)
        item.traceback_tail = [hide_sandbox(line) for line in item.traceback_tail][-TAIL_LINES:]
        for frame in item.frames:  # G15 R1
            frame.file = hide_sandbox(frame.file)
            frame.code = hide_sandbox(frame.code)


def reason_lines(result: LayerBResult | None) -> list[str]:
    """The reason a run is not clean, as plain lines: a load error with the end of its trace, a
    memory stop (said once), and every Not proven row with its message. Empty when there is
    nothing to explain."""
    if result is None:
        return []
    lines: list[str] = []
    error = result.load_error
    if error is not None:
        lines.append(load_error_line(error))
        lines += error.traceback_tail
    lines += [item.message for item in result.tests if item.message.startswith(MEMORY_WORDS)][:1]
    for item in result.tests:
        if item.result == "not_proven":
            lines.append(f"{item.name}: {item.message or 'Not proven: no result recorded'}")
            lines += item.traceback_tail
    return [hide_sandbox(line) for line in lines]


def _in_source(name: str, reference_src: Path) -> bool:
    top = name.split(".")[0]
    return (reference_src / top).is_dir() or (reference_src / f"{top}.py").is_file()


def load_failed_text(result: LayerBResult) -> str | None:
    """"0 of 6 ran: the test file could not load" for a load error, else None (count as usual)."""
    if result.load_error is None:
        return None
    why = (
        "the code stopped the program (sys.exit or command-line parsing)"
        if result.load_error.error_type in EXITS
        else "the test file could not load"
    )
    return f"{result.ran_count} of {len(result.tests)} ran: {why}"


def is_system_pause(result: LayerBResult | None) -> bool:
    """True when the run stops for a reason that is not the code's: tests that never reported
    (Not proven), or a load error whose fault is the server or a frozen test. No round is used
    and the AI is not called (F3)."""
    if result is None:
        return False
    if result.not_proven:
        return True
    return result.load_error is not None and result.load_error.fault in SYSTEM_FAULTS


def pause_text(result: LayerBResult, who: str = "The Developer Assistant's Python") -> str:
    """The sentence for a system pause. `who` names the Python that ran the tests (Fix G3)."""
    error = result.load_error
    if error is None or error.fault not in SYSTEM_FAULTS:
        return NOT_PROVEN_TEXT
    if error.fault == "missing_library":
        return MISSING_LIBRARY_TEXT.format(who=who, module=missing_module(error))
    return FROZEN_TEST_TEXT.format(message=_first_line(error.message))


def missing_module(error: LoadError) -> str:
    match = _MISSING.search(error.message) or _FROM.search(error.message)
    if match:
        return match.group(1).split(".")[0]
    unlisted = _NOT_INSTALLED.search(error.message)
    return unlisted.group(1) if unlisted else "a library"


def _first_line(text: str) -> str:
    lines = text.strip().splitlines()
    return lines[0][:200] if lines else "(no message)"
