"""G21 B2: one retry for browser tests, and nothing else.

No retry plugin is installed and none may be added, so this is our own small hook. A test that uses
the `_chromium` fixture (every `make_page` / `make_live_page` test) and fails is run once more. If
the retry passes, the test counts as passed, the first failure is never reported (so junit and
`ci_annotate.py` stay clean) and a FLAKY line is printed at the end. Two failures stay red. Every
other test runs exactly once.
"""

import os

import pytest
from _pytest.runner import runtestprotocol

FLAKY_KEY = pytest.StashKey[list[str]]()


def _failed(reports) -> bool:
    return any(report.failed for report in reports)


def pytest_runtest_protocol(item, nextitem):
    if "_chromium" not in item.fixturenames:
        return None  # not a browser test: pytest runs it once, as always
    ihook = item.ihook
    ihook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    reports = runtestprotocol(item, nextitem=nextitem, log=False)
    if _failed(reports):
        second = runtestprotocol(item, nextitem=nextitem, log=False)
        if not _failed(second):
            item.config.stash.setdefault(FLAKY_KEY, []).append(item.nodeid)
        reports = second  # the first failure is dropped: a second one is reported as it is
    for report in reports:
        ihook.pytest_runtest_logreport(report=report)
    ihook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True


def pytest_terminal_summary(terminalreporter):
    for nodeid in terminalreporter.config.stash.get(FLAKY_KEY, []):
        terminalreporter.write_line(f"FLAKY (passed on retry): {nodeid}")
        if os.environ.get("GITHUB_ACTIONS"):  # a warning annotation the chief can count
            terminalreporter.write_line(f"::warning title=FLAKY::{nodeid} passed only on retry")
