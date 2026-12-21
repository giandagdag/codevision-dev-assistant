"""G29 step 10: someone else's request opens read only (R-4, G29-11)."""

import dash_mantine_components as dmc
import pytest

from agents import da_current_user
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts.da_lock_buttons import (
    VIEWER_CONTROL_TYPES,
    VIEWER_KEEP_IDS,
    lock_buttons,
    lock_for_viewer,
)
from tests.da_old_shapes import build_old_data_pack
from tests.da_tree import all_text

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def sign_in_as(monkeypatch, lan_id):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": "Some Person", "role": "Developer"}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)


def enabled_controls(component, found=None) -> list:
    """Every control still on under `component`, except the ones a viewer may keep."""
    found = [] if found is None else found
    if component is None or isinstance(component, (str, int, float)):
        return found
    if isinstance(component, (list, tuple)):
        for part in component:
            enabled_controls(part, found)
        return found
    kind = type(component).__name__
    if kind in VIEWER_CONTROL_TYPES and "disabled" in getattr(component, "_prop_names", ()):
        cid = getattr(component, "id", None)
        name = cid.get("type") if isinstance(cid, dict) else cid
        kept = name in VIEWER_KEEP_IDS or str(getattr(component, "children", "")).startswith(
            "Download"
        )
        if not getattr(component, "disabled", False) and not kept:
            found.append((kind, cid))
    return enabled_controls(getattr(component, "children", None), found)


def test_g29_11_a_viewer_finds_no_enabled_control_on_any_request_in_the_pack(
    settings, monkeypatch
):
    pack = build_old_data_pack(settings)
    sign_in_as(monkeypatch, "DEV002")

    for label, request_id in pack.items():
        page = cb.show_page(f"?request={request_id}", 0)
        text = all_text(page)
        assert "Read only." in text, label
        assert enabled_controls(page) == [], label  # a "no workspace" page has no chat to replace


def test_g29_11_the_banner_names_the_owner_and_says_what_still_works(settings, monkeypatch):
    pack = build_old_data_pack(settings)
    request_id = next(iter(pack.values()))
    sign_in_as(monkeypatch, "DEV002")

    text = all_text(cb.show_page(f"?request={request_id}", 0))

    # the pack owner has no account (old data), so the owner is unknown: spec "saved data from
    # older versions". Z4 edit (G29 code review round 1).
    assert "Viewing a request with no known owner. Read only." in text
    assert "You can open every tab and download the PDFs." in text
    assert "can chat on this request." in text  # the first request is an Understand chat page


def test_g29_11_the_owner_page_is_byte_equal_to_the_old_draw(settings):
    pack = build_old_data_pack(settings)
    for request_id in pack.values():
        assert repr(cb.show_page(f"?request={request_id}", 0)) == repr(
            cb._owner_page(f"?request={request_id}", 0)
        )


def test_g29_11_lock_for_viewer_turns_off_inputs_but_keeps_downloads():
    download = dmc.Button(
        "Download report (PDF)", id={"type": "da-tests-report-download", "index": "x"}
    )
    send = dmc.Button("Send", id="send")
    box = dmc.Textarea(id="box")
    pick = dmc.Radio(label="a", value="a")
    page = [dmc.Group([download, send]), box, dmc.RadioGroup(pick, id="radios")]

    lock_for_viewer(page)

    assert not getattr(download, "disabled", False)
    assert send.disabled and box.disabled and pick.disabled  # the group itself has no such prop


def test_g29_11_lock_buttons_for_the_owner_is_untouched():
    button, stop = dmc.Button("Build"), dmc.Button("Cancel build")
    lock_buttons([button, stop])

    assert button.disabled and not getattr(stop, "disabled", False)
