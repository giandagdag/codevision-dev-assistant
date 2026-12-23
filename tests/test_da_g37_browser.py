"""Fix G37 step 4 (T4 to T8): the Admin tabs are built one at a time, in a real browser.
Skipped when Playwright or its browser is missing."""

import pytest

from callbacks.screen_callbacks import da_admin_arch_callbacks as arch_cb
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from layouts.da_admin_arch_bar import RUN_LABEL
from layouts.da_admin_common import ADMIN_TABS
from tests.da_admin_live import (  # noqa: F401  (admin_live is a fixture)
    admin_live,
    body_of,
    click_tab,
    expect,
    open_with_console,
    wait_built,
    wait_polls,
)

ALL_TABS = [tab for tab, _, _ in ADMIN_TABS]


def test_t4_three_polls_and_every_tab_without_a_console_error(
    make_live_page, admin_live  # noqa: F811
):
    page, errors = open_with_console(make_live_page, admin_live.url)
    wait_polls(page)
    expect(body_of(page, "users")).to_have_text("Opening...", use_inner_text=False)
    for tab in ALL_TABS:
        click_tab(page, tab)
        wait_built(page, tab)
    wait_polls(page)
    assert errors == []


def test_t5_a_job_that_ran_while_only_overview_was_open(make_live_page, admin_live):  # noqa: F811
    page, errors = open_with_console(make_live_page, admin_live.url)
    expect(body_of(page, "overview")).to_contain_text("2 AI proposals to review")
    admin_live.start_job()
    wait_polls(page)
    admin_live.save_cards("one", "two", "three")
    admin_live.end_job()
    expect(body_of(page, "overview")).to_contain_text("3 AI proposals to review")
    expect(body_of(page, "capability")).to_have_text("Opening...", use_inner_text=False)

    click_tab(page, "capability")
    expect(page.locator("#adm-cat-view")).to_contain_text("Review queue (3)")
    expect(page.locator("#adm-lock-try button")).to_be_enabled()
    admin_live.start_job()
    expect(page.locator("#adm-lock-try button")).to_be_disabled()
    assert errors == []


@pytest.mark.parametrize(
    ("button", "tab", "shown"),
    [
        ("Open Review queue", "capability", "#adm-cat-pane-queue"),
        ("Assign", "capability", "#adm-cat-pane-caps"),
        ("Coding standards", "coding", "#adm-body-coding"),
        ("Build and test", "build", "#adm-body-build"),
    ],
)
def test_t6_a_link_on_overview_as_the_first_click(
    make_live_page, admin_live, button, tab, shown  # noqa: F811
):
    admin_live.save_without_a_backup()
    page, errors = open_with_console(make_live_page, admin_live.url)
    body_of(page, "overview").get_by_role("button", name=button, exact=True).first.click()
    wait_built(page, tab)
    expect(page.locator(shown)).to_be_visible()
    if button == "Open Review queue":
        page.wait_for_url("**tab=catalog&view=queue", timeout=20000)
    if tab == "capability":
        chip = expect(page.locator("#adm-cat-missing"))
        chip.to_be_checked() if button == "Assign" else chip.not_to_be_checked()
    assert errors == []


def test_t6_an_address_with_a_view_and_the_link_from_the_catalog(
    make_live_page, admin_live  # noqa: F811
):
    page, errors = open_with_console(make_live_page, admin_live.url + "?tab=catalog&view=queue")
    expect(page.locator("#adm-cat-pane-queue")).to_be_visible()
    page.locator("#adm-cat-view").get_by_text("Capabilities").click()
    page.get_by_role("button", name="Repository and index", exact=True).click()
    wait_built(page, "repo")
    assert errors == []


@pytest.mark.parametrize("button", ["Edit", "Change"])  # the tab's Edit, a golden example's Change
def test_t6_edit_on_a_tab_that_was_just_built(make_live_page, admin_live, button):  # noqa: F811
    page, errors = open_with_console(make_live_page, admin_live.url)
    click_tab(page, "coding")
    body_of(page, "coding").get_by_role("button", name=button, exact=True).first.click()
    expect(body_of(page, "coding")).to_contain_text("Editing Coding standards")
    expect(page.get_by_role("tab", name="Overview", exact=True)).to_be_disabled()
    assert errors == []


