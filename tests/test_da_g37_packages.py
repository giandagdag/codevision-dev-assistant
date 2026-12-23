"""Fix G37 step 5 (Part C): the package list and the Python version never hold up an Admin tab.
No other Python is started: the question to it is faked, and "another Python" is only a file."""

import dataclasses
import logging
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from agents import da_admin_timing as timing
from agents import da_installed_packages as ip
from agents import da_sandbox_python as sp
from agents.da_admin_overview import READING_PYTHON, TESTS_RUN_WITH, server_settings_view
from callbacks.screen_callbacks import da_admin_page_callbacks as page_cb
from layouts.da_admin_address import TAB_KEYS
from layouts.da_admin_common import ADMIN_TABS
from layouts.da_admin_page import ADMIN_PATH
from layouts.da_admin_repo_tab import PYTHON_LINE_ID
from tests.da_admin_live import (  # noqa: F401  (admin_live is a fixture)
    admin_live,
    body_of,
    click_tab,
    expect,
    open_with_console,
)
from tests.test_da_admin_page import all_text, walk

ADMIN = "admin-0001"
OWN = SimpleNamespace(codevision_python="")
LIST = "yaml\tPyYAML\t6.0\npydantic\tpydantic\t2.9\n"
READING = "Reading the installed packages..."
VERSION_LINE = "Tests run with: CodeVision's Python 3.14.2"


class OtherPython:
    """Stands in for the question to the other Python: counts, and can be slow or fail."""

    def __init__(self):
        self.asked: list[str] = []
        self.seconds = 0.0
        self.fails = False

    def __call__(self, _path, args):
        kind = "version" if args[-1] == sp._VERSION_CODE else "list"
        self.asked.append(kind)
        time.sleep(self.seconds)
        if self.fails:
            return None
        return "3.14.2\n" if kind == "version" else LIST


@pytest.fixture(autouse=True)
def other(monkeypatch):
    """Nothing is known about any Python yet, as in an app that has just started."""
    for module, name in ((ip, "_cache"), (ip, "_last_read"), (sp, "_versions"), (sp, "_failed")):
        monkeypatch.setattr(module, name, {})
    python = OtherPython()
    monkeypatch.setattr(ip, "_probe", python)
    monkeypatch.setattr(sp, "_probe", python)
    return python


@pytest.fixture
def python_file(tmp_path):
    path = tmp_path / "python.exe"
    path.write_text("not a real python")
    return str(path)


def admin(make_settings, **changes):
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN, **changes)


def test_t1_no_tab_starts_the_other_python_when_it_opens(
    make_settings, published_rulebook, other, python_file
):
    settings = admin(make_settings, codevision_python=python_file)
    every = [tab for tab, _, _ in ADMIN_TABS]
    for key, tab in TAB_KEYS.items():
        page_cb.admin_content(settings, ADMIN_PATH, f"?tab={key}")
        page_cb.open_tab_body(settings, tab, every)
    page_cb.run_action(settings, "coding", {"type": "adm-act", "action": "cancel"}, {}, "", None)
    assert other.asked == []


def test_t2_a_slow_list_does_not_slow_the_page(make_settings, published_rulebook, other):
    other.seconds = 3.0
    settings = admin(make_settings)
    page_cb.admin_content(settings, "/")  # nothing is drawn: only the settings are ready
    start = time.monotonic()
    page_cb.admin_content(settings, ADMIN_PATH)
    coding = all_text(page_cb.open_tab_body(settings, "coding", ["coding"]))
    assert time.monotonic() - start < 2.0  # the list alone takes 3 seconds
    assert "Judgement rules" in coding and READING in coding


def test_c2_a_list_that_is_known_shows_directly(make_settings, published_rulebook, other):
    settings = admin(make_settings)
    page_cb.installed_list_action(settings, "", False)
    text = all_text(page_cb.open_tab_body(settings, "coding", ["coding"]))
    assert "PyYAML 6.0" in text and READING not in text
    assert other.asked == ["list"]


def test_c2_an_error_that_is_known_at_once_shows_directly(tmp_path):
    gone = SimpleNamespace(codevision_python=str(tmp_path / "nope.exe"))
    assert ip.installed_if_known(gone).error == sp.MISSING_FILE_TEXT
    assert ip.installed_if_known(OWN) is None


