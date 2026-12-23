"""Fix G37 step 4 (Part B): an Admin tab is built when it opens, with the content it had before."""

import pytest
from dash.exceptions import PreventUpdate

from agents.da_admin_cited import cited_counts, fires_in
from agents.da_admin_diff import build_timeline
from agents.da_admin_metrics import WINDOW_ALL, health_report
from agents.da_admin_overview import (
    MISSING_BACKUP_FILTER,
    REVIEW_QUEUE_FILTER,
    build_overview,
    server_settings_view,
)
from callbacks.screen_callbacks import da_admin_page_callbacks as page_cb
from callbacks.screen_callbacks.da_admin_arch_callbacks import no_update, notes_to_show
from db_table_functions.db_tbl_da_rulebook import get_active_version, save_new_version
from layouts import da_admin_page as layout
from layouts.da_admin_address import TAB_KEYS
from layouts.da_admin_common import ADMIN_TABS, body_id
from tests.test_da_admin_page import walk

ADMIN = "admin-0001"
ALL_TABS = [tab for tab, _, _ in ADMIN_TABS]
KEY_OF = {tab: key for key, tab in TAB_KEYS.items()}


@pytest.fixture
def settings(make_settings, published_rulebook, monkeypatch, tmp_path):
    """An Admin with two rulebook versions, so Version history has something to compare."""
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    rulebook = published_rulebook.rulebook
    policy = rulebook.policy.model_copy(update={"build_max_rounds": 4})
    updated = rulebook.model_copy(update={"policy": policy})
    save_new_version(settings.db_path, updated, 1, ADMIN, "Four rounds")
    return settings


def body(page, tab: str):
    """What is inside the body box of a tab."""
    return next(c for c in walk(page) if getattr(c, "id", None) == body_id(tab)).children


def same(left, right) -> bool:
    return str(left) == str(right)  # Dash writes a component as text with all its properties


def every_tab_drawn(settings):
    """The page as it was before G37: the data of all tabs, and every tab drawn at once."""
    db_path = settings.db_path
    return layout.admin_page(
        get_active_version(db_path),
        build_timeline(db_path),
        cited_counts(db_path),
        page_cb.queue_data(settings),
        build_overview(settings),
        health_report(db_path, WINDOW_ALL),
        server_settings_view(settings),
        fires_in(db_path),
    )


@pytest.mark.parametrize("tab", ALL_TABS)
def test_t3_a_tab_opened_from_the_address_is_as_before_and_the_others_wait(settings, tab):
    page = page_cb.admin_content(settings, layout.ADMIN_PATH, f"?tab={KEY_OF[tab]}")

    assert same(body(page, tab), body(every_tab_drawn(settings), tab))
    for other in ALL_TABS:
        waits = getattr(body(page, other), "id", None) == {"type": "adm-opening", "tab": other}
        assert waits == (other != tab), other


@pytest.mark.parametrize("tab", ALL_TABS)
def test_t3_a_tab_opened_by_a_click_is_as_before(settings, tab):
    built = page_cb.open_tab_body(settings, tab, ALL_TABS)

    if tab == "history":  # a click has always picked the newest older version there
        assert same(built, page_cb.history_content(settings))
    else:
        assert same(built, body(every_tab_drawn(settings), tab))


def test_b3_b9_a_tab_that_is_built_is_never_built_again(settings):
    with pytest.raises(PreventUpdate):
        page_cb.open_tab_body(settings, "charter", ["build", "users"])


SLOW = ("installed_packages", "module_paths")  # used by the Coding standards and catalog tabs


def test_t1_opening_overview_gets_nothing_of_another_tab(settings, monkeypatch):
    def not_now(*_args, **_kwargs):
        raise AssertionError("the data of a tab that is not open")

    for name in SLOW:
        monkeypatch.setattr(layout, name, not_now)
    for name in ("queue_data", "server_settings_view", "build_timeline", "cited_counts",
                 "fires_in"):  # fmt: skip
        monkeypatch.setattr(page_cb, name, not_now)

    assert page_cb.admin_content(settings, layout.ADMIN_PATH) is not None


def test_t1_another_tab_does_not_get_the_health_numbers(settings, monkeypatch):
    asked = []
    monkeypatch.setattr(page_cb, "health_report", lambda *a: asked.append(a))
    monkeypatch.setattr(page_cb, "build_overview", lambda *a: asked.append(a))

    page_cb.admin_content(settings, layout.ADMIN_PATH, "?tab=build")
    page_cb.open_tab_body(settings, "charter", ALL_TABS)

    assert asked == []


def prop(tree, component_id: str, name: str):
    return getattr(next(c for c in walk(tree) if getattr(c, "id", None) == component_id), name)


@pytest.mark.parametrize(
    ("goto", "view", "missing"),
    [
        (f"{REVIEW_QUEUE_FILTER}-0", page_cb.VIEW_QUEUE, False),
        (f"{MISSING_BACKUP_FILTER}-1", page_cb.VIEW_CAPS, True),
        ("1002", page_cb.VIEW_CAPS, False),
        ("", page_cb.VIEW_CAPS, False),
    ],
)
def test_b8_a_link_builds_the_catalog_on_its_view_or_filter(settings, goto, view, missing):
    built = page_cb.open_tab_body(settings, "capability", ["capability"], goto)

    assert prop(built, page_cb.CAT_VIEW_ID, "value") == view
    assert prop(built, page_cb.CAP_MISSING_ID, "checked") is missing


def test_a_report_line_that_says_something_stays_when_another_tab_is_built():
    assert notes_to_show("Last run", ["Started.", ""], None) == [no_update, "Last run"]
    assert notes_to_show("Last run", ["Started.", ""], "admin-data-version") == ["Last run"] * 2
