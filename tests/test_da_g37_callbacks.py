"""Fix G37 step 3 (B5 to B7): the Admin callbacks no longer need the items of every tab at once."""

import pytest
from dash.exceptions import PreventUpdate

from callbacks.screen_callbacks import da_admin_page_callbacks as page_cb
from layouts.da_admin_job_bar import LOCK_NAMES
from tests.da_admin_live import admin_live, click_tab, expect  # noqa: F401  (a fixture)

ADMIN = "admin-0001"
ENDED = {"n": 1, "running": False}


def admin(make_settings):
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


def test_the_rebuild_buttons_lock_when_the_recheck_button_is_not_drawn(
    make_live_page, admin_live  # noqa: F811
):
    """Re-check and Suggest are drawn only sometimes; the other buttons must not depend on them."""
    admin_live.save_cards()  # no card at all: no Re-check button
    page = make_live_page(admin_live.url + "?tab=repository")
    expect(page.locator("#adm-lock-usebuild button")).to_be_enabled()
    assert page.locator("#adm-lock-recheck").count() == 0
    admin_live.start_job()
    for name in ("delta", "full", "usebuild"):  # no other callback locks "Use build"
        expect(page.locator(f"#adm-lock-{name} button")).to_be_disabled()
    click_tab(page, "capability")
    expect(page.locator("#adm-lock-try button")).to_be_disabled()


def test_every_lock_name_is_in_exactly_one_group():
    names = [name for group in page_cb.LOCK_GROUPS for name, _ in group]
    assert sorted(names) == sorted(LOCK_NAMES)


@pytest.mark.parametrize("data", [None, {"n": 0, "running": False}, {"n": 1, "running": True}])
def test_nothing_is_redrawn_before_a_job_has_ended(make_settings, published_rulebook, data):
    settings = admin(make_settings)
    with pytest.raises(PreventUpdate):
        page_cb.redraw_overview_after_job(settings, data, [])
    with pytest.raises(PreventUpdate):
        page_cb.redraw_catalog_after_job(settings, data, "", False, (None,) * 6)


def test_b7_a_job_that_ends_does_nothing_to_an_overview_that_is_not_built(
    make_settings, published_rulebook
):
    settings = admin(make_settings)
    assert page_cb.redraw_overview_after_job(settings, ENDED, ["charter", "users"])
    with pytest.raises(PreventUpdate):
        page_cb.redraw_overview_after_job(settings, ENDED, ["overview", "users"])
