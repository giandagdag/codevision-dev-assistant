"""Fix G15 R3 (step 10): an Error in the repair note names the type, the frames and the advice."""

from agents import da_build_checks as checks
from pydantic_classes.da_build_models import ErrorFrame, FailureItem, FailureReport

FRAMES = [
    ErrorFrame(file="<sandbox>/tests/T6/test_t.py", line=9, code="main()"),
    ErrorFrame(file="<sandbox>/src/other.py", line=3, code="helper()"),
    ErrorFrame(file="<sandbox>/src/word_count_cli.py", line=14, code="count(path)"),
    ErrorFrame(file="<sandbox>/src/word_count_util.py", line=15, code="raise ValueError(x)"),
]


def _report(**changes) -> FailureReport:
    item = FailureItem(
        test_id="T-6", criterion_id="AC-1", expected="Prints INVALID INPUT.",
        message="INVALID INPUT", result="error", exception_type="ValueError", frames=FRAMES,
    ).model_copy(update=changes)
    return FailureReport(items=[item])


def test_an_error_block_has_type_message_two_innermost_planned_frames_and_the_sentence():
    planned = ["src/word_count_util.py", "src/word_count_cli.py"]

    text = checks.report_for_generator(_report(), planned)

    assert "Error in T-6 (AC-1): expected Prints INVALID INPUT." in text
    assert "  ValueError: INVALID INPUT" in text
    assert "in <sandbox>/src/word_count_util.py line 15: raise ValueError(x)" in text
    assert "in <sandbox>/src/word_count_cli.py line 14: count(path)" in text
    assert "other.py" not in text and "test_t.py" not in text  # not planned files
    assert "The test expected printed output but the code raised ValueError." in text
    assert text.index("util.py line 15") < text.index("cli.py line 14")  # innermost first


def test_an_error_with_no_recorded_type_and_a_plain_fail_get_no_block():
    old = checks.report_for_generator(_report(exception_type="", frames=[]), None)
    fail = checks.report_for_generator(_report(result="fail"), None)
    assert "Error in" not in old and "Error in" not in fail


def test_with_no_plan_given_any_code_frame_counts_but_not_the_test_file():
    text = checks.report_for_generator(_report(), None)
    assert "other.py" in text or "word_count_cli.py" in text
    assert "test_t.py" not in text
