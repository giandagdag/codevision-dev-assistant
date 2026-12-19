"""Fix G21 A5 and A3 (G21-3, G21-5): the pre-test scan and the early stop."""

import ast
from types import SimpleNamespace

from agents.da_build_checks import NO_EXIT_RULE, LayerAContext, _exit_call_problems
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


def test_the_guard_must_be_the_main_guard_and_its_else_is_scanned():
    assert _scan('import sys\nif __name__ != "__main__":\n    sys.exit(1)\n')
    assert _scan('import sys\nif __name__ == "__main__":\n    pass\nelse:\n    sys.exit(1)\n')


def test_the_scan_is_off_for_the_developers_own_files(seed_rulebook):
    from agents.da_build_checks import _check_one_file
    from tests.da_build_play import CREATE, make_context

    base = make_context(seed_rulebook)
    source = "def f():\n    exit()\n"
    context = LayerAContext(
        planned_paths=[CREATE], policy=base.policy, contract=SimpleNamespace(files=[]),
        codevision_modules=set(), scan_exits=False,
    )
    assert _check_one_file(CREATE, source, context) == []
    on = LayerAContext(**{**context.__dict__, "scan_exits": True})
    assert [p.code for p in _check_one_file(CREATE, source, on)] == ["A10"]


def test_an_exit_at_import_time_reads_could_not_test_on_every_row(tmp_path):
    import json

    from agents.da_sandbox import _read_results
    from agents.da_test_report import _row
    from agents.da_test_report_pdf import _section_rows
    from layouts.da_build_panel import _evidence_cell, _result_cell
    from pydantic_classes.da_build_models import TestRow

    trace = ['  File "/srv/x/src/v.py", line 43, in <module>', "    sys.exit(1)", "SystemExit: 1"]
    stand_in = {"name": "t.setup", "result": "error", "message": "1", "traceback_tail": trace,
                "standin": "import", "error_type": "SystemExit"}
    (tmp_path / "results.json").write_text(json.dumps({"tests": [stand_in]}))
    run = _read_results(tmp_path, "", False, False, 60, 1, ["t.test_a"])
    row = run.tests[0]
    assert row.result == "not_run" and row.exception_type == "SystemExit"

    shown = TestRow(test_id="T-1", criterion_id="AC-1", description="d", result=row.result,
                    exception_type=row.exception_type, frames=row.frames)
    assert "Could not test" in str(_result_cell(shown))
    assert "v.py line 43" in str(_evidence_cell(shown))
    pdf = _section_rows([_row(row, None, "")])
    assert "Could not test" in pdf[0] and any("v.py line 43" in str(line) for line in pdf[1:])


def test_an_existing_exit_line_of_an_enhance_is_not_flagged():
    before = "def main(argv):\n    return parser.parse_args(argv)\n"
    after = before + "\ndef extra():\n    return 1\n"
    assert _exit_call_problems(ast.parse(after), after, before) == []
    added = after + "\ndef more():\n    quit()\n"
    found = _exit_call_problems(ast.parse(added), added, before)
    assert len(found) == 1 and found[0].startswith("Line 8:")


def test_an_import_time_argparse_exit_names_his_line_not_argparse():
    from agents.da_load_errors import load_exit_place

    load = LoadError(
        kind="import", error_type="SystemExit",
        traceback_tail=[
            '  File "<sandbox>/src/v.py", line 9, in <module>', "    parser.parse_args()",
            '  File "/usr/lib/argparse.py", line 2600, in error', "    self.exit(2)",
        ],
    )
    assert load_exit_place(load) == "v.py line 9"


def test_the_tests_tab_says_why_no_test_ran():
    assert "v.py line 43" in _exit_scan_note(_round(1, a10=[("src/v.py", 43)]))
    assert _exit_scan_note(_round(1)) == "" and _exit_scan_note(None) == ""