def test_c3_the_python_line_waits_for_nothing_and_is_filled_later(
    make_settings, published_rulebook, other, python_file
):
    settings = admin(make_settings, codevision_python=python_file)
    assert dict(server_settings_view(settings, wait=False))[TESTS_RUN_WITH] == READING_PYTHON

    def line_ids():
        body = page_cb.open_tab_body(settings, "repo", ["repo"])
        return [c for c in walk(body) if getattr(c, "id", None) == PYTHON_LINE_ID], all_text(body)

    waiting, text = line_ids()
    assert len(waiting) == 1 and READING_PYTHON in text and other.asked == []
    assert page_cb.python_line_action(settings) == VERSION_LINE
    waiting, text = line_ids()  # known now: a plain line that asks for nothing
    assert waiting == [] and VERSION_LINE in text and other.asked == ["version"]


def at_the_same_moment(work, people: int = 2) -> list:
    """What `work` gives to each of the people who start it together."""
    ready, answers = threading.Barrier(people), []

    def person():
        ready.wait()
        answers.append(work())

    threads = [threading.Thread(target=person) for _ in range(people)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return answers


@pytest.mark.parametrize("fails", [False, True])
def test_c4_two_people_start_the_other_python_once(other, python_file, fails):
    other.seconds, other.fails = 0.5, fails
    settings = SimpleNamespace(codevision_python=python_file)

    versions = at_the_same_moment(lambda: sp.test_python(settings))
    lists = at_the_same_moment(lambda: ip.installed_packages(OWN))

    assert other.asked == ["version", "list"]
    assert versions[0] == versions[1] and bool(versions[0].error) is fails
    assert lists[0] == lists[1] and bool(lists[0].error) is fails


def test_c4_a_kept_list_does_not_wait_and_check_again_always_reads(other):
    ip.installed_packages(OWN)
    with ip._reading:  # someone else is reading now
        assert ip.installed_packages(OWN).import_names == {"yaml", "pydantic"}
    ip.check_again(OWN)
    ip.check_again(OWN)
    assert other.asked == ["list"] * 3


def test_a1_a_read_writes_its_own_line_and_a_search_does_not(
    make_settings, caplog, python_file
):
    caplog.set_level(logging.INFO, logger=timing.logger.name)
    settings = admin(make_settings, codevision_python=python_file)
    page_cb.python_line_action(settings)
    page_cb.installed_list_action(settings, "", False)
    page_cb.installed_list_action(settings, "yam", False)
    lines = [r.getMessage() for r in caplog.records if r.name == timing.logger.name]
    assert [line.split(":")[0] for line in lines] == ["Admin tab repo", "Admin tab coding"]
    assert "settings" in lines[0] and "package list" in lines[1]
    assert python_file not in "".join(lines) and sys.executable not in "".join(lines)


# --- In a real browser. Skipped when Playwright or its browser is missing. ---


def test_t2_the_rules_show_first_and_the_card_fills_later(
    make_live_page, admin_live, other  # noqa: F811
):
    other.seconds = 3.0
    page, errors = open_with_console(make_live_page, admin_live.url)
    click_tab(page, "coding")
    expect(page.locator("#adm-installed-list")).to_have_text(READING)
    expect(page.locator("#adm-rule-panel")).to_contain_text("Judgement rules")
    expect(page.locator("#adm-installed-list")).to_contain_text("PyYAML 6.0")
    page.locator("#adm-installed-search").fill("yam")
    expect(page.locator("#adm-installed-list")).to_contain_text("1 of 2 shown")
    assert other.asked == ["list"]
    page.get_by_role("button", name="Check again").click()
    page.wait_for_timeout(4000)
    expect(page.locator("#adm-installed-list")).to_contain_text("1 of 2 shown")
    assert other.asked == ["list", "list"] and errors == []


def test_c3_the_python_line_fills_by_itself(
    make_live_page, admin_live, other, python_file, monkeypatch  # noqa: F811
):
    other.seconds = 2.0
    settings = dataclasses.replace(admin_live.settings, codevision_python=python_file)
    monkeypatch.setattr(page_cb, "get_admin_settings", lambda: settings)
    page, errors = open_with_console(make_live_page, admin_live.url)
    click_tab(page, "repo")
    body = body_of(page, "repo")
    expect(body).to_contain_text(READING_PYTHON, use_inner_text=False)  # in the closed card
    expect(body).to_contain_text(VERSION_LINE, use_inner_text=False)
    assert other.asked == ["version"] and errors == []
