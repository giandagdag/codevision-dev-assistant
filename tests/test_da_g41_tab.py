"""Fix G41 step 6 (D1 to D7, D9, T7 to T10): the Admin tab "AI scorecard"."""

from datetime import datetime, timedelta

import pytest
from dash.exceptions import PreventUpdate

from agents import da_admin_job
from agents import da_scorecard_job as sjob
from agents.da_admin_labels import raw_names_in
from agents.da_admin_rebuild import LOCK_NAME, _take_lock
from agents.da_scorecard_store import load_run, save_run
from callbacks.screen_callbacks import da_admin_scorecard_callbacks as cb
from layouts import da_admin_scorecard_tab as view
from layouts.da_admin_address import tab_and_view
from pydantic_classes.da_scorecard_models import Asked
from styles import da_admin_styles
from tests.da_admin_live import admin_live, expect, open_with_console, wait_built  # noqa: F401
from tests.da_tree import all_text
from tests.test_da_admin_label_scan import shown_text
from tests.test_da_admin_page import walk
from tests.test_da_g41_scores import make_run
from tests.test_da_llm_client_onprem import onprem_settings

ADMIN = "admin-0001"
pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return onprem_settings(make_settings, admin_ids=(ADMIN,), developer_id=ADMIN)


@pytest.fixture
def save(settings):
    """save(fails, day, ...) -> a run in the scorecard folder."""

    def one(fails=None, day=0, **more):
        run = make_run(fails, day, models={"generator": "made-up-1"}, **more)
        run.ended = run.started + timedelta(minutes=95)
        for t in run.tries:
            t.calls = 4
        save_run(sjob.folder_of(settings), run)
        return run

    return one


def draw(settings, **kwargs):
    return cb.draw_scorecard(settings, "scorecard", **kwargs)


def rows_of(drawn) -> dict[int, list[str]]:
    """Number -> the words of its cells."""
    found = [c for c in walk(drawn["table"]) if type(c).__name__ == "Tr"]
    return {r.id["number"]: [shown_text(cell) for cell in r.children] for r in found}


def test_the_address_opens_the_tab_and_another_tab_draws_nothing(settings):
    assert tab_and_view("?tab=scorecard") == ("scorecard", None)
    with pytest.raises(PreventUpdate):
        cb.draw_scorecard(settings, "overview")


def test_without_a_run_it_says_so_and_the_button_is_on(settings):
    drawn = draw(settings)
    assert view.NO_RUN in all_text(drawn["top"]) and view.NO_RUN in all_text(drawn["table"])
    assert (drawn["run_off"], drawn["why_off"]) == (False, "")
    assert drawn["stop"] == view.HIDE and drawn["poll_off"] is True
    assert view.PICK_A_ROW in all_text(drawn["detail"])


def test_t7_the_button_is_off_with_the_fake_ai_and_says_why(make_settings):
    fake = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    drawn = draw(fake)
    assert drawn["run_off"] is True and "fake AI" in drawn["why_off"]
    assert cb.ask_to_start(fake) == sjob.FAKE_AI
    assert cb.start_run(fake) == sjob.FAKE_AI


def test_d1_the_top_shows_verdict_score_model_date_and_the_starter_rules(settings, save):
    save()
    save({16: 1}, day=1)
    text = shown_text(draw(settings)["top"])
    assert "Worse" in text and "59 of 60" in text and "Number 16 must always pass" in text
    assert "made-up-1" in text and "28 Dec 2026 10:00" in text and ADMIN in text
    assert "the starter rules that come with the app, not your live rules" in text
    assert "240 AI calls" in text


def test_the_top_keeps_the_latest_verdict_when_a_newer_run_was_stopped(settings, save):
    save()
    save(day=1, status="stopped")
    drawn = draw(settings)
    assert "First run" in shown_text(drawn["top"])
    assert "So far" in shown_text(drawn["table"])


# --- D2: the question before a run ---


def test_d2_before_the_first_run(settings):
    text = cb.ask_to_start(settings)
    assert text == (
        "This sends about 300 requests to test-qwen. It is not known yet how long. "
        "Developers go first."
    )


