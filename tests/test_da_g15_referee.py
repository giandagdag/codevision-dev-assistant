"""G15 F1 and F2: the same Error twice is a stuck test; the same failure 3 times stops the build."""

from agents import da_error_text as text
from agents import da_test_expectations as expectations
from pydantic_classes.da_build_models import (
    Contract,
    ErrorFrame,
    LayerBResult,
    TestOutcome,
)


def _error(kind="ValueError", message="INVALID INPUT", line=12, code="check_amount(x)"):
    frames = [
        ErrorFrame(file="/box/test_t.py", line=5, code="main(['x'])"),
        ErrorFrame(file="/box/cli.py", line=line, code=code),
    ]
    return TestOutcome(
        name="test_t.T.test_a", result="error", message=message, exception_type=kind, frames=frames
    )


def _run(*outcomes):
    return LayerBResult(ran=True, tests=list(outcomes))


def _contract():
    item = {
        "name": "check_amount", "kind": "function", "args": ["x"], "summary": "checks",
        "error_contract": "raises ValueError",
    }
    return Contract.model_validate({"files": [{"path": "util.py", "items": [item]}]})


def test_f1_same_error_type_and_message_twice_is_stuck():
    stuck = expectations.same_failures(_run(_error()), _run(_error()))
    assert list(stuck) == ["test_a"]


def test_f1_a_different_exception_type_is_progress():
    assert not expectations.same_failures(_run(_error()), _run(_error(kind="KeyError")))


def test_f1_the_note_names_the_call_and_the_contract():
    note = text.contract_note(_error(), _contract())
    assert "check_amount" in note and "raises ValueError" in note and "cli.py line 12" in note


def test_f1_the_note_finds_the_call_when_the_innermost_frame_is_the_callee_raise():
    outcome = _error()
    outcome.frames.append(ErrorFrame(file="/box/util.py", line=3, code="raise ValueError(msg)"))
    note = text.contract_note(outcome, _contract())
    assert "check_amount" in note and "cli.py line 12" in note


def test_f1_no_contract_function_on_the_line_gives_no_note():
    assert text.contract_note(_error(code="print(x)"), _contract()) == ""


def test_f2_same_place_needs_the_same_frame():
    assert text.same_place(_error(), _error())
    assert not text.same_place(_error(), _error(line=13))


def test_f2_the_stop_text_has_the_count_and_the_details():
    said = text.stalled_text(["test_a", "test_b", "test_c"], _error())
    assert said.startswith("Not passing: the same 3 tests failed the same way after 2 rounds.")
    assert "ValueError: INVALID INPUT (raised, not printed)" in said
    assert "raised in cli.py line 12" in said
