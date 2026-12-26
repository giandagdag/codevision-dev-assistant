"""Fix G39 step 8: the "Test sandbox lock" line in Admin shows the result of a real try (C1, C2)."""

import dataclasses
import sys
import threading
import time
from pathlib import Path

import pytest
from dash.exceptions import PreventUpdate

from agents import da_sandbox, da_sandbox_python, da_sandbox_try
from agents.da_sandbox import SandboxStartError
from agents.da_sandbox_try import BASIC, BASIC_WINDOWS, FULL, TRYING, sandbox_lock_state
from callbacks.screen_callbacks import da_admin_page_callbacks as page_cb
from layouts.da_admin_repo_tab import SANDBOX_LOCK_ID, sandbox_lock_colour
from pydantic_classes.da_build_models import LayerBResult
from tests.da_admin_live import (  # noqa: F401  (admin_live is a fixture)
    admin_live,
    body_of,
    click_tab,
    expect,
    open_with_console,
)
from tests.da_g39_attacks import LINUX, NO_HOOK, NO_KERNEL_LOCK, changed_guard
from tests.test_da_admin_page import all_text, walk

ADMIN = "admin-0001"
WINDOWS = sys.platform == "win32"
HERE = FULL if LINUX else BASIC_WINDOWS if WINDOWS else BASIC
NOTHING_ON = NO_KERNEL_LOCK + NO_HOOK


@pytest.fixture(autouse=True)
def nothing_known(monkeypatch):
    """As in an app that has just started."""
    monkeypatch.setattr(da_sandbox_try, "_states", {})


@pytest.fixture
def settings(make_settings):
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


# --- the four values, each from a real try ---


def test_g39_4_the_value_of_this_computer(settings):
    assert sandbox_lock_state(settings) == HERE


def test_t6_without_the_kernel_lock_the_value_is_basic(settings, monkeypatch, tmp_path):
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK)

    assert sandbox_lock_state(settings) == (BASIC_WINDOWS if WINDOWS else BASIC)


def test_a_lock_that_refuses_nothing_is_not_working(settings, monkeypatch, tmp_path):
    changed_guard(monkeypatch, tmp_path, NOTHING_ON)

    assert sandbox_lock_state(settings) == (
        "Not working: reading a file outside the test folder was not refused"
    )


@pytest.mark.parametrize(
    ("not_seen", "action"),
    [
        (("socket.",), "using the network"),
        # Linux starts a program with os.posix_spawn, Windows with _winapi.CreateProcess.
        (("subprocess.", "os.", "_winapi."), "starting a program"),
    ],
)
def test_each_of_the_three_actions_must_be_refused(
    settings, monkeypatch, tmp_path, not_seen, action
):
    """"Nobody answers there" and "no such program" are errors too, but they are no lock."""
    more = (
        "real = Watch.__call__\n"
        f"Watch.__call__ = lambda me, event, args: event.startswith({not_seen!r})"
        " or real(me, event, args)\n"
    )
    changed_guard(monkeypatch, tmp_path, NO_KERNEL_LOCK + more)

    assert sandbox_lock_state(settings) == f"Not working: {action} was not refused"


@pytest.mark.skipif(not LINUX, reason="the full lock is a part of Linux")
def test_c2_the_full_lock_is_tried_past_the_hook(settings, monkeypatch, tmp_path):
    """The guard says that both kernel locks are on, but they are not: the C calls find out."""
    more = (
        "def limit(*_args):\n    pass\n\n\ndef lock_files(*_args):\n    return 4\n\n\n"
        "def lock_calls(*_args):\n    return True\n"
    )
    changed_guard(monkeypatch, tmp_path, more)

    assert sandbox_lock_state(settings).startswith("Not working: reading a file")


def test_t5_a_private_file_in_a_readable_part_is_not_working(make_settings, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "exec_prefix", str(tmp_path))
    (tmp_path / "lib").mkdir()

    state = sandbox_lock_state(make_settings(db_path=tmp_path / "lib" / "x.db"))

    assert state == ("Not working: the tests could read the database, the Admin list, "
                     "the sign-in key")  # fmt: skip


def test_a8_a_lock_that_cannot_start_gives_its_reason(settings, monkeypatch, tmp_path):
    changed_guard(monkeypatch, tmp_path, "def start(*_a):\n    raise OSError(1, 'file lock')\n")

    assert sandbox_lock_state(settings) == "Not working: the lock could not be put on (file lock)"


