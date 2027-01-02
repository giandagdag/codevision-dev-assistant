"""Fix G52 in a real browser: the banner of a rule draft follows its report by itself (G52-4), it is
back after a reload, and an open form is left alone (G52-6). Made-up data, no AI. Skipped when
Playwright or its browser is missing."""

import json
import threading
import time
from datetime import datetime

import pytest
from dash import no_update

from agents import da_admin_job as job
from agents.da_admin_rebuild import LOCK_NAME
from agents.da_rule_draft import read_draft, set_report_state
from agents.da_rule_impact_job import report_files
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from tests.da_admin_live import (  # noqa: F401
    ADMIN,
    admin_live,
    body_of,
    click_tab,
    expect,
    wait_built,
    wait_polls,
)
from tests.test_da_g52_draft_banner import NEW_TITLE, draft_on


def start_report(live) -> None:
    """The report of the open draft runs, as `_run` in da_rule_impact_job.py starts it."""
    started = datetime.now()
    job.begin(live.folder, started, ADMIN, "impact", "Check impact")
    lock = {"started": started.isoformat(), "by": ADMIN}
    (live.folder / LOCK_NAME).write_text(json.dumps(lock), encoding="utf-8")
    draft_id = read_draft(live.settings.db_path)["draft_id"]
    set_report_state(live.settings.db_path, "running", draft_id, draft_id=draft_id)


def end_report(live) -> None:
    """The report is ready: its files first, then the state of the draft, then the lock."""
    db_path = live.settings.db_path
    draft_id = read_draft(db_path)["draft_id"]
    json_file, pdf_file = report_files(db_path, draft_id)
    json_file.parent.mkdir(parents=True)
    report = {"base_version": 1, "draft_id": draft_id}
    json_file.write_text(json.dumps(report), encoding="utf-8")
    pdf_file.write_bytes(b"%PDF-1.4")
    set_report_state(db_path, "ready", draft_id, draft_id=draft_id)
    (live.folder / LOCK_NAME).unlink()


def open_coding(make_live_page, live, rulebook):
    draft_on(live.settings, rulebook, "coding")
    start_report(live)
    page = make_live_page(live.url + "?tab=coding")
    wait_built(page, "coding")
    return page, body_of(page, "coding")


def test_g52_4_the_banner_says_ready_by_itself_and_is_back_after_a_reload(
    make_live_page, admin_live, published_rulebook  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    expect(body).to_contain_text("Impact report: running.")
    expect(body).to_contain_text("Checking rule impact")  # D5: the progress line
    download = body.get_by_role("button", name="Download report")
    expect(download).to_have_count(0)
    wait_polls(page)

    end_report(admin_live)

    expect(body).to_contain_text("Impact report: ready.")
    expect(download).to_be_visible()
    expect(body.get_by_role("button", name="Publish as v2")).to_be_visible()

    page.reload()
    wait_built(page, "coding")
    expect(body).to_contain_text("Impact report: ready.")
    expect(body).to_contain_text(NEW_TITLE)
    click_tab(page, "ui")
    wait_built(page, "ui")
    expect(body_of(page, "ui")).not_to_contain_text("Draft based on")


def test_g52_4_a_button_that_the_watcher_drew_works(
    make_live_page, admin_live, published_rulebook  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    expect(body).to_contain_text("Impact report: running.")
    wait_polls(page)
    end_report(admin_live)
    expect(body).to_contain_text("Impact report: ready.")

    body.get_by_role("button", name="Discard draft").click()

    expect(body).to_contain_text("The draft was discarded.")
    expect(body).not_to_contain_text("Draft based on")


def test_g52_5_a_tick_without_a_change_keeps_the_same_button(
    make_live_page, admin_live, published_rulebook  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    discard = body.get_by_role("button", name="Discard draft")
    expect(discard).to_be_visible()
    discard.evaluate("button => { button.dataset.mine = 'yes'; }")

    wait_polls(page, 4)

    expect(discard).to_have_attribute("data-mine", "yes")  # not drawn again: the mark is there


def test_g52_6_an_open_form_keeps_its_text_when_the_report_ends(
    make_live_page, admin_live, published_rulebook  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    body.get_by_role("button", name="Edit", exact=True).click()
    note = body.get_by_label("Change note (required)")
    note.fill("Half of a sentence")
    wait_polls(page)

    end_report(admin_live)
    wait_polls(page, 4)

    expect(note).to_have_value("Half of a sentence")
    expect(body).not_to_contain_text("Draft based on")  # D3: no banner while a form is open


# --- A click that is still being answered when the watcher wants to draw the banner again ---


def answer_late(monkeypatch, name: str, seconds: float) -> None:
    """The work is done at once, but its answer leaves the server this much later."""
    real = getattr(admin_cb, name)

    def slow(*args, **kwargs):
        done = real(*args, **kwargs)
        time.sleep(seconds)
        return done

    monkeypatch.setattr(admin_cb, name, slow)


@pytest.mark.parametrize(
    ("button", "answer"),
    [("Discard draft", "The draft was discarded."), ("Publish as v2", "Saved as v2")],
)
def test_d4_a_slow_click_keeps_its_answer_when_the_draft_closes(
    make_live_page, admin_live, published_rulebook, monkeypatch, button, answer  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    end_report(admin_live)
    expect(body).to_contain_text("Impact report: ready.")
    wait_polls(page)
    answer_late(monkeypatch, "run_action", 3)

    body.get_by_role("button", name=button).click()

    expect(body).to_contain_text(answer)
    expect(body).not_to_contain_text("Draft based on")


def test_d4_a_slow_edit_still_opens_the_form_when_the_report_ends(
    make_live_page, admin_live, published_rulebook, monkeypatch  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    wait_polls(page)
    answer_late(monkeypatch, "run_action", 3)

    body.get_by_role("button", name="Edit", exact=True).click()
    end_report(admin_live)

    expect(body.get_by_label("Change note (required)")).to_be_visible()


def test_d4_a_banner_that_was_already_on_its_way_does_not_undo_a_click(
    make_live_page, admin_live, published_rulebook, monkeypatch  # noqa: F811
):
    """The tick comes first and its answer is late; the click comes in between."""
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    wait_polls(page)
    answer_late(monkeypatch, "run_action", 2)
    on_its_way = threading.Event()
    real = admin_cb.banner_box_now

    def late_banner(settings, tab, drawn):
        found = real(settings, tab, drawn)
        if found[1] is not no_update:  # the report has just ended
            on_its_way.set()
            time.sleep(0.5)  # shorter than the time between two ticks, so this answer is used
        return found

    monkeypatch.setattr(admin_cb, "banner_box_now", late_banner)
    end_report(admin_live)
    assert on_its_way.wait(20)

    body.get_by_role("button", name="Discard draft").click()

    expect(body).to_contain_text("The draft was discarded.")
    expect(body).not_to_contain_text("Draft based on")


def test_d4_a_click_that_fails_does_not_stop_the_banner(
    make_live_page, admin_live, published_rulebook, monkeypatch  # noqa: F811
):
    page, body = open_coding(make_live_page, admin_live, published_rulebook.rulebook)
    wait_polls(page)

    def broken(*_args, **_kwargs):
        time.sleep(2)
        raise RuntimeError("made up")

    monkeypatch.setattr(admin_cb, "run_action", broken)
    body.get_by_role("button", name="Edit", exact=True).click()
    end_report(admin_live)  # the ticks that see this come while the click is still open

    expect(body).to_contain_text("Impact report: ready.")
