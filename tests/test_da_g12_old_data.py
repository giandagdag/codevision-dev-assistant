"""Fix G12 R1/P1: saved data from older versions still reads (G12-2, G12-3)."""

import re

import pytest

from agents.da_test_report_view import get_report
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from db_table_functions.db_tbl_da_discovery import get_results
from pydantic_classes.da_discovery_models import SNIPPET_LIMIT
from tests.da_old_shapes import (
    long_snippet_request,
    missing_kind_request,
    report_before_g26_without_code_tests,
)
from tests.da_tree import all_text, by_id

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def test_g12_2_long_saved_snippets_are_cut_at_500_with_an_ellipsis(settings):
    request_id = long_snippet_request(settings)

    hits = get_results(settings.db_path, request_id)[0].hits

    assert len(hits) == 2
    assert all(len(hit.snippet) <= SNIPPET_LIMIT and hit.snippet.endswith("…") for hit in hits)


def test_g12_2_the_page_for_a_long_snippet_request_opens(settings):
    request_id = long_snippet_request(settings)

    page = cb._draw_page(f"?request={request_id}", 0)

    assert request_id in all_text(page)
    assert by_id(page, "da-left-out-banner") is None


def test_g12_4_a_draw_error_shows_a_code_and_the_log_holds_the_same_code(
    settings, monkeypatch, caplog
):
    def boom(search, refresh):
        raise RuntimeError("made-up crash")

    monkeypatch.setattr(cb, "_draw_page", boom)

    page = cb.show_page("?request=CVDA-2026-0001", 0, "/")

    text = all_text(page)
    code = re.search(r"DA-E-[0-9A-F]{4}", text).group()
    assert "Your work is saved" in text
    assert by_id(page, "da-back-home") is not None
    assert code in caplog.text and "made-up crash" in caplog.text  # the traceback is logged


def test_g12_g26_a_report_before_g26_says_the_reason_was_not_recorded(settings, monkeypatch):
    request_id = report_before_g26_without_code_tests(settings, monkeypatch)

    report = get_report(settings, request_id, 1)

    code = next(s for s in report["sections"] if s["key"] == "code")
    assert code["rows"] == []  # no empty table
    assert code["note"].endswith("(reason not recorded: build before G26).")


def test_g12_3_a_hit_without_kind_is_left_out_and_the_page_says_so(settings, caplog):
    request_id = missing_kind_request(settings)

    result = get_results(settings.db_path, request_id)[0]
    page = cb._draw_page(f"?request={request_id}", 0)

    assert [hit.hit_id for hit in result.hits] == [1]
    assert [f.hit_ids for f in result.findings] == [[1]]
    assert result.left_out == 2  # the hit and the finding that cited only it
    assert "2 saved search results could not be read and were left out" in all_text(page)
    assert request_id in caplog.text and "kind" in caplog.text
