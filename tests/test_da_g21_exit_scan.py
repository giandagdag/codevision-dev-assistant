"""Fix G21 A5 and A3 (G21-3, G21-5): the pre-test scan and the early stop."""

import ast
from types import SimpleNamespace

from agents.da_build_checks import NO_EXIT_RULE, _exit_call_problems
from agents.da_build_flow import _exit_scan_note
from agents.da_build_loop import _Run
from pydantic_classes.da_build_models import (
    ErrorFrame,
    LayerAProblem,
    LayerAResult,
    LayerBResult,
    LoadError,
    RoundRecord,
    TestOutcome,
)


def _scan(source: str) -> list[str]:
    return _exit_call_problems(ast.parse(source), source)


def test_calls_outside_the_main_guard_are_flagged():
    for source in (
        "import sys\ndef check(x):\n    sys.exit(1)\n",
        "def check(x):\n    quit()\n",
        "exit(2)\n",
        "import argparse\nargs = argparse.ArgumentParser().parse_args()\n",
    ):
        found = _scan(source)
        assert len(found) == 1 and found[0].startswith("Line ") and NO_EXIT_RULE in found[0]


def test_the_problem_names_the_line_and_the_source_text():
    found = _scan("import sys\n\ndef check(x):\n    sys.exit(1)\n")
    assert found[0].startswith("Line 4: `sys.exit(1)`.")


def test_calls_inside_the_main_guard_are_not_flagged():
    source = (
        "import sys, argparse\n\ndef check(x):\n    return x\n\n"
        'if __name__ == "__main__":\n    args = argparse.ArgumentParser().parse_args()\n'
        "    sys.exit(check(args))\n"
    )
    assert _scan(source) == []


def _round(number, a10=(), tests=(), load=None) -> RoundRecord:
    problems = [LayerAProblem(code="A10", path=p, text=f"Line {n}: x") for p, n in a10]
    layer_b = None
    if tests or load:
        layer_b = LayerBResult(tests=list(tests), load_error=load)
    return RoundRecord(
        request_id="CVDA-2026-0001", build_number=1, round=number,
        layer_a=LayerAResult(problems=problems), layer_b=layer_b,
    )


def _exit_test(line) -> TestOutcome:
    return TestOutcome(
        name="t.test_a", result="error", exception_type="SystemExit",
        frames=[ErrorFrame(file="<sandbox>/src/v.py", line=line, code="sys.exit(1)")],
    )


def _stop(*rounds) -> str:
    run = SimpleNamespace(inp=SimpleNamespace(rounds=list(rounds)))
    return _Run._exit_stalled(run)


def test_two_scan_rounds_at_the_same_line_stop_the_build():
    text = _stop(_round(1, a10=[("src/v.py", 43)]), _round(2, a10=[("src/v.py", 43)]))
    assert "same way in 2 rounds" in text and "v.py line 43" in text


def test_two_exit_test_rounds_at_the_same_place_stop_the_build():
    text = _stop(_round(1, tests=[_exit_test(43)]), _round(2, tests=[_exit_test(43)]))
    assert "v.py line 43" in text


def test_two_import_time_exits_at_the_same_place_stop_the_build():
    load = LoadError(
        kind="import", error_type="SystemExit",
        traceback_tail=['  File "<sandbox>/src/v.py", line 43, in <module>', "    sys.exit(1)"],
    )
    assert "v.py line 43" in _stop(_round(1, load=load), _round(2, load=load))


def test_a_different_place_or_a_single_round_does_not_stop():
    assert _stop(_round(1, tests=[_exit_test(43)]), _round(2, tests=[_exit_test(50)])) == ""
    assert _stop(_round(1, a10=[("src/v.py", 43)])) == ""
    # same exit at the same place found by the scan after a test run is still the same exit
    mixed = _stop(_round(1, tests=[_exit_test(43)]), _round(2, a10=[("src/v.py", 43)]))
    assert "v.py line 43" in mixed
    assert _stop(_round(1, tests=[_exit_test(43)]), _round(2, a10=[("src/v.py", 44)])) == ""


def test_the_tests_tab_says_why_no_test_ran():
    assert "v.py line 43" in _exit_scan_note(_round(1, a10=[("src/v.py", 43)]))
    assert _exit_scan_note(_round(1)) == "" and _exit_scan_note(None) == ""
