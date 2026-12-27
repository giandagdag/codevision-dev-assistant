"""Fix G42 step 4 (E1, E5, E6): the full check on the Admin tab "AI scorecard", and in the PDF."""

import base64
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from dash.exceptions import PreventUpdate

from agents import da_scorecard_job as sjob
from agents.da_admin_labels import raw_names_in
from agents.da_admin_rebuild import _take_lock
from agents.da_scorecard_pdf import BUILD_WHY_COLUMNS, BUILD_WIDTHS
from agents.da_scorecard_scores import BUILD_COLUMNS, FALSE_READY
from agents.da_scorecard_store import save_run
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from callbacks.screen_callbacks import da_admin_scorecard_callbacks as cb
from layouts import da_admin_scorecard_tab as view
from pydantic_classes.da_scorecard_models import Asked, CheckResult
from styles import da_admin_styles
from tests.da_admin_live import admin_live, expect, open_with_console, wait_built  # noqa: F401
from tests.test_da_admin_label_scan import shown_text
from tests.test_da_admin_page import walk
from tests.test_da_g41_scores import make_run
from tests.test_da_g42_run import full_run
from tests.test_da_llm_client_onprem import URL, onprem_settings

ADMIN = "admin-0001"
pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return onprem_settings(make_settings, admin_ids=(ADMIN,), developer_id=ADMIN)


@pytest.fixture
def save(settings):
    """save(run) -> the run in the scorecard folder: 4 calls and a minute for each try, 30 calls and
    12 minutes for each program, and half an hour of waiting."""

    def one(run):
        for t in run.tries:
            t.calls, t.seconds = 4, 60
        for build in run.builds:
            build.calls, build.seconds = 30, 720
        minutes = 60 + 12 * len(run.builds) + 30
        run.ended = run.started + timedelta(minutes=minutes)
        save_run(sjob.folder_of(settings), run)
        return run

    return one


def failing_run(day=1):
    """Number 10 is wrong, and the Tester said ready."""
    run = full_run(5, day=day)
    good, bad = run.builds[0], run.builds[-1]
    cases = [
        CheckResult(name="A job with no dependency", negative=False, passed=True),
        CheckResult(name="A text that is not XML", negative=True, passed=False, message="No error"),
    ]
    good.checks, good.label, good.ready = cases[:1], "Ready for your review", True
    bad.checks, bad.label, bad.ready = cases, "Ready with warnings", True
    bad.rounds, bad.prompt_tokens, bad.completion_tokens = 3, 12000, 345
    bad.reason = "1 of our 2 checks failed: A text that is not XML."
    bad.asked = [Asked(question="Which jobs?", answer="All", how="recommended")]
    bad.requirement = "Title: Fix the converter"
    return run


def draw(settings, **kwargs):
    return cb.draw_scorecard(settings, "scorecard", **kwargs)


def program_rows(drawn) -> dict[str, list[str]]:
    rows = [c for c in walk(drawn["builds"]) if type(c).__name__ == "TableTr"][1:]
    texts = [[shown_text(cell) for cell in row.children] for row in rows]
    return {cells[0]: cells[1:] for cells in texts}


# --- the two buttons and their one box (E1) ---


def test_both_buttons_are_off_with_the_fake_ai(settings, make_settings):
    assert draw(settings)["full_off"] is False
    fake = draw(make_settings(admin_ids=(ADMIN,), developer_id=ADMIN))
    assert fake["run_off"] is fake["full_off"] is True


def test_both_buttons_are_off_while_a_run_goes(settings):
    assert _take_lock(datetime.now(), sjob.folder_of(settings))
    sjob.job.begin(sjob.folder_of(settings), datetime.now(), ADMIN, "scorecard", "Manual")
    drawn = draw(settings)
    assert drawn["run_off"] is drawn["full_off"] is True


def _sends(calls, time):
    return f"This sends about {calls} requests to test-qwen. {time} Developers go first."


NOT_KNOWN = "It is not known yet how long."


def test_the_question_without_any_run(settings):
    assert cb.ask_to_start(settings) == _sends(300, NOT_KNOWN)
    assert cb.ask_to_start(settings, full=True) == _sends(540, NOT_KNOWN)  # and 6 times 40


