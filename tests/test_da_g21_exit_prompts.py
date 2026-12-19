"""Fix G21 A4 and A2 (G21-2, G21-4): the prompts say why exiting Python is wrong."""

import ast
import json

import pytest

from agents import da_build_agent as agent
from agents import da_build_checks as checks
from agents.da_build_checks import EXIT_ADVICE, NO_EXIT_RULE
from agents.da_build_checks import build_failure_report as build_report
from pydantic_classes.da_build_models import (
    Contract,
    ErrorFrame,
    FailureItem,
    FailureReport,
    LayerAResult,
    LayerBResult,
    LoadError,
)
from tests.da_build_play import CREATE, MODIFY, make_context

FRAMES = [
    ErrorFrame(file="<sandbox>/tests/T7/test_t.py", line=9, code="check('x')"),
    ErrorFrame(file="<sandbox>/src/username_validator.py", line=43, code="sys.exit(1)"),
]


@pytest.fixture
def context(seed_rulebook):
    return make_context(seed_rulebook)


def _report(**changes) -> FailureReport:
    item = FailureItem(
        test_id="T-1", criterion_id="AC-1", expected="Prints TOO SHORT.", message="1",
        result="error", exception_type="SystemExit", frames=FRAMES,
    ).model_copy(update=changes)
    return FailureReport(items=[item])


def test_the_generator_prompt_holds_the_shared_rule(context):
    contract = _fake_contract()
    for action, path, text in (("create", CREATE, ""), ("modify", MODIFY, "x = 1\n")):
        prompt = agent.build_code_prompt(context, contract, path, action, 1, "T", text)
        assert NO_EXIT_RULE in prompt
    assert 'if __name__ == "__main__":' in NO_EXIT_RULE and '"prints"' in NO_EXIT_RULE


def test_the_fix_prompt_for_an_exit_has_the_cause_and_the_source_line():
    text = checks.report_for_generator(_report(), ["src/username_validator.py"])

    assert EXIT_ADVICE.format(line=43) in text
    assert "in <sandbox>/src/username_validator.py line 43: sys.exit(1)" in text
    assert NO_EXIT_RULE in text
    assert "The test expected printed output" not in text  # not the G15 advice for a raise
    assert "test_t.py" not in text


def test_an_exit_at_import_time_gets_the_same_fix_prompt():
    error = LoadError(
        kind="import", error_type="SystemExit", message="1",
        traceback_tail=[
            # clean_result has already swapped the server path for <sandbox> when a run is saved
            '  File "<sandbox>/tests/T7/test_t.py", line 3, in <module>',
            "    import username_validator",
            '  File "<sandbox>/src/username_validator.py", line 43, in <module>',
            "    sys.exit(1)",
            "SystemExit: 1",
        ],
    )
    layer_b = LayerBResult(load_error=error, tests=[])
    report = build_report(LayerAResult(), layer_b, [], "", ["src/username_validator.py"])
    text = checks.report_for_generator(report, ["src/username_validator.py"])

    assert EXIT_ADVICE.format(line=43) in text and "in <sandbox>/src/username_validator.py" in text
    assert "line 43: sys.exit(1)" in text


def test_other_errors_keep_the_g15_advice():
    text = checks.report_for_generator(
        _report(exception_type="ValueError", message="bad"), ["src/username_validator.py"]
    )
    assert "The test expected printed output but the code raised ValueError." in text
    assert NO_EXIT_RULE not in text


def test_a_prints_criterion_still_gives_a_callable_function_with_the_fake_provider(
    context, make_settings
):
    contract = _fake_contract()
    client = agent.get_build_client(make_settings(llm_provider="fake"), "generator")
    prompt = agent.build_code_prompt(context, contract, CREATE, "create", 1, "T", "")
    result = agent.write_code(client, context, prompt, "create")

    tree = ast.parse(result.value.text)
    assert any(isinstance(node, ast.FunctionDef) for node in tree.body)
    assert "sys.exit" not in result.value.text and "parse_args" not in result.value.text


def _fake_contract() -> Contract:
    return Contract.model_validate(
        json.loads(agent.scripted_build_reply(f"{agent.CONTRACT_MARKER}\n"))
    )
