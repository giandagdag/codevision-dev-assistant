"""Fix G9 B1/B2: the exact `given -> output` pairs a criterion states (plain code, no AI).

The Builder is shown these as required results. A pair is only made when the criterion gives
literal arguments and a literal result: a function call `check('abc')` that returns a value, or a
command line in backticks with an output and/or an exit code. Anything vaguer gives no pair."""

import ast
import re
import shlex
from dataclasses import dataclass

from agents.da_prompt_fill import information
from pydantic_classes.da_request_record_models import RequestRecord

HEAD = (
    "\n## Required results\n\nThese results are required. They beat coding habits and every rule "
    "except an exception RX-n.\n\n"
)
RETURN_RULE = (
    "\nWhen a criterion says the function returns a value, return it. Never raise instead. "
    "Raise only where a criterion or decision says an error is raised.\n"
)
_QUOTE = r"""(['"`])(.*?)\1"""
_CALL = re.compile(r"\b([A-Za-z_]\w*)\(([^()]*)\)")
_RETURNS_TEXT = re.compile(rf"\b(?:returns?|outputs?|prints?|shows?|says?)\s+{_QUOTE}", re.I)
_RETURNS_VALUE = re.compile(r"\breturns?\s+(-?\d+(?:\.\d+)?|True|False|None)\b")
_CLI = re.compile(r"`(?:python\s+)?([\w./-]+\.py)((?:\s[^`]*)?)`")
_EXIT = re.compile(r"\bexit code\s+(non-zero|\d+)", re.I)


@dataclass(frozen=True)
class RequiredResult:
    criterion_id: str
    kind: str  # "function" or "cli"
    name: str  # function name, or the script path
    args: tuple
    has_value: bool = False
    value: object = None  # the expected return value, or the expected output text
    exit_code: str = ""  # "non-zero", "0", ... (cli only)

    @property
    def given(self) -> str:
        shown = ", ".join(repr(a) for a in self.args)
        if self.kind == "function":
            return f"{self.name}({shown})"
        return f"{self.name} {shown}".strip()

    def line(self) -> str:
        parts = []
        if self.has_value:
            parts.append(f"{'returns' if self.kind == 'function' else 'output'} {self.value!r}")
        if self.exit_code:
            parts.append(f"exit code {self.exit_code}")
        return f"- {self.criterion_id}: {self.given} -> {', '.join(parts)}"


def _literals(text: str) -> tuple | None:
    if not text.strip():
        return ()
    try:
        value = ast.literal_eval(f"({text},)")
    except (ValueError, SyntaxError):
        return None
    return value if isinstance(value, tuple) else None


def _value(then: str, want_return: bool) -> tuple[bool, object]:
    found = _RETURNS_TEXT.search(then)
    if found:
        return True, found.group(2)
    number = _RETURNS_VALUE.search(then) if want_return else None
    if number:
        return True, ast.literal_eval(number.group(1))
    return False, None


def _function_result(item) -> RequiredResult | None:
    for call in _CALL.finditer(item.when):
        args = _literals(call.group(2))
        has_value, value = _value(item.then, True)
        if args is not None and has_value and "return" in item.then.lower():
            return RequiredResult(item.id, "function", call.group(1), args, True, value)
    return None


def _cli_result(item) -> RequiredResult | None:
    found = _CLI.search(item.when)
    if not found:
        return None
    try:
        args = tuple(shlex.split(found.group(2)))
    except ValueError:
        return None
    has_value, value = _value(item.then, False)
    exit_code = _EXIT.search(item.then)
    if not has_value and not exit_code:
        return None
    code = exit_code.group(1) if exit_code else ""
    return RequiredResult(item.id, "cli", found.group(1), args, has_value, value, code)


def required_results(record: RequestRecord) -> list[RequiredResult]:
    found = []
    for item in record.acceptance_criteria:
        result = _cli_result(item) or _function_result(item)
        if result is not None:
            found.append(result)
    return found


