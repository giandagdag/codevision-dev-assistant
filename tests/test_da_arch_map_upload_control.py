"""Upgrade I step 4 (M1): the upload / Replace / Remove control on the charter page in edit mode."""

import base64

from agents.da_admin_forms import RESULT_SAVED, save_from_form
from agents.da_arch_demo import DEMO_SVG
from callbacks.screen_callbacks import da_admin_page_callbacks as cb
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from layouts.da_admin_page import (
    ACTION_MAP_REMOVE,
    MAP_REMOVE_LABEL,
    MAP_REPLACE_LABEL,
    MAP_UPLOAD_ID,
    MAP_UPLOAD_LABEL,
    charter_view,
)
from tests.test_da_admin_page import all_text, walk
from tests.test_da_arch_map_save import upload
from tests.test_da_check_impact import ADMIN


def data_url(raw: bytes) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(raw).decode()


def uploads_in(view) -> list:
    return [c for c in walk(view) if type(c).__name__ == "Upload"]


def test_edit_mode_without_a_map_shows_the_upload_box_only(published_rulebook):
    view = charter_view(published_rulebook, editable=True)

    assert [u.id for u in uploads_in(view)] == [MAP_UPLOAD_ID]
    assert MAP_UPLOAD_LABEL in all_text(view)
    assert MAP_REMOVE_LABEL not in all_text(view)


def test_read_mode_has_no_upload_box(published_rulebook):
    assert uploads_in(charter_view(published_rulebook)) == []


def test_edit_mode_with_a_map_offers_replace_and_remove(db_path, published_rulebook):
    save_from_form(db_path, "charter", upload(DEMO_SVG.encode()), 1, ADMIN, "map")

    view = charter_view(get_active_version(db_path), editable=True)

    text = all_text(view)
    assert MAP_REPLACE_LABEL in text and MAP_REMOVE_LABEL in text
    assert len(uploads_in(view)) == 1


def test_the_upload_data_url_becomes_the_exact_bytes_with_who_and_when():
    raw = b"\xef\xbb\xbf" + DEMO_SVG.encode()

    form = cb.with_map_upload(
        {"purpose": "p"}, [{"contents": data_url(raw), "filename": "m.svg"}], ADMIN, "10 Dec 2026"
    )

    assert form["arch_map_upload"] == {"data": raw, "filename": "m.svg"}
    assert (form["arch_map_by"], form["arch_map_at"]) == (ADMIN, "10 Dec 2026")
    assert form["purpose"] == "p"


def test_no_file_chosen_leaves_the_form_alone():
    form = {"purpose": "p"}

    assert cb.with_map_upload(form, [{"contents": None, "filename": None}], ADMIN, "now") == form
    assert cb.with_map_upload(form, [], ADMIN, "now") == form


def test_a_5_mb_file_gets_through_the_control_to_the_check(db_path, published_rulebook):
    body = b"<svg xmlns='http://www.w3.org/2000/svg'>" + b" " * (5 * 1024 * 1024 - 100) + b"</svg>"
    form = cb.with_map_upload({}, [{"contents": data_url(body), "filename": "big.svg"}], ADMIN, "t")

    assert save_from_form(db_path, "charter", form, 1, ADMIN, "big").kind == RESULT_SAVED


def test_the_remove_button_saves_one_version_without_the_map(
    db_path, published_rulebook, make_settings
):
    save_from_form(db_path, "charter", upload(DEMO_SVG.encode()), 1, ADMIN, "map")
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    action = {"type": "adm-act", "tab": "charter", "action": ACTION_MAP_REMOVE}

    cb.run_action(settings, "charter", action, {}, "Removed the map", 2)

    assert get_active_version(db_path).rulebook.charter.arch_map == ""
    assert len(list_versions(db_path)) == 3
