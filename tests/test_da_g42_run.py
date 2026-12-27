"""Fix G42 step 3 (E1, E5, E6): the full check as a background run, the count of correct
programs, and the verdict that looks at both numbers."""

import json
from datetime import timedelta

import pytest
import requests

from agents import da_admin_job, da_ai_lock
from agents import da_scorecard_job as sjob
from agents.da_scorecard_person import RunStopped
from agents.da_scorecard_scores import (
    BETTER,
    CHECKS_CHANGED,
    FIRST_RUN,
    NOT_COMPARED,
    SAME,
    WORSE,
    built,
    compare,
    false_ready,
    total,
    verdict,
)
from agents.da_scorecard_store import load_run, save_run
from pydantic_classes.da_scorecard_models import BuildResult, ScorecardRun
from tests.da_scorecard_ai import ScriptedBuilder
from tests.test_da_g41_job import clock, settings, tries  # noqa: F401  (fixtures by name)
from tests.test_da_g41_scores import make_run
from tests.test_da_g42_checks import BUILT
from tests.test_da_llm_client_onprem import reply_with

pytestmark = pytest.mark.usefixtures("published_rulebook")


def full_run(correct=6, fails=None, day=0, checks_number=1, ready=False, **more):
    """A full check in which only the first `correct` programs pass our cases."""
    builds = [
        BuildResult(number=n, passed=place < correct, reason="made up", ready=ready)
        for place, n in enumerate(BUILT)
    ]
    values = {"to_build": list(BUILT), "checks_number": checks_number, "builds": builds} | more
    return make_run(fails, day=day, **values)


@pytest.fixture
def builds(monkeypatch):
    """Every program is correct at once, without an AI. The test can put something in `during`."""

    class Builds:
        done: list = []
        during = staticmethod(lambda space, number, stop, waiting: None)

    def one(space, _settings, _rulebook, item, stop, waiting):
        Builds.during(space, item.number, stop, waiting)
        Builds.done.append(item.number)
        return BuildResult(number=item.number, passed=True, reason="made up")

    Builds.done = []
    monkeypatch.setattr(sjob, "run_build_try", one)
    return Builds


def run_full(settings):  # noqa: F811
    assert sjob.start_scorecard(settings, "admin-0001", wait=True, full=True)[0]
    return sjob.all_runs(settings)[0].run


# --- the run (E1) ---


def test_a_whole_full_check_with_the_scripted_ai(settings, monkeypatch):  # noqa: F811
    monkeypatch.setattr(requests, "post", ScriptedBuilder())
    run = run_full(settings)
    assert (run.status, total(run), run.size) == ("complete", 60, 60)
    assert [b.number for b in run.builds] == list(BUILT) == run.to_build
    assert built(run) == 6, [b.reason for b in run.builds if not b.passed]
    assert false_ready(run) == [] and run.checks_number == 1
    # C5: a build also uses the Tester's model, so its name is saved too.
    assert "tester" in run.models and set(run.models.values()) == {"made-up-model"}


def test_the_builds_come_after_the_60_tries(settings, tries, builds):  # noqa: F811
    builds.during = lambda *_: (len(tries.done) == 60) or pytest.fail("too early")
    assert run_full(settings).status == "complete"
    assert builds.done == list(BUILT)


def test_a_quick_check_builds_nothing(settings, tries, builds):  # noqa: F811
    assert sjob.start_scorecard(settings, "admin-0001", wait=True)[0]
    run = sjob.all_runs(settings)[0].run
    assert (run.status, run.full, run.builds, builds.done) == ("complete", False, [], [])


def test_the_progress_line_says_what_comes_and_then_counts_programs(
    settings, tries, builds, clock  # noqa: F811
):
    lines, bars = {}, {}

    def look(key):
        status = sjob.running_status(settings)
        lines[key] = da_admin_job.progress_line(status, clock.now())
        bars[key] = da_admin_job.percent(status)
        clock.time += timedelta(minutes=1)

    tries.during = lambda _space, number, attempt, _stop: look((number, attempt))
    builds.during = lambda _space, number, _stop, _waiting: look(number)
    run_full(settings)
    assert lines[13, 1] == "12 of 60 done. Now: number 13, Make the parser better (try 1 of 3)"
    assert lines[1, 2].endswith("(try 2 of 3). About 40 min left, then 6 programs to build")
    assert lines[BUILT[0]].startswith("0 of 6 programs built. Now: number 1, ")
    assert lines[5].startswith("2 of 6 programs built. Now: number 5, ")
    assert "try" not in lines[5] and "left" not in lines[10]
    assert (bars[20, 3], bars[1], bars[5]) == (98, 0, 33)