def _defining_path(name: str, code: dict[str, str]) -> str:
    """The code file that has `name` as a top-level function ('' when none or unreadable)."""
    for path, text in code.items():
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        if any(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body):
            return path
    return ""


def check_file(
    pairs: list[RequiredResult], code: dict[str, str]
) -> tuple[str, dict[str, tuple[RequiredResult, str]]]:
    """Fix G9 B3: a small unittest file that runs each function pair once, and a map of test
    method -> (pair, code path). A failure message says what the code really did. A command-line
    pair runs the script as a program of its own (F3), see _cli_method."""
    methods, found = [], {}
    for number, pair in enumerate(pairs):
        if pair.kind == "cli":
            path = _script_path(pair.name, code)
            if path:
                found[f"test_r{number}"] = (pair, path)
                methods.append(_cli_method(f"test_r{number}", pair, path))
            continue
        path = _defining_path(pair.name, code) if pair.has_value else ""
        if not path:
            continue
        module = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        name = f"test_r{number}"
        found[name] = (pair, path)
        methods.append(
            f"    def {name}(self):\n"
            "        try:\n"
            f"            from {module} import {pair.name}\n"
            f"            got = {pair.name}(*{pair.args!r})\n"
            "        except Exception as error:\n"
            '            self.fail("raised " + type(error).__name__ + ": " + str(error))\n'
            f"        if got != {pair.value!r}:\n"
            '            self.fail("returned " + repr(got))\n'
        )
    scripts = any(pair.kind == "cli" for pair, _path in found.values())
    text = "import unittest\n" + (RUN_SCRIPT if scripts else "")
    text += "\n\nclass RequiredResults(unittest.TestCase):\n" + "\n".join(methods)
    return (text if found else ""), found


def _script_path(name: str, code: dict[str, str]) -> str:
    """The code file the command line names ('' when the Builder wrote no such file)."""
    wanted = name.removeprefix("./")
    return next((p for p in code if p == wanted or p.endswith("/" + wanted)), "")


# Goes into the test file. `python tool.py` finds only the modules next to tool.py, and it starts
# with none of them loaded. So the folders of the sandbox leave the import path while the script
# runs, and the modules that came from them are put aside. The other things that a process of its
# own would give each run (output, log, folder, environment, last steps) are put back after it.
RUN_SCRIPT = """

def run_script(path, args):
    import atexit, contextlib, io, logging, os, runpy, sys, threading, traceback
    here = os.path.realpath(os.getcwd())
    folders = {here, os.path.join(here, 'src')}
    own = [p for p in sys.path if os.path.realpath(p or '.') in folders]
    inside = tuple({os.path.join(p or here, '') for p in [*own, here, os.getcwd()]})

    def from_the_sandbox():
        found = {}
        for name, module in list(sys.modules.items()):
            facts = getattr(module, '__dict__', {})
            places = [facts.get('__file__'), *(facts.get('__path__') or ())]
            if name != '__main__' and any(str(p).startswith(inside) for p in places if p):
                found[name] = module
        return found

    class Kept(io.BytesIO):  # what was printed stays, also when the script closes its own stream
        def close(self):
            pass

    def run():
        try:
            runpy.run_path(path, run_name='__main__')
        except SystemExit as stop:
            code = stop.code or 0
            return code if isinstance(code, int) else 1  # sys.exit('text') ends with code 1
        except Exception:
            traceback.print_exc()
            return 1
        return 0

    def at_exit(work, *args, **named):
        last_steps.append((work, args, named))
        return work

    def end():  # what Python does when a program ends: threads, last steps, the rest of the output
        pools, queues = sys.modules.get('concurrent.futures.thread'), {}
        if pools:  # its workers wait for work for ever, so Python tells them that this is the end
            with pools._global_shutdown_lock:
                pools._shutdown = True
            queues = {t: q for t, q in list(pools._threads_queues.items()) if t not in threads}
            for queue in queues.values():
                queue.put(None)
        for thread in threading.enumerate():
            if thread not in threads and (thread in queues or not thread.daemon):
                thread.join()
        while last_steps:
            work, args, named = last_steps.pop()
            try:
                work(*args, **named)
            except Exception:
                traceback.print_exc()
        try:
            sys.stdout.flush()
        except (AttributeError, OSError, ValueError):
            pass  # the script closed it

    raw, last_steps, threads = Kept(), [], threading.enumerate()
    printed = io.TextIOWrapper(raw, encoding='utf-8', write_through=True)
    root, loggers = logging.root, logging.root.manager
    before = (sys.argv, sys.__stdout__, atexit.register, os.getcwd(), dict(os.environ),
              list(sys.path), root.handlers, root.level, loggers.loggerDict, loggers.disable)
    aside = from_the_sandbox()
    for name in aside:
        del sys.modules[name]
    sys.argv, sys.__stdout__, atexit.register = [path, *args], printed, at_exit
    sys.path[:] = [os.path.abspath(os.path.dirname(path)), *(p for p in sys.path if p not in own)]
    root.handlers, loggers.loggerDict, loggers.disable = [], {}, 0
    root.setLevel(logging.WARNING)
    try:
        with contextlib.redirect_stdout(printed):
            code = run()
            end()
    finally:
        if 'concurrent.futures.thread' in sys.modules:
            sys.modules['concurrent.futures.thread']._shutdown = False  # the next run needs pools
        for name in from_the_sandbox():
            del sys.modules[name]
        sys.modules.update(aside)
        (sys.argv, sys.__stdout__, atexit.register, folder, environ,
         sys.path[:], root.handlers, level, loggers.loggerDict, loggers.disable) = before
        root.setLevel(level)
        os.chdir(folder)
        os.environ.clear()
        os.environ.update(environ)
    return raw.getvalue().decode('utf-8', 'replace'), code
"""


