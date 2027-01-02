"""Fix G52 Part T: saved times are UTC, the Admin screens and the PDF show Singapore time."""

import ast
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from agents.da_admin_diff import AREA_BUILD, build_timeline
from agents.da_admin_overview import last_changed
from agents.da_version_summary import summary_pdf
from db_table_functions.db_tbl_da_rulebook import get_active_version, save_new_version
from layouts.da_admin_catalog_tab import _resolved_table, _waiting_text
from layouts.da_admin_common import header_version
from layouts.da_admin_history_tab import history_view
from tests.test_da_admin_history import ADMIN, with_rounds
from tests.test_da_admin_page import all_text

LAYOUTS = Path(__file__).resolve().parents[1] / "src" / "layouts"
EVENING_UTC = datetime(2027, 1, 1, 20, 30, tzinfo=UTC)  # already 2 January in Singapore
TIME, DATE = "02 Jan 2027 04:30", "02 Jan 2027"
SAVED_TIMES = {"saved_at", "resolved_at", "waiting_since"}


@pytest.fixture
def saved(db_path, seed_rulebook, published_rulebook):
    """Version 2, saved in the evening of 1 January UTC. Returns the database."""
    save_new_version(
        db_path, with_rounds(seed_rulebook, 4), 1, ADMIN, "Rounds four", now=EVENING_UTC
    )
    return db_path


def test_g52_8_t1_the_page_header(saved):
    assert f"Published {TIME}, {ADMIN}" in all_text(header_version(get_active_version(saved)))


def test_g52_8_t2_the_version_list_and_the_side_panel(saved):
    timeline = build_timeline(saved)

    text = all_text(history_view(timeline, selected=2))

    assert f"v2  {TIME}  {ADMIN}" in text
    assert f"Saved by {ADMIN} on {TIME}" in text


def test_g52_8_t3_the_version_summary_pdf(saved):
    data, _name = summary_pdf(saved, 2)

    assert f"Saved by {ADMIN} on {TIME}." in data.decode("latin-1")


def test_g52_8_t4_the_overview_table_has_the_date(saved):
    assert last_changed(build_timeline(saved))[AREA_BUILD] == f"v2 by {ADMIN} on {DATE}"


def test_t5_the_when_column_of_the_resolved_list():
    row = SimpleNamespace(
        path="src/demo/one.py", state="confirmed", resolved_by=ADMIN, resolved_at=EVENING_UTC,
        resolved_capability="",
    )  # fmt: skip
    assert TIME in all_text(_resolved_table([row]))
    row.resolved_at = None
    assert "2027" not in all_text(_resolved_table([row]))


def test_t6_the_date_a_file_started_to_wait():
    assert _waiting_text(SimpleNamespace(waiting_since=EVENING_UTC)) == DATE
    assert _waiting_text(SimpleNamespace(waiting_since=None)) == ""


def names_in(node) -> set[str]:
    return {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)} | {
        n.id for n in ast.walk(node) if isinstance(n, ast.Name)
    }


def own_formats(tree) -> list[int]:
    """The lines that turn a saved time into text themselves: `x.saved_at.strftime(...)`, or a date
    format in an f-string. A plain name that was filled from a saved time counts as well."""
    times = set(SAVED_TIMES)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            if isinstance(node.value, ast.Attribute) and node.value.attr in SAVED_TIMES:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                times |= {t.id for t in targets if isinstance(t, ast.Name)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "strftime":
            if names_in(node.value) & times:
                found.append(node.lineno)
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            if "%" in ast.unparse(node.format_spec) and names_in(node.value) & times:
                found.append(node.lineno)
    return found


def test_g52_9_no_layout_writes_a_saved_time_itself():
    found = {
        f"{path.name}:{line}"
        for path in sorted(LAYOUTS.glob("*.py"))
        for line in own_formats(ast.parse(path.read_text(encoding="utf-8")))
    }
    assert found == set()


def test_g52_9_the_check_finds_both_ways_of_writing_it():
    assert own_formats(ast.parse("a = row.saved_at.strftime('%H:%M')")) == [1]
    assert own_formats(ast.parse("t = row.saved_at\nb = f'{t:%Y-%m-%d}'")) == [2]
