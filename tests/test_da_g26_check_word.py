"""Fix G26 B4: a Tester check whose kept findings are all FYI reads "Passed, N FYI"."""

from agents.da_test_report_pdf import report_pdf  # noqa: F401  (the PDF reads the same word)
from agents.da_tester_review import check_result_text
from pydantic_classes.da_tester_models import CheckResult, Finding


def _finding(n: int, severity: str, kept: bool = True) -> Finding:
    return Finding(finding_id=f"F-{n}", check=6, severity=severity, message="m", kept=kept)


def _check(count: int) -> CheckResult:
    return CheckResult(number=6, name="Judgement rules kept", state="failed", findings=count)


def test_four_fyi_findings_read_passed_with_the_count():
    findings = [_finding(n, "fyi") for n in range(1, 5)]

    assert check_result_text(_check(4), findings) == "Passed, 4 FYI"


def test_one_should_fix_keeps_failed_with_the_count():
    findings = [_finding(1, "should_fix"), _finding(2, "fyi")]

    assert check_result_text(_check(2), findings) == "Failed (2)"
    assert check_result_text(_check(1), [_finding(1, "should_fix")]) == "Failed (1)"


def test_a_must_fix_keeps_failed_and_a_dropped_finding_is_not_counted():
    assert check_result_text(_check(1), [_finding(1, "must_fix")]) == "Failed (1)"
    findings = [_finding(1, "fyi"), _finding(2, "must_fix", kept=False)]
    assert check_result_text(_check(1), findings) == "Passed, 1 FYI"


def test_the_other_states_read_as_before():
    passed = CheckResult(number=1, name="n", state="passed")
    warning = CheckResult(number=7, name="n", state="warning", findings=2)
    not_run = CheckResult(number=4, name="n", state="not_run")

    assert check_result_text(passed, []) == "Passed"
    assert check_result_text(warning, []) == "Warning (2)"
    assert check_result_text(not_run, []) == "Not run"