def _cli_method(method: str, pair: RequiredResult, path: str) -> str:
    """One test that runs the script with the literal arguments, as its own main program. It runs
    inside the test's process, because the sandbox lets nobody start a second one (Fix G39); the
    time limit of the run ends a script that never stops. Output is compared with trailing spaces
    and line ends stripped; "non-zero" means any non-zero exit code."""
    return (
        f"    def {method}(self):\n"
        "        def flat(text):\n"
        "            return '\\n'.join(line.rstrip() for line in text.strip().splitlines())\n"
        f"        printed, code = run_script({path!r}, {list(pair.args)!r})\n"
        "        out = flat(printed)\n"
        "        seen = []\n"
        f"        if {pair.has_value!r} and out != flat({pair.value or ''!r}):\n"
        "            seen.append('printed ' + repr(out))\n"
        f"        want = {pair.exit_code!r}\n"
        "        if want == 'non-zero' and code == 0:\n"
        "            seen.append('exited with code 0')\n"
        "        elif want.isdigit() and code != int(want):\n"
        "            seen.append('exited with code ' + str(int(code)))\n"
        "        if seen:\n"
        "            self.fail(' and '.join(seen))\n"
    )


def mismatch_text(pair: RequiredResult, path: str, actual: str) -> str:
    """The repair note for one pair: criterion, expected, actual."""
    if pair.kind == "cli":
        expected = ", ".join(
            ([f"print {pair.value!r}"] if pair.has_value else [])
            + ([f"exit with code {pair.exit_code}"] if pair.exit_code else [])
        )
        return (
            f"{pair.criterion_id} requires running {pair.given} to {expected}, but it {actual}. "
            "Change the code so it does exactly this."
        )
    return (
        f"{pair.criterion_id} requires {pair.given} to return {pair.value!r}, "
        f"but it {actual}. Return the required value; do not raise."
    )


def required_results_block(record: RequestRecord) -> str:
    """The Builder prompt part: the pairs (when there are any) and the never-raise rule."""
    lines = [item.line() for item in required_results(record)]
    pairs = information("required results", "\n".join(lines))
    return (f"{HEAD}{pairs}\n" if pairs else "") + RETURN_RULE
