"""Fix G37 Part A (T11): one log line when Admin opens, with names and seconds only."""

import logging
import re

import pytest

from agents import da_admin_timing as timing
from callbacks.screen_callbacks.da_admin_page_callbacks import admin_content
from layouts.da_admin_page import ADMIN_PATH

ADMIN = "admin-0001"
SECONDS = r"\d+\.\d\d s"
PART = rf"(timeline|queue|overview|health|settings|module list|package list) {SECONDS}"
LINE = re.compile(rf"Admin tab [a-z]+: total {SECONDS}( \({PART}(, {PART})*\))?")


@pytest.fixture
def lines(caplog):
    """The text of every timing line written in the test."""
    caplog.set_level(logging.INFO, logger=timing.logger.name)
    return lambda: [r.getMessage() for r in caplog.records if r.name == timing.logger.name]


def test_t11_opening_admin_writes_one_line_with_names_and_seconds_only(
    make_settings, published_rulebook, lines
):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)

    admin_content(settings, ADMIN_PATH, "?tab=coding")

    (line,) = lines()
    assert LINE.fullmatch(line), line  # the whole line, so nothing else can be in it
    assert line.startswith("Admin tab coding: total ")


def test_a_refused_person_writes_no_line(make_settings, published_rulebook, lines):
    settings = make_settings(admin_ids=(ADMIN,), developer_id="dev-0002")

    admin_content(settings, ADMIN_PATH)

    assert lines() == []


def test_a_part_used_twice_adds_up_and_a_part_outside_a_line_is_ignored(lines, monkeypatch):
    clock = iter(range(100))  # each look at the clock is one second later
    monkeypatch.setattr(timing, "perf_counter", lambda: next(clock))
    with timing.part("queue"):  # no line is open
        pass
    with timing.tab_log("overview"):
        for _ in range(2):
            with timing.part("queue"):
                pass

    assert lines() == ["Admin tab overview: total 5.00 s (queue 2.00 s)"]


def test_the_line_is_written_when_the_tab_fails(lines):
    with pytest.raises(ValueError), timing.tab_log("repo"):
        raise ValueError("made up")

    assert len(lines()) == 1
