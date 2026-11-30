"""Fix CI-1 C1/C6: the CI failure-line script and the workflow switches. Made-up test names only."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "ci_annotate.py"


def junit(failures: int, errors: int = 0, passed: int = 1) -> str:
    cases = [
        f'<testcase classname="tests.test_x" name="test_f{i}">'
        '<failure message="line one, 50%&#10;line two&#10;line three&#10;line four">trace'
        "</failure></testcase>"
        for i in range(failures)
    ]
    cases += [
        f'<testcase classname="tests.test_y.TestK" name="test_e{i}">'
        '<error message="boom"/></testcase>'
        for i in range(errors)
    ]
    cases += [f'<testcase classname="tests.test_p" name="test_ok{i}"/>' for i in range(passed)]
    total = failures + errors + passed
    return (
        f'<testsuites><testsuite tests="{total}" failures="{failures}" errors="{errors}" '
        f'skipped="0">{"".join(cases)}</testsuite></testsuites>'
    )


def run(tmp_path, text: str | None) -> list[str]:
    path = tmp_path / "ci-junit.xml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=True
    )
    return done.stdout.splitlines()


def test_ci_1_failed_and_errored_tests_become_error_lines(tmp_path):
    lines = run(tmp_path, junit(failures=2, errors=1))
    assert lines[0].startswith("::error title=tests/test_x.py%3A%3Atest_f0::")
    assert lines[0].endswith("line one, 50%25%0Aline two%0Aline three")  # 3 lines, escaped
    assert "line four" not in lines[0]
    assert lines[2].startswith("::error title=tests/test_y/TestK.py%3A%3Atest_e0::boom")
    assert lines[-1] == "3 failed, 1 passed, 0 skipped"


def test_ci_1_only_ten_are_shown_then_a_count(tmp_path):
    lines = run(tmp_path, junit(failures=12))
    assert len([x for x in lines if x.startswith("::error")]) == 10
    assert "2 more failed" in lines
    assert lines[-1] == "12 failed, 1 passed, 0 skipped"


def test_ci_1_a_missing_file_never_fails_the_step(tmp_path):
    assert run(tmp_path, None)[0].startswith("no junit file to read")


def test_ci_5_workflow_switches():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "--junitxml=ci-junit.xml" in text and "--durations=15" in text
    assert "timeout-minutes: 30" in text
    assert "if: failure()" in text and "ci_annotate.py ci-junit.xml" in text