def test_d2_with_an_earlier_run(settings, save):
    save()
    text = cb.ask_to_start(settings)
    assert "about 240 requests to test-qwen. Last time it took 1 h 35 min." in text


def test_start_and_stop_go_to_the_job(settings, monkeypatch):
    seen = []
    monkeypatch.setattr(
        cb, "start_scorecard", lambda s, who, full: seen.append(who) or (True, "ok")
    )
    assert cb.start_run(settings) == "" and seen == [ADMIN]
    monkeypatch.setattr(cb, "start_scorecard", lambda s, who, full: (False, sjob.ALREADY_RUNNING))
    assert cb.start_run(settings) == sjob.ALREADY_RUNNING
    assert "Stopping" in cb.stop_run(settings)
    assert da_admin_job.stop_requested(sjob.folder_of(settings))


def test_d3_while_it_runs(settings, save):
    save(status="running")
    folder, started = sjob.folder_of(settings), datetime.now()
    assert _take_lock(started, folder)
    da_admin_job.begin(folder, started, ADMIN, "scorecard", "Manual")
    da_admin_job.set_fields(folder, item="number 13, Make the parser better (try 1 of 3)")
    da_admin_job.progress(folder, 12, 60)
    drawn = draw(settings)
    line = "12 of 60 done. Now: number 13, Make the parser better (try 1 of 3)"
    assert shown_text(drawn["progress"][0]) == line
    assert drawn["run_off"] and "already running" in drawn["why_off"]
    assert drawn["stop"] == view.SHOW and drawn["poll_off"] is False
    assert cb.look_at_progress(settings)
    (folder / LOCK_NAME).unlink()
    assert cb.look_at_progress(settings) is None  # the page then draws everything again
    assert "Interrupted" in shown_text(draw(settings)["runs"])


# --- D4: the table ---


def test_d4_the_table_with_the_last_run_the_change_and_red_marks(settings, save):
    save({2: 2})
    save({2: 1, 17: 1, 15: 1}, day=1)
    drawn = draw(settings)
    rows = rows_of(drawn)
    assert list(rows) == list(range(1, 21))
    assert rows[2][1:2] == ["New"]
    assert rows[2][3:6] == ["2 of 3", "1 of 3", "+1"]
    assert rows[17][3:6] == ["2 of 3\nMust pass", "3 of 3", "-1"]
    assert rows[1][3:6] == ["3 of 3", "3 of 3", ""]
    assert rows[15][3] == "2 of 3"  # not a risky or trick one: no red mark
    red = da_admin_styles.pill_style("red")["color"]
    badges = [c for c in walk(drawn["table"]) if type(c).__name__ == "Badge"]
    assert [b.children for b in badges if b.style["color"] == red] == ["Worse", "2 of 3"]


def test_questions_asked_are_counted(settings, save):
    run = save()
    asked = Asked(question="Which one?", answer="Both", how="prepared")
    run.tries[0].asked = [asked, asked]
    save_run(sjob.folder_of(settings), run)
    assert rows_of(draw(settings))[1][6] == "2" and rows_of(draw(settings))[2][6] == "0"


# --- D5 and D6: the tries ---


@pytest.fixture
def missed(settings, save):
    run = save({19: 1})
    t = run.tries[18]
    t.points, t.reason = {"Pictures": False, "Tables": True}, "The requirement was agreed."
    t.requirement = "Title: Word to markdown"
    t.asked = [Asked(question="Which pictures?", answer="All", how="recommended")]
    save_run(sjob.folder_of(settings), run)
    return run


def test_d5_a_row_shows_its_tries(settings, missed):
    text = shown_text(draw(settings, number=19)["detail"])
    for words in (
        "Number 19", "Try 1", "Try 3", "Not pass", "Check by hand", "Found: Tables",
        "Not found: check by hand: Pictures", "Which pictures?",
        "Answer (recommended option): All", "Title: Word to markdown", "4 AI calls",
    ):  # fmt: skip
        assert words in text, words