def test_a_reason_never_shows_a_path(settings, monkeypatch, tmp_path):
    def refuse(*_args, **_named):
        raise SandboxStartError(f"no way to use '{tmp_path / 'deep' / 'python'}'")

    monkeypatch.setattr(da_sandbox_try, "_run", refuse)
    first = sandbox_lock_state(settings)
    gone = dataclasses.replace(settings, codevision_python=str(tmp_path / "nope.exe"))

    assert first == "Not working: no way to use '<sandbox>/python'"
    assert sandbox_lock_state(gone) == f"Not working: {da_sandbox_python.MISSING_FILE_TEXT}"


# --- one try, kept until the restart ---


def slow_run(*_args):
    return LayerBResult(timed_out=True), {}


def full_disk(*_args):
    raise OSError(28, "No space left on device")


@pytest.mark.parametrize(
    ("name", "change", "reason"),
    [
        ("_run_the_try", slow_run, "the try did not finish"),
        ("_run_the_try", full_disk, "[Errno 28] No space left on device"),
        ("exposed_to_tests", lambda *_args: None, "the folders that the tests may read could not"
                                                  " be checked"),
    ],
)  # fmt: skip
def test_a_try_without_an_answer_says_so_and_is_not_kept(
    settings, monkeypatch, name, change, reason
):
    with monkeypatch.context() as broken:
        broken.setattr(da_sandbox_try, name, change)
        assert sandbox_lock_state(settings) == f"Not working: {reason}"

    assert sandbox_lock_state(settings) == HERE


def test_c2_two_people_start_one_try_and_it_is_kept(settings, monkeypatch):
    tries, answers = [], []

    def slow(*_args):
        tries.append(1)
        time.sleep(0.3)
        return FULL

    def person():
        answers.append(sandbox_lock_state(settings))

    monkeypatch.setattr(da_sandbox_try, "_try", slow)
    people = [threading.Thread(target=person) for _ in range(2)]
    for thread in people:
        thread.start()
    for thread in people:
        thread.join()

    assert answers == [FULL, FULL] and sandbox_lock_state(settings) == FULL and tries == [1]


def test_the_try_leaves_nothing_behind(settings, monkeypatch, tmp_path):
    monkeypatch.setattr(da_sandbox_try.tempfile, "tempdir", str(tmp_path))

    sandbox_lock_state(settings)

    assert list(tmp_path.iterdir()) == []


# --- on the page ---


@pytest.mark.parametrize(
    ("state", "colour"),
    [(FULL, "inherit"), (BASIC_WINDOWS, "inherit"), (BASIC, "orange"), ("Not working: x", "red")],
)
def test_c1_the_line_and_its_colour(settings, monkeypatch, state, colour):
    monkeypatch.setattr(page_cb, "sandbox_lock_state", lambda _settings: state)

    assert sandbox_lock_colour(state) == colour
    assert page_cb.sandbox_lock_action(settings) == (f"Test sandbox lock: {state}", colour)


def test_c1_the_tab_does_not_wait_for_the_try(settings, published_rulebook, monkeypatch):
    monkeypatch.setattr(da_sandbox.subprocess, "Popen", None)  # a try would fail loudly

    body = page_cb.open_tab_body(settings, "repo", ["repo"])

    [line] = [part for part in walk(body) if getattr(part, "id", None) == SANDBOX_LOCK_ID]
    assert line.children == f"Test sandbox lock: {TRYING}"
    assert "Tests run with" in all_text(body)  # the other lines stay


def test_c1_a_developer_gets_no_answer(make_settings, monkeypatch, tmp_path):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))
    monkeypatch.setattr(page_cb, "admin_or_refuse", lambda *_args: False)

    with pytest.raises(PreventUpdate):
        page_cb.sandbox_lock_action(make_settings())


def test_c1_the_line_fills_by_itself_in_a_browser(make_live_page, admin_live):  # noqa: F811
    page, errors = open_with_console(make_live_page, admin_live.url)
    page.set_viewport_size({"width": 1366, "height": 768})
    click_tab(page, "repo")

    expect(body_of(page, "repo")).to_contain_text(
        f"Test sandbox lock: {HERE}", use_inner_text=False
    )  # in the closed card
    page.get_by_role("button", name="Read only, set in .env").click()
    expect(page.locator(f"#{SANDBOX_LOCK_ID}")).to_be_visible()
    page.wait_for_timeout(500)  # the card opens slowly; the line stands at its end
    page.locator(f"#{SANDBOX_LOCK_ID}").scroll_into_view_if_needed()
    page.screenshot(path=Path(__file__).parents[1] / "logs" / "g39-admin-line-1366.png")
    assert errors == []
