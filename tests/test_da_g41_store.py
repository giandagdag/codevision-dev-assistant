"""Fix G41 step 4 (C5, C6, D6, T8, T10): the saved runs and a result set by hand."""

from datetime import UTC, datetime

import pytest

from agents.da_scorecard_scores import SAME, WORSE, total, verdict
from agents.da_scorecard_store import (
    ScorecardError,
    list_runs,
    load_run,
    mark_by_hand,
    newest_complete,
    readable,
    save_run,
)
from tests.test_da_g41_scores import make_run


def test_a_run_comes_back_as_it_was_saved(tmp_path):
    run = make_run({1: 1}, models={"generator": "made-up"}, ai_settings={"Thinking": "off"})
    save_run(tmp_path / "scorecard", run)
    assert load_run(tmp_path / "scorecard", run.run_id) == run
    assert [p.name for p in (tmp_path / "scorecard").iterdir()] == ["run-20261227-020000.json"]


def test_no_folder_yet_is_an_empty_list(tmp_path):
    assert list_runs(tmp_path / "scorecard") == []
    assert newest_complete(tmp_path / "scorecard") is None


def test_the_21st_run_removes_the_oldest(tmp_path):
    (tmp_path / "da_models_seen.json").write_text("{}", encoding="utf-8")
    for day in range(21):
        save_run(tmp_path, make_run(day=day))
    names = [stored.run_id for stored in list_runs(tmp_path)]
    assert len(names) == 20
    assert names[0] == make_run(day=20).run_id and names[-1] == make_run(day=1).run_id
    assert (tmp_path / "da_models_seen.json").exists()


@pytest.mark.parametrize("text", ["{half", "[]", '{"run_id": "run-20261228-020000"}', "\xff"])
def test_t8_a_damaged_or_old_file_is_listed_and_the_others_still_open(tmp_path, text):
    good = make_run()
    save_run(tmp_path, good)
    (tmp_path / "run-20261228-020000.json").write_bytes(text.encode("latin-1"))
    runs = list_runs(tmp_path)
    assert runs[0].run is None
    assert runs[0].started == datetime(2026, 12, 28, 2, 0, tzinfo=UTC)
    assert readable(runs) == [good] == [newest_complete(tmp_path)]
    with pytest.raises(ScorecardError, match="cannot be read"):
        load_run(tmp_path, runs[0].run_id)


def test_a_complete_run_without_all_its_tries_cannot_be_read(tmp_path):
    run = make_run()
    run.tries.pop()
    save_run(tmp_path, run)
    assert list_runs(tmp_path)[0].run is None


@pytest.mark.parametrize("name", ["", None, "../devassist", "run-1", "run-20261227-020000/../x"])
def test_a_name_that_is_no_run_never_becomes_a_path(tmp_path, name):
    with pytest.raises(ScorecardError, match="does not exist"):
        load_run(tmp_path, name)


def test_the_newest_complete_run_is_not_a_newer_one_that_was_stopped(tmp_path):
    save_run(tmp_path, make_run())
    save_run(tmp_path, make_run(day=1, status="stopped"))
    assert newest_complete(tmp_path).run_id == make_run().run_id


# --- a result by hand (D6, T10) ---


@pytest.fixture
def missed(tmp_path):
    """A complete run in which number 19 failed once and a key point of it was not found."""
    run = make_run({19: 1}, day=1)
    run.tries[18].points = {"Pictures": False}
    save_run(tmp_path, run)
    return run


def test_t10_a_mark_by_hand_changes_score_and_verdict_and_keeps_name_and_note(tmp_path, missed):
    earlier = make_run()
    assert verdict(missed, [earlier]).word == WORSE
    mark_by_hand(tmp_path, missed.run_id, 19, 1, True, "  Same thing,\n other words ", "admin-0002")
    saved = load_run(tmp_path, missed.run_id)
    assert total(saved) == 60 and verdict(saved, [earlier]).word == SAME
    hand = saved.tries[18].hand
    assert (hand.note, hand.who, hand.passed) == ("Same thing, other words", "admin-0002", True)
    assert hand.when.startswith("20")
    mark_by_hand(tmp_path, missed.run_id, 19, 1, False, "No, it is not", "admin-0003")
    assert total(load_run(tmp_path, missed.run_id)) == 59


@pytest.mark.parametrize(
    ("note", "words"),
    [
        ("", "short note"),
        ("   ", "short note"),
        ("x" * 301, "at most 300"),
        ("Card 4111 1111 1111 1111", "card number"),
    ],
)
def test_a_note_that_is_not_right_is_refused_and_nothing_is_saved(tmp_path, missed, note, words):
    with pytest.raises(ScorecardError, match=words):
        mark_by_hand(tmp_path, missed.run_id, 19, 1, True, note, "admin-0001")
    assert load_run(tmp_path, missed.run_id).tries[18].hand is None


def test_a_note_of_300_characters_is_fine(tmp_path, missed):
    mark_by_hand(tmp_path, missed.run_id, 19, 1, True, "x" * 300, "admin-0001")


@pytest.mark.parametrize(("number", "attempt"), [(19, 2), (1, 1), (99, 1), (19, 4)])
def test_only_a_try_that_says_check_by_hand_can_be_set(tmp_path, missed, number, attempt):
    with pytest.raises(ScorecardError, match="check by hand"):
        mark_by_hand(tmp_path, missed.run_id, number, attempt, True, "A note", "admin-0001")


def test_a_run_that_is_still_going_cannot_be_marked(tmp_path, missed):
    missed.status = "running"
    save_run(tmp_path, missed)
    with pytest.raises(ScorecardError, match="still going"):
        mark_by_hand(tmp_path, missed.run_id, 19, 1, True, "A note", "admin-0001")