def test_t7_the_search_is_still_there_after_another_tab(make_live_page, admin_live):  # noqa: F811
    page, _errors = open_with_console(make_live_page, admin_live.url)
    click_tab(page, "capability")
    names = page.locator("#adm-cat-list tbody tr")
    page.locator("#adm-cat-search").fill("Uploads deputy")
    page.locator("#adm-cat-search").press("Enter")
    expect(names).to_have_count(1)
    page.locator("#adm-cat-view").get_by_text("Review queue").click()
    page.locator("#adm-rq-search").fill("two")
    expect(page.locator("#adm-rq-count")).to_contain_text("Showing 1 of 2")
    click_tab(page, "charter")
    wait_built(page, "charter")
    click_tab(page, "capability")
    page.wait_for_timeout(1500)  # a second build would have replaced the tab by now
    expect(page.locator("#adm-rq-search")).to_have_value("two")
    expect(page.locator("#adm-rq-count")).to_contain_text("Showing 1 of 2")
    expect(page.locator("#adm-cat-search")).to_have_value("Uploads deputy")
    expect(names).to_have_count(1)


def test_t8_an_edit_locks_the_tabs_and_a_save_updates_the_header(
    make_live_page, admin_live  # noqa: F811
):
    page, errors = open_with_console(make_live_page, admin_live.url)
    click_tab(page, "build")
    body = body_of(page, "build")
    body.get_by_role("button", name="Edit", exact=True).click()
    body.get_by_label("Max fix rounds").fill("4")
    for label in ("Overview", "Users"):  # one tab that is built and one that is not
        expect(page.get_by_role("tab", name=label, exact=True)).to_be_disabled()
    wait_polls(page)
    expect(body.get_by_label("Max fix rounds")).to_have_value("4")  # the open form stays
    body.get_by_label("Change note (required)").fill("Four rounds")
    body.get_by_role("button", name="Save as new version").click()
    expect(page.locator("#da-admin-header-version")).to_contain_text("Active rulebook v2")
    expect(page.get_by_role("tab", name="Users", exact=True)).to_be_enabled()
    assert errors == []


def test_b5_a_started_report_note_stays_when_another_tab_with_a_report_line_is_built(
    make_live_page, admin_live, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(arch_cb, "get_admin_settings", lambda: admin_live.settings)
    monkeypatch.setattr(arch_cb, "run_action", lambda _settings: "Made-up: started.")
    monkeypatch.setattr(arch_cb, "last_run_note", lambda _settings: "Made-up: last run.")
    admin_live.save_with_architecture_rules()  # without rules the charter has no report line
    page, errors = open_with_console(make_live_page, admin_live.url)
    click_tab(page, "charter")
    expect(body_of(page, "charter")).to_contain_text("Made-up: last run.")
    body_of(page, "charter").get_by_role("button", name=RUN_LABEL, exact=True).click()
    expect(body_of(page, "charter")).to_contain_text("Made-up: started.")
    click_tab(page, "capability")
    expect(body_of(page, "capability")).to_contain_text("Made-up: last run.")
    click_tab(page, "charter")
    expect(body_of(page, "charter")).to_contain_text("Made-up: started.")
    assert errors == []


def test_b3_the_first_open_draws_once_and_later_opens_refresh(
    make_live_page, admin_live, monkeypatch  # noqa: F811
):
    drawn = {"history": 0, "overview": 0}

    def counted(name, real):
        def run(*args, **kwargs):
            drawn[name] += 1
            return real(*args, **kwargs)

        return run

    monkeypatch.setattr(admin_cb, "history_content", counted("history", admin_cb.history_content))
    monkeypatch.setattr(admin_cb, "build_overview", counted("overview", admin_cb.build_overview))
    page, _errors = open_with_console(make_live_page, admin_live.url + "?tab=charter")
    for tab in ("history", "overview"):
        click_tab(page, tab)
        wait_built(page, tab)
        page.wait_for_timeout(1500)
        assert drawn[tab] == 1
        click_tab(page, "charter")
        click_tab(page, tab)
        page.wait_for_timeout(1500)
        assert drawn[tab] == 2