def test_the_question_after_a_quick_check_only(settings, save):
    save(make_run())
    assert cb.ask_to_start(settings) == _sends(240, "Last time it took 1 h 30 min.")
    assert cb.ask_to_start(settings, full=True) == _sends(480, NOT_KNOWN)


def test_the_question_after_a_full_check_only(settings, save):
    save(full_run())
    # The quick check is a part of it: its 60 tries only.
    assert cb.ask_to_start(settings) == _sends(240, "Last time it took 1 h 0 min.")
    assert cb.ask_to_start(settings, full=True) == _sends(420, "Last time it took 2 h 42 min.")


def test_the_question_uses_the_last_complete_run_of_its_own_kind(settings, save):
    save(full_run())
    save(make_run(day=1))
    save(full_run(day=2, status="stopped"))
    assert "240" in cb.ask_to_start(settings) and "1 h 30 min" in cb.ask_to_start(settings)
    assert "420" in cb.ask_to_start(settings, full=True)


@pytest.mark.parametrize("full", [False, True])
def test_start_runs_the_check_that_was_asked_for(settings, monkeypatch, full):
    seen = []
    monkeypatch.setattr(
        cb, "start_scorecard", lambda s, who, full: seen.append((who, full)) or (True, "ok")
    )
    assert cb.start_run(settings, full) == "" and seen == [(ADMIN, full)]


def test_a_developer_is_refused(make_settings):
    other = onprem_settings(make_settings, admin_ids=(ADMIN,), developer_id="dev-0001")
    for call in (cb.ask_to_start, cb.start_run):
        with pytest.raises(PreventUpdate):
            call(other, True)


# --- the score line (E6) and the card (E5) ---


def test_the_count_is_beside_the_score_and_never_added(settings, save):
    save(full_run(6))
    save(failing_run())
    drawn = draw(settings)
    for part in ("top", "table"):
        text = shown_text(drawn[part])
        assert "60 of 60" in text and "Built and correct: 5 of 6" in text
        assert "Number 10: the Tester said ready, but our checks failed." in text
        badge = next(c for c in walk(drawn[part]) if type(c).__name__ == "Badge")
        assert badge.children == "About the same"
        assert badge.style["color"] == da_admin_styles.pill_style("red")["color"]
    assert "The programs, our own cases 1: 1 questions asked, 180 AI calls" in shown_text(
        drawn["top"]
    )


def test_a_quick_check_shows_no_count(settings, save):
    save(make_run())
    drawn = draw(settings)
    assert "Built and correct" not in shown_text(drawn["top"])
    assert view.NO_PROGRAMS in shown_text(drawn["builds"])


def test_without_a_run_the_card_says_so(settings):
    assert view.NO_RUN in shown_text(draw(settings)["builds"])


def test_the_card_has_a_row_for_each_program_with_the_red_mark(settings, save):
    save(full_run(6))
    save(failing_run())
    drawn = draw(settings)
    rows = program_rows(drawn)
    assert list(rows) == ["1", "4", "5", "6", "7", "10"]
    assert rows["1"][1:] == [
        "1 of 1 passed", "Ready for your review", "0", "12.0", "", "Pass", "Pass",
    ]  # fmt: skip
    assert rows["10"][1:] == [
        "1 of 2 passed", "Ready with warnings", "2", "12.0", "12,345",
        f"Not pass\n{FALSE_READY}", "Pass",
    ]  # fmt: skip
    text = shown_text(drawn["builds"])
    for words in (
        "✓ A job with no dependency", "✗ A text that is not XML (negative): No error",
        "Which jobs?", "Title: Fix the converter", "1 of our 2 checks failed",
    ):  # fmt: skip
        assert words in text, words
    assert text.count(FALSE_READY) == 1


def test_a_run_that_was_stopped_and_an_app_error(settings, save):
    run = full_run(6, status="stopped")
    run.builds = run.builds[:2]
    run.builds[1] = run.builds[1].model_copy(update={"passed": False, "error": "no room"})
    save(run)
    rows = program_rows(draw(settings))
    assert [rows[n][6] for n in ("1", "4", "5")] == ["Pass", "App error", "Not built yet"]
    assert rows["5"][1] == "" and rows["1"][7] == ""  # no earlier full check


