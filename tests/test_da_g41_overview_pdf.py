"""Fix G41 step 7: the Overview line about a changed model (C7, T6) and the PDF (D8)."""

import base64

import pytest
from dash.exceptions import PreventUpdate

from agents.da_admin_overview import build_overview, scorecard_items
from agents.da_llm_client import LLMReply
from agents.da_models_seen import FILE_NAME, FOR_CODE, CallWatch, scorecard_dir
from agents.da_scorecard_pdf import ROW_COLUMNS, TRY_COLUMNS
from agents.da_scorecard_store import mark_by_hand, save_run
from callbacks.screen_callbacks import da_admin_scorecard_callbacks as cb
from layouts import da_admin_scorecard_tab as view
from layouts.da_admin_common import TAB_SCORECARD
from layouts.da_admin_overview_tab import _attention_list
from tests.da_tree import all_text
from tests.test_da_admin_page import walk
from tests.test_da_g41_scores import make_run

ADMIN = "admin-0001"
pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


def answered(settings, model, role="generator"):
    """The AI server answers a real call, and says which model it is. The alias stays the same."""
    CallWatch(role, settings.db_path).answered(LLMReply("x", "onprem", "alias", reported=model))


def save(settings, fails=None, day=0, models=None, **more):
    run = make_run(fails, day, models=models or {"generator": "made-up-1"}, **more)
    save_run(scorecard_dir(settings.db_path), run)
    return run


def lines(settings) -> list[str]:
    return [i.text for i in build_overview(settings).attention if "scorecard" in i.text]


# --- C7: the line in Overview ---


def test_t6_the_line_comes_with_another_model_and_goes_after_a_new_run(settings):
    answered(settings, "made-up-1")
    assert lines(settings) == []  # no scorecard yet
    save(settings)
    assert lines(settings) == []
    answered(settings, "made-up-2")
    assert lines(settings) == [
        "The AI model changed since the last scorecard: made-up-1 to made-up-2."
    ]
    save(settings, day=1, models={"generator": "made-up-2"}, status="stopped")
    assert len(lines(settings)) == 1  # only a complete scorecard counts
    save(settings, day=2, models={"generator": "made-up-2"})
    assert lines(settings) == []


def test_the_line_has_a_button_to_the_tab(settings):
    save(settings)
    answered(settings, "made-up-2")
    drawn = _attention_list(scorecard_items(settings))
    assert "Open AI scorecard" in all_text(drawn)
    (button,) = [c for c in walk(drawn) if type(c).__name__ == "Button"]
    assert button.id["tab"] == TAB_SCORECARD


def test_only_measured_roles_count_and_the_same_change_is_one_line(settings):
    save(settings, models={"generator": "a", f"generator{FOR_CODE}": "a"})
    answered(settings, "z", "tester")
    assert lines(settings) == []
    answered(settings, "b")
    answered(settings, "b", f"generator{FOR_CODE}")
    assert len(lines(settings)) == 1
    answered(settings, "c", f"generator{FOR_CODE}")
    assert [text.split(": ")[1] for text in lines(settings)] == ["a to b.", "a to c."]


def test_an_unreadable_model_file_or_run_never_stops_the_overview(settings):
    save(settings)
    folder = scorecard_dir(settings.db_path)
    (folder / "run-20261230-020000.json").write_text("{half", encoding="utf-8")
    answered(settings, "made-up-2")
    assert len(lines(settings)) == 1  # the damaged newer run is passed over
    (folder / FILE_NAME).write_text("{half", encoding="utf-8")
    assert lines(settings) == []


# --- D8: the PDF ---


def pdf_of(settings, shown=None, against=None):
    sent = cb.pdf_action(settings, shown, against)
    return sent["filename"], base64.b64decode(sent["content"])


def test_d8_the_pdf_has_verdict_starter_rules_rows_and_notes_by_hand(settings):
    save(settings)
    run = save(settings, {16: 1, 4: 1}, day=1)
    run.tries[3].points = {"Pictures": False}
    folder = scorecard_dir(settings.db_path)
    save_run(folder, run)
    mark_by_hand(folder, run.run_id, 4, 1, False, "Really not there", ADMIN)
    name, data = pdf_of(settings)
    assert name == "ai-scorecard-20261228-020000.pdf"
    assert data.startswith(b"%PDF") and b"startxref" in data
    for words in (
        "Worse. Score: 58 of 60.", "Number 16 must always pass", "Compared with 27 Dec 2026 10:00",
        "the starter rules that come with the app, not your live rules", "made-up-1",
        "2 of 3, must pass", "Not found: Pictures",
        f"Set to Not pass by {ADMIN}", "Really not there",
    ):  # fmt: skip
        assert words.encode() in data, words
    for row in run.rows:
        assert f"({row.number}) Tj".encode() in data and row.name.split()[0].encode() in data
    for columns in (ROW_COLUMNS, TRY_COLUMNS):
        assert sum(width for _, width in columns) == 100


def test_the_pdf_is_the_chosen_run_with_the_chosen_comparison(settings):
    first, _, third = save(settings, {1: 3, 2: 3}), save(settings, day=1), save(settings, day=2)
    assert b"About the same. Score" in pdf_of(settings)[1]
    assert b"Better. Score" in pdf_of(settings, third.run_id, first.run_id)[1]
    name, data = pdf_of(settings, first.run_id)
    assert "20261227" in name and b"First run" in data


def test_without_a_run_the_button_is_off_and_nothing_is_sent(settings):
    assert cb.draw_scorecard(settings, TAB_SCORECARD)["pdf_off"] is True
    with pytest.raises(PreventUpdate):
        cb.pdf_action(settings, None, None)
    save(settings)
    assert cb.draw_scorecard(settings, TAB_SCORECARD)["pdf_off"] is False
    ids = [getattr(c, "id", None) for c in walk(view.scorecard_shell())]
    assert view.PDF_ID in ids and view.PDF_FILE_ID in ids
