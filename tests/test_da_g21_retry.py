"""Fix G21 B2 and B3 (G21-8): one retry for browser tests only, and the CI gate stays strict."""

from pathlib import Path

pytest_plugins = ["pytester"]

CONFTEST = """
import pytest
from tests.da_browser_retry import pytest_runtest_protocol, pytest_terminal_summary  # noqa

@pytest.fixture(scope="session")
def _chromium():
    return None  # stands in for the real browser: only the fixture NAME decides about the retry
"""
# Fails `fail_times` times (counted in a file), then passes.
TESTS = """
from pathlib import Path

def _count(name):
    path = Path(name)
    n = int(path.read_text()) + 1 if path.exists() else 1
    path.write_text(str(n))
    return n

def test_browser_fails_once(_chromium):
    assert _count("once.txt") > 1

def test_browser_fails_twice(_chromium):
    assert False

def test_plain_fails_once():
    assert _count("plain.txt") > 1
"""


def _run(pytester, monkeypatch, github=False):
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(TESTS)
    if github:
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
    else:
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    return pytester.runpytest_inprocess("-p", "no:cacheprovider", "--junitxml=out.xml")


def test_a_browser_test_that_fails_once_passes_and_is_named_flaky(pytester, monkeypatch):
    result = _run(pytester, monkeypatch)
    result.assert_outcomes(passed=1, failed=2)  # fails_once passed; fails_twice and plain stay red
    result.stdout.fnmatch_lines(["FLAKY (passed on retry): *test_browser_fails_once"])
    assert "::warning" not in result.stdout.str()


def test_the_first_failure_is_not_in_the_junit_file(pytester, monkeypatch):
    _run(pytester, monkeypatch)
    xml = (pytester.path / "out.xml").read_text(encoding="utf-8")
    assert xml.count('name="test_browser_fails_once"') == 1
    assert xml.count("<failure") == 2  # one per red test, none for the retried one


def test_a_browser_test_that_fails_twice_stays_red_and_a_plain_test_never_retries(
    pytester, monkeypatch
):
    _run(pytester, monkeypatch)
    assert (pytester.path / "plain.txt").read_text() == "1"  # ran once
    assert (pytester.path / "once.txt").read_text() == "2"  # ran twice


def test_on_github_the_flaky_test_gets_a_warning_annotation(pytester, monkeypatch):
    result = _run(pytester, monkeypatch, github=True)
    result.stdout.fnmatch_lines(["::warning title=FLAKY::*test_browser_fails_once*"])


def test_the_ci_gate_has_no_soft_fail():
    ci = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"
    text = ci.read_text(encoding="utf-8")
    assert "continue-on-error" not in text and "|| true" not in text