def test_two_earlier_runs_are_both_named(settings, save):
    save(full_run(6))
    save(make_run(day=1))
    save(full_run(4, day=2))
    drawn = draw(settings)
    words = (
        "Compared with 28 Dec 2026 10:00, and the programs with the full check of "
        "27 Dec 2026 10:00."
    )
    assert words in shown_text(drawn["top"]) and "Worse" in shown_text(drawn["top"])
    assert program_rows(drawn)["10"][7] == "Pass"


def test_the_list_of_runs_and_the_choice_boxes_name_the_count(settings, save):
    save(make_run())
    save(failing_run())
    (settings.db_path.parent / "scorecard" / "run-20261230-020000.json").write_text("{half")
    drawn = draw(settings)
    head, *rows = [c for c in walk(drawn["runs"]) if type(c).__name__ == "TableTr"]
    place = [shown_text(c) for c in head.children].index("Built")
    assert [shown_text(row.children[place]) for row in rows] == ["", "5 of 6", ""]
    assert {len(row.children) for row in rows} == {len(head.children)}
    assert drawn["shown"][0]["label"] == "28 Dec 2026 10:00: 60 of 60, built 5 of 6"
    assert drawn["shown"][1]["label"] == "27 Dec 2026 10:00: 60 of 60"


def test_the_card_shows_no_raw_names(settings, save):
    save(failing_run())
    drawn = draw(settings)
    parts = [view.scorecard_shell(), *(drawn[n] for n in ("top", "table", "builds", "runs"))]
    lines = [line for part in parts for line in shown_text(part).splitlines()]
    assert not [line for line in lines if raw_names_in(line)]


# --- the PDF ---


def pdf_of(settings) -> bytes:
    return base64.b64decode(cb.pdf_action(settings, None, None)["content"])


def test_the_pdf_has_the_count_the_programs_and_the_red_mark(settings, save):
    save(full_run(6))
    save(failing_run())
    data = pdf_of(settings)
    for words in (
        "Score: 60 of 60.", "Built and correct: 5 of 6.", "The 6 programs",
        "Programs that did not pass", FALSE_READY, "1 of our 2 checks failed", "12,345",
    ):  # fmt: skip
        assert words.encode() in data, words
    assert sum(BUILD_WIDTHS) == sum(width for _, width in BUILD_WHY_COLUMNS) == 100
    assert len(BUILD_WIDTHS) == len(BUILD_COLUMNS)


def test_the_pdf_of_a_quick_check_has_no_programs(settings, save):
    save(make_run())
    assert b"Built and correct" not in pdf_of(settings)


# --- the wiring, in a browser ---


def test_the_box_remembers_which_button_opened_it(
    make_live_page, admin_live, monkeypatch  # noqa: F811
):
    changes = {"llm_provider": "onprem", "onprem_url": URL, "onprem_model": "test-qwen"}
    settings, seen = replace(admin_live.settings, **changes), []
    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    monkeypatch.setattr(
        cb, "start_scorecard", lambda s, who, full: seen.append(full) or (False, "Not today.")
    )
    page, errors = open_with_console(make_live_page, f"{admin_live.url}?tab=scorecard")
    wait_built(page, "scorecard")
    question = page.locator(f"#{view.MODAL_TEXT_ID}")
    for button, title, calls, full in (
        (view.FULL_ID, "Run the full check?", "about 540 requests", True),
        (view.RUN_ID, "Run the quick check?", "about 300 requests", False),
    ):
        page.locator(f"#{button}").click()
        expect(question).to_contain_text(calls)
        expect(page.get_by_text(title, exact=True)).to_be_visible()
        page.get_by_role("button", name="Start", exact=True).click()
        expect(question).to_contain_text("Not today.")
        assert seen[-1] is full
        page.get_by_role("button", name="Cancel", exact=True).click()
        expect(question).not_to_be_visible()
    assert errors == []