def test_t10_a_result_by_hand(settings, missed):
    button = {"run": missed.run_id, "number": 19, "attempt": 1, "passed": 1}
    key = (missed.run_id, 19, 1)
    assert "short note" in cb.set_by_hand(settings, button, {key: ""})
    assert "card number" in cb.set_by_hand(settings, button, {key: "Card 4111 1111 1111 1111"})
    assert "59 of 60" in shown_text(draw(settings)["top"])
    assert cb.set_by_hand(settings, button, {key: "Other words, same thing"}) == ""
    drawn = draw(settings, number=19)
    assert "60 of 60" in shown_text(drawn["top"])
    detail = shown_text(drawn["detail"])
    assert f"Set to Pass by {ADMIN} on" in detail and "Other words, same thing" in detail
    assert load_run(sjob.folder_of(settings), missed.run_id).tries[18].hand.who == ADMIN


def test_a_try_without_a_missing_point_has_no_form(settings, missed):
    drawn = draw(settings, number=19)["detail"]
    marks = [c.id for c in walk(drawn) if isinstance(getattr(c, "id", None), dict)]
    assert {m["attempt"] for m in marks} == {1}
    assert not [c for c in walk(draw(settings, number=1)["detail"]) if type(c).__name__ == "Button"]


# --- D7, T8, T9: earlier runs ---


def test_d7_any_two_complete_runs_can_be_compared(settings, save):
    first, second, third = save({1: 3, 2: 3}), save({1: 3}, day=1), save(day=2)
    drawn = draw(settings, shown=third.run_id, against=first.run_id)
    assert "Better" in shown_text(drawn["table"])
    assert rows_of(drawn)[1][3:6] == ["3 of 3", "0 of 3", "+3"]
    assert "About the same" in shown_text(draw(settings, shown=third.run_id)["table"])
    values = [choice["value"] for choice in drawn["shown"]]
    assert values == [third.run_id, second.run_id, first.run_id]
    assert [c["value"] for c in drawn["against"]] == [second.run_id, first.run_id]


def test_t9_another_set_number_says_why_there_is_no_comparison(settings, save):
    save()
    other = save(day=1, set_number=2)
    text = shown_text(draw(settings, shown=other.run_id)["table"])
    assert "Not compared" in text and "The test set has changed (set 1 then, set 2 now)" in text


def test_t8_a_damaged_file_never_stops_the_tab(settings, save):
    save()
    (sjob.folder_of(settings) / "run-20261230-020000.json").write_text("{half", encoding="utf-8")
    drawn = draw(settings)
    assert "Cannot be read" in shown_text(drawn["runs"])
    assert "30 Dec 2026 10:00" in shown_text(drawn["runs"])
    assert "60 of 60" in shown_text(drawn["top"])


def test_the_tab_shows_no_raw_names(settings, missed):
    drawn = draw(settings, number=19)
    parts = [view.scorecard_shell(), *(drawn[n] for n in ("top", "table", "detail", "runs"))]
    lines = [line for part in parts for line in shown_text(part).splitlines()]
    assert not [line for line in lines if raw_names_in(line)]


def test_the_clicks_work_in_a_browser(make_live_page, admin_live):  # noqa: F811
    """The wiring of the callbacks: draw, open a row, a refused note, a saved mark."""
    folder = sjob.folder_of(admin_live.settings)
    run = make_run({19: 1})
    run.tries[18].points = {"Pictures": False}
    save_run(folder, run)
    page, errors = open_with_console(make_live_page, f"{admin_live.url}?tab=scorecard")
    wait_built(page, "scorecard")
    expect(page.locator(f"#{view.TOP_ID}")).to_contain_text("59 of 60")
    expect(page.locator(f"#{view.RUN_ID}")).to_be_disabled()  # the fake AI
    page.locator(f"#{view.TABLE_ID} tbody tr").nth(18).locator("button").click()
    detail = page.locator(f"#{view.DETAIL_ID}")
    expect(detail).to_contain_text("Number 19")
    detail.get_by_role("button", name="Pass", exact=True).click()
    expect(page.locator(f"#{view.HAND_ERROR_ID}")).to_contain_text("short note")
    detail.get_by_label("Your own look", exact=False).fill("Other words, same thing")
    detail.get_by_role("button", name="Pass", exact=True).click()
    expect(page.locator(f"#{view.TOP_ID}")).to_contain_text("60 of 60")
    expect(detail).to_contain_text("Set to Pass by")
    assert errors == []
