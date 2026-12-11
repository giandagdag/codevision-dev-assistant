"""Upgrade I step 3: save, remove, restore and refuse an architecture map (M1, M4, UI-2, UI-3)."""

from agents.da_admin_diff import diff_rulebooks
from agents.da_admin_forms import RESULT_PROBLEMS, RESULT_SAVED, save_from_form
from agents.da_arch_demo import DEMO_SVG
from agents.da_arch_map import HAS_DOCTYPE, NOT_SVG_NAME, TOO_BIG
from agents.da_version_summary import summary_lines
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    list_versions,
    restore_version,
)
from tests.test_da_check_impact import ADMIN

NOTE = "Added the architecture map"


def upload(data: bytes, filename: str = "map.svg") -> dict:
    return {
        "arch_map_upload": {"filename": filename, "data": data},
        "arch_map_by": ADMIN,
        "arch_map_at": "2026-12-10 10:00",
    }


def test_a_good_map_is_one_new_version_kept_byte_for_byte(db_path, published_rulebook):
    raw = b"\xef\xbb\xbf" + DEMO_SVG.encode("utf-8")  # a BOM must survive

    result = save_from_form(db_path, "charter", upload(raw), 1, ADMIN, NOTE)

    assert result.kind == RESULT_SAVED
    assert len(list_versions(db_path)) == 2
    charter = get_active_version(db_path).rulebook.charter
    assert charter.arch_map.encode("utf-8") == raw
    assert (charter.arch_map_by, charter.arch_map_at) == (ADMIN, "2026-12-10 10:00")


def test_ui_2_three_refusals_save_nothing(db_path, published_rulebook):
    cases = [
        (upload(b"<!DOCTYPE svg><svg/>"), HAS_DOCTYPE),
        (upload(DEMO_SVG.encode(), "map.png"), NOT_SVG_NAME),
        (upload(b"x" * (6 * 1024 * 1024)), TOO_BIG),
    ]
    for form, message in cases:
        result = save_from_form(db_path, "charter", form, 1, ADMIN, NOTE)
        assert (result.kind, result.problems) == (RESULT_PROBLEMS, [message])
    assert len(list_versions(db_path)) == 1


def test_ui_3_restoring_the_old_version_removes_the_map(db_path, published_rulebook):
    save_from_form(db_path, "charter", upload(DEMO_SVG.encode()), 1, ADMIN, NOTE)

    restore_version(db_path, 1, ADMIN)

    assert get_active_version(db_path).rulebook.charter.arch_map == ""


def test_remove_clears_the_map_and_who_and_when(db_path, published_rulebook):
    save_from_form(db_path, "charter", upload(DEMO_SVG.encode()), 1, ADMIN, NOTE)

    save_from_form(db_path, "charter", {"arch_map_remove": True}, 2, ADMIN, "Removed the map")

    charter = get_active_version(db_path).rulebook.charter
    assert (charter.arch_map, charter.arch_map_by, charter.arch_map_at) == ("", "", "")


def test_the_version_summary_names_the_architecture_map(db_path, published_rulebook):
    save_from_form(db_path, "charter", upload(DEMO_SVG.encode()), 1, ADMIN, NOTE)
    old, new = (v.rulebook for v in sorted(list_versions(db_path), key=lambda v: v.version_number))

    lines = summary_lines(diff_rulebooks(old, new))

    assert any("Architecture map" in line and "<svg" not in line for line in lines)