# --- Stop, a pause, errors and a restart while it builds ---


def test_stop_during_a_build_keeps_the_programs_before_it(settings, tries, builds):  # noqa: F811
    def during(_space, number, stop, _waiting):
        if number == 5:
            sjob.stop_scorecard(settings)
            assert stop()
            raise RunStopped

    builds.during = during
    run = run_full(settings)
    assert (run.status, len(run.tries)) == ("stopped", 60)
    assert [b.number for b in run.builds] == [1, 4]


def test_it_pauses_for_a_developer_between_two_programs(
    settings, tries, builds, clock  # noqa: F811
):
    lines = []

    def during(_space, number, _stop, _waiting):
        if number == 4:
            assert da_ai_lock.try_start("CVDA-2026-0001")

    def on_wait():
        lines.append(da_admin_job.progress_line(sjob.running_status(settings), clock.now()))
        da_ai_lock.finish("CVDA-2026-0001")

    builds.during, clock.on_wait = during, on_wait
    assert run_full(settings).status == "complete"
    assert lines == ["Paused: a developer is using the AI. 2 of 6 programs built"]


def test_a_build_that_waits_for_a_slot_shows_the_pause_and_keeps_the_lock(
    settings, tries, builds, clock  # noqa: F811
):
    paused, second = [], []

    def during(_space, number, _stop, waiting):
        if number != 1:
            return
        for _ in range(4):
            clock.time += timedelta(minutes=20)
            waiting(True)
        paused.append(sjob.running_status(settings)["paused"])
        second.append(sjob.start_scorecard(settings, "admin-0002", full=True))
        waiting(False)
        paused.append(sjob.running_status(settings)["paused"])

    builds.during = during
    assert run_full(settings).status == "complete"
    assert paused == [True, False]
    assert second == [(False, "The scorecard is already running")]


def _breaks_from(calls_that_work):
    """An AI that answers everything of the tries, and in the builds only so many calls."""

    class Breaks(ScriptedBuilder):
        left = calls_that_work

        def __call__(self, url, json=None, **more):  # noqa: A002
            self.left -= 1
            return reply_with(401, {}, "no") if self.left < 0 else super().__call__(url, json=json)

    return Breaks()


def test_three_connection_errors_during_the_builds_end_the_run(
    settings, tries, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(requests, "post", _breaks_from(3))
    run = run_full(settings)
    assert (run.status, len(run.tries)) == ("unreachable", 60)
    assert 1 <= len(run.builds) <= 3 and all(b.error for b in run.builds)
    assert compare(run, full_run()).word == NOT_COMPARED


def test_one_app_error_in_a_build_is_saved_and_the_others_go_on(
    settings, tries, builds, monkeypatch  # noqa: F811
):
    real = sjob.run_build_try

    def one(space, own, rulebook, item, stop, waiting):
        made = real(space, own, rulebook, item, stop, waiting)
        bad = {"passed": False, "ready": True, "error": "no room", "reason": "App error: no room"}
        return made.model_copy(update=bad) if item.number == 6 else made

    monkeypatch.setattr(sjob, "run_build_try", one)
    run = run_full(settings)
    assert (run.status, len(run.builds), built(run)) == ("complete", 6, 5)
    assert false_ready(run) == []  # our own cases said nothing about it


def test_a_restart_during_the_builds_keeps_what_was_done(settings):  # noqa: F811
    run = full_run(status="running")
    run.builds = run.builds[:2]
    save_run(sjob.folder_of(settings), run)
    assert sjob.recover_interrupted_scorecard(settings)
    run = sjob.all_runs(settings)[0].run
    assert (run.status, len(run.tries), len(run.builds)) == ("interrupted", 60, 2)


# --- the saved shape ---


def test_a_file_from_before_g42_still_opens(settings):  # noqa: F811
    folder, old = sjob.folder_of(settings), make_run()
    save_run(folder, old)
    path = folder / f"{old.run_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for name in ("to_build", "checks_number", "builds"):
        del data[name]
    path.write_text(json.dumps(data), encoding="utf-8")
    run = load_run(folder, old.run_id)
    assert not run.full and built(run) == 0
    assert verdict(full_run(day=1), [run]).word == SAME


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data["builds"].pop(),  # complete, and one program is missing
        lambda data: data["builds"].append(data["builds"][0]),
        lambda data: data["builds"][0].update(number=2),  # this one is not built
    ],
)
def test_a_wrong_list_of_programs_cannot_be_read(change):
    data = json.loads(full_run().model_dump_json())
    ScorecardRun.model_validate(data)
    change(data)
    with pytest.raises(ValueError, match="program"):
        ScorecardRun.model_validate(data)


