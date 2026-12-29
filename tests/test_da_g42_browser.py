"""Fix G42 step 5: the full check in a real browser at 1366 and 1920 px: the question, the
progress of the builds, the count beside the score, the red mark, the cases of one program, and
Stop during a build. The scripted AI answers, so nothing goes over the network, and the programs run
in the real sandbox. Skipped when Playwright or its browser is missing. Pictures go to
logs/admin-screens/g42 (Git ignores logs)."""

import threading
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
import requests

from agents import da_scorecard_job as sjob
from agents.da_scorecard_scores import FALSE_READY
from agents.da_scorecard_store import save_run
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from layouts import da_admin_scorecard_tab as view
from tests.da_admin_live import admin_live, expect, open_with_console, wait_built  # noqa: F401
from tests.da_scorecard_ai import ScriptedBuilder
from tests.da_scorecard_programs import wrong
from tests.test_da_g42_run import full_run
from tests.test_da_llm_client_onprem import URL

OUT = Path(__file__).resolve().parents[1] / "logs" / "admin-screens" / "g42"
HOLD_AT = 4  # the run waits before this program until the test lets it go on


@pytest.fixture
def gate(admin_live, monkeypatch):  # noqa: F811
    """The tab with the pretend work server, one try for each request, and an AI that writes a wrong
    program for number 5."""
    changes = {"llm_provider": "onprem", "onprem_url": URL, "onprem_model": "test-qwen"}
    settings = replace(admin_live.settings, **changes)
    ai = ScriptedBuilder({5: wrong(5, "shows the first dependency only")})
    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    monkeypatch.setattr(requests, "post", ai)
    monkeypatch.setattr(view, "POLL_MS", 500)
    monkeypatch.setattr(sjob, "ATTEMPTS", 1)
    real_build, go_on = sjob.run_build_try, threading.Event()

    def held_build(space, given, rulebook, item, stop, waiting):
        if item.number == HOLD_AT:
            go_on.wait(120)
        return real_build(space, given, rulebook, item, stop, waiting)

    monkeypatch.setattr(sjob, "run_build_try", held_build)
    # The set number of today: only runs of the same test set are compared.
    same = {"set_number": 2, "models": {"generator": "made-up-model"}}
    earlier = full_run(6, day=-30, attempts=1, **same)
    earlier.ended = earlier.started + timedelta(minutes=95)
    for result in [*earlier.tries, *earlier.builds]:
        result.calls = 10
    save_run(sjob.folder_of(settings), earlier)
    yield go_on
    # Also after a failed check: the run must end before the made-up AI is taken away.
    go_on.set()
    for thread in threading.enumerate():
        if thread.name == "da-scorecard":
            thread.join(120)


def start(page) -> None:
    """Start the full check and wait until it holds at the second program."""
    page.locator(f"#{view.FULL_ID}").click()
    expect(page.get_by_text("Run the full check?", exact=True)).to_be_visible()
    page.get_by_role("button", name="Start", exact=True).click()
    progress = page.locator(f"#{view.PROGRESS_ID}")
    words = f"1 of 6 programs built. Now: number {HOLD_AT}"
    expect(progress).to_contain_text(words, timeout=180000)


@pytest.mark.parametrize(("width", "height"), [(1366, 768), (1920, 1080)])
def test_the_full_check_from_the_question_to_the_red_mark_and_stop(
    make_live_page, admin_live, gate, width, height  # noqa: F811
):
    OUT.mkdir(parents=True, exist_ok=True)

    def picture(name):
        assert page.evaluate("document.documentElement.scrollWidth") <= width, name
        page.screenshot(path=str(OUT / f"{name}-{width}.png"), full_page=True)

    page, errors = open_with_console(make_live_page, f"{admin_live.url}?tab=scorecard")
    page.set_viewport_size({"width": width, "height": height})
    wait_built(page, "scorecard")
    top, runs = page.locator(f"#{view.TOP_ID}"), page.locator(f"#{view.RUNS_ID}")
    programs = page.locator(f"#{view.BUILDS_ID}")
    expect(top).to_contain_text("Built and correct: 6 of 6")

    page.locator(f"#{view.FULL_ID}").click()
    expect(page.locator(f"#{view.MODAL_TEXT_ID}")).to_contain_text(
        "about 260 requests to test-qwen. Last time it took 1 h 35 min."
    )
    page.get_by_role("button", name="Cancel", exact=True).click()
    expect(page.locator(f"#{view.MODAL_TEXT_ID}")).not_to_be_visible()

    start(page)
    expect(page.locator(f"#{view.FULL_ID}")).to_be_disabled()
    expect(page.locator(f"#{view.RUN_ID}")).to_be_disabled()
    picture("building")

    gate.set()
    expect(top).to_contain_text("Built and correct: 5 of 6", timeout=300000)
    expect(top).to_contain_text("20 of 20")
    expect(top).to_contain_text("About the same")
    expect(top).to_contain_text("Number 5: the Tester said ready, but our checks failed.")
    rows = programs.locator("tbody tr")
    expect(rows).to_have_count(6)
    expect(rows.nth(2)).to_contain_text("6 of 7 passed")
    expect(rows.nth(2)).to_contain_text(FALSE_READY)
    programs.get_by_text("Number 5: ", exact=False).click()
    expect(programs.get_by_text("✗ A job that waits for two jobs", exact=False)).to_be_visible()
    picture("done")

    gate.clear()
    start(page)
    page.locator(f"#{view.STOP_ID}").click()
    expect(page.locator(f"#{view.WHY_OFF_ID}")).to_contain_text("Stopping")
    gate.set()
    expect(runs).to_contain_text("Stopped", timeout=120000)
    expect(rows.nth(1)).to_contain_text("Not built yet")
    expect(top).to_contain_text("Built and correct: 5 of 6")  # the last complete run stays on top
    picture("stopped")
    assert errors == []
