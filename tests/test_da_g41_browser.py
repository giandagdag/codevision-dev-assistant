"""Fix G41 step 8 (T13): the AI scorecard in a real browser at 1366 and 1920 px: run, progress,
table, row details, PDF and Stop. The scripted AI answers, so nothing goes over the network.
Skipped when Playwright or its browser is missing. Pictures go to
logs/admin-screens/g41 (Git ignores logs)."""

import threading
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
import requests

from agents import da_scorecard_job as sjob
from agents.da_scorecard_store import save_run
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from layouts import da_admin_scorecard_tab as view
from tests.da_admin_live import admin_live, expect, open_with_console, wait_built  # noqa: F401
from tests.da_scorecard_ai import ScriptedAI
from tests.test_da_g41_scores import make_run
from tests.test_da_llm_client_onprem import URL

OUT = Path(__file__).resolve().parents[1] / "logs" / "admin-screens" / "g41"
HOLD_AT = 3  # the run waits here until the test lets it go on


@pytest.fixture
def gate(admin_live, monkeypatch):  # noqa: F811
    """The tab with the pretend work server, and a run that waits at number 3 of the first round."""
    settings = replace(
        admin_live.settings, llm_provider="onprem", onprem_url=URL, onprem_model="test-qwen"
    )
    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    monkeypatch.setattr(requests, "post", ScriptedAI("good"))
    monkeypatch.setattr(view, "POLL_MS", 500)
    real_try, go_on = sjob.run_try, threading.Event()

    def held_try(space, given, rulebook, item, attempt, stop):
        if (item.number, attempt) == (HOLD_AT, 1):
            go_on.wait(120)
        return real_try(space, given, rulebook, item, attempt, stop)

    monkeypatch.setattr(sjob, "run_try", held_try)
    # The set number of today: only runs of the same test set are compared.
    earlier = make_run({4: 1}, day=-30, set_number=2, models={"generator": "made-up-model"})
    earlier.ended = earlier.started + timedelta(minutes=95)
    for t in earlier.tries:
        t.calls = 4
    save_run(sjob.folder_of(settings), earlier)
    yield go_on
    # Also after a failed check: the run must end before the made-up AI is taken away.
    go_on.set()
    for thread in threading.enumerate():
        if thread.name == "da-scorecard":
            thread.join(60)


def start(page) -> None:
    page.locator(f"#{view.RUN_ID}").click()
    expect(page.get_by_text("Developers go first.")).to_be_visible()
    page.get_by_role("button", name="Start", exact=True).click()
    progress = page.locator(f"#{view.PROGRESS_ID}")
    expect(progress).to_contain_text(f"{HOLD_AT - 1} of 60 done. Now: number {HOLD_AT}")


@pytest.mark.parametrize(("width", "height"), [(1366, 768), (1920, 1080)])
def test_t13_run_progress_table_details_pdf_and_stop(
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
    run_button = page.locator(f"#{view.RUN_ID}")
    expect(top).to_contain_text("59 of 60")

    page.locator(f"#{view.RUN_ID}").click()
    expect(page.locator(f"#{view.MODAL_TEXT_ID}")).to_contain_text(
        "about 240 requests to test-qwen. Last time it took 1 h 35 min."
    )
    page.get_by_role("button", name="Cancel", exact=True).click()
    expect(page.locator(f"#{view.MODAL_TEXT_ID}")).not_to_be_visible()

    start(page)
    expect(page.locator(f"#{view.STOP_ID}")).to_be_visible()
    expect(run_button).to_be_disabled()
    picture("running")

    gate.set()
    expect(top).to_contain_text("60 of 60", timeout=180000)  # 60 real tries: about half a minute
    expect(top).to_contain_text("About the same")
    expect(run_button).to_be_enabled()
    rows = page.locator(f"#{view.TABLE_ID} tbody tr")
    expect(rows).to_have_count(20)
    expect(rows.nth(3)).to_contain_text("+1")  # number 4 lost one try in the earlier run

    rows.nth(11).locator("button").click()
    detail = page.locator(f"#{view.DETAIL_ID}")
    expect(detail).to_contain_text("Number 12")
    detail.get_by_text("Questions and answers", exact=False).first.click()
    expect(detail.get_by_text("What should the agent do").first).to_be_visible()
    picture("done")

    with page.expect_download() as download:
        page.locator(f"#{view.PDF_ID}").click()
    assert download.value.suggested_filename.startswith("ai-scorecard-")

    gate.clear()
    start(page)
    page.locator(f"#{view.STOP_ID}").click()
    expect(page.locator(f"#{view.WHY_OFF_ID}")).to_contain_text("Stopping")
    gate.set()
    expect(runs).to_contain_text("Stopped")
    expect(run_button).to_be_enabled()
    expect(top).to_contain_text("60 of 60")  # the last complete run stays on top
    picture("stopped")
    assert errors == []