# --- the verdict with two numbers (E6) ---


@pytest.mark.parametrize(
    ("before", "now", "word"),
    [
        (full_run(6), full_run(6, day=1), SAME),
        (full_run(6), full_run(5, day=1), SAME),  # 1 fewer
        (full_run(6), full_run(4, day=1), WORSE),  # 2 fewer
        (full_run(0), full_run(6, day=1), SAME),  # more programs never make it "Better"
        (full_run(6, {1: 3, 2: 3}), full_run(4, day=1), WORSE),  # 6 points higher, 2 fewer
        (full_run(6, {1: 3, 2: 3}), full_run(5, day=1), BETTER),
    ],
)
def test_two_fewer_correct_programs_is_worse(before, now, word):
    found = verdict(now, [before])
    assert (found.word, found.earlier, found.earlier_full) == (word, before, before)
    assert compare(now, before) == found


def test_the_reason_names_both_numbers():
    found = compare(full_run(4, day=1), full_run(6))
    assert found.why == (
        "The score is the same. "
        "4 of the 6 programs are correct, against 6 in the other full check."
    )


def test_a_full_check_after_a_quick_one_uses_two_earlier_runs():
    full, quick = full_run(6), make_run(day=1)
    found = verdict(full_run(4, day=2), [quick, full])
    assert (found.word, found.earlier, found.earlier_full) == (WORSE, quick, full)


def test_without_an_earlier_full_check_the_programs_are_not_compared():
    quick = make_run()
    found = verdict(full_run(0, day=1), [quick])
    assert (found.word, found.earlier, found.earlier_full) == (SAME, quick, None)
    assert "programs" not in found.why


def test_a_quick_check_after_a_full_one_compares_the_tries_only():
    full = full_run(6)
    found = verdict(make_run({1: 3, 2: 3}, day=1), [full])
    assert (found.word, found.earlier, found.earlier_full) == (WORSE, full, None)
    assert "programs" not in found.why


def test_a_chosen_quick_check_leaves_the_programs_out():
    found = compare(full_run(0, day=1), make_run())
    assert (found.word, found.earlier_full) == (SAME, None)


def test_another_number_of_our_own_cases_is_not_compared_and_says_so():
    other = full_run(6, day=1, checks_number=2)
    found = verdict(full_run(0, day=2), [other])
    assert (found.word, found.earlier_full) == (SAME, None) and CHECKS_CHANGED in found.why
    # An older full check with the same cases goes before it.
    same = full_run(6)
    found = verdict(full_run(0, day=2), [other, same])
    assert (found.word, found.earlier, found.earlier_full) == (WORSE, other, same)


def test_g42_2_the_red_mark_never_hides_behind_about_the_same():
    words = "Number 10: the Tester said ready, but our checks failed."
    run = full_run(5, day=1, ready=True)
    found = verdict(run, [full_run(6)])
    assert found.word == SAME and found.why.startswith(words) and false_ready(run) == [10]
    first = verdict(run, [])
    assert (first.word, first.why) == (FIRST_RUN, words)
