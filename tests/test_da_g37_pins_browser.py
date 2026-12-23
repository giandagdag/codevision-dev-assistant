"""Fix G37 step 2: what the Admin callbacks do in a real browser, pinned before the tabs are built
one at a time. Skipped when Playwright or its browser is missing."""

import re

from agents import da_accounts
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from tests.da_admin_live import admin_live, body_of, click_tab, expect, wait_polls  # noqa: F401

PASSWORD = "a-long-first-password"


def open_admin(make_live_page, live, search=""):
    page = make_live_page(live.url + search)
    page.get_by_role("tab", name="Overview", exact=True).wait_for(timeout=30000)
    return page


def test_the_address_follows_the_tab_and_the_catalog_view(make_live_page, admin_live):  # noqa: F811
    page = open_admin(make_live_page, admin_live)
    click_tab(page, "capability")
    page.wait_for_url("**tab=catalog&view=capabilities", timeout=20000)
    page.locator("#adm-cat-view").get_by_text("Review queue").click()
    page.wait_for_url("**tab=catalog&view=queue", timeout=20000)
    click_tab(page, "build")
    page.wait_for_url("**tab=build", timeout=20000)


def test_bars_and_locked_buttons_follow_a_job(
    make_live_page, admin_live, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(admin_cb, "offer_for", lambda policy: True)  # the Suggest button shows
    page = open_admin(make_live_page, admin_live, "?tab=catalog")
    expect(page.locator("#adm-lock-suggest button")).to_be_enabled()

    admin_live.start_job()
    expect(page.locator("#adm-job-bar-catalog")).to_contain_text("Reading code")
    expect(page.locator("#adm-job-bar-queue")).to_contain_text("Reading code")
    click_tab(page, "repo")  # built while the job runs, since step 4 of the fix
    for name in ("delta", "full", "usebuild", "recheck", "try", "suggest"):
        expect(page.locator(f"#adm-lock-{name} button")).to_be_disabled()
        expect(page.locator(f"#adm-lock-{name}")).to_have_attribute(
            "title", re.compile("A job is running: Reading code")
        )

    admin_live.end_job()
    expect(page.locator("#adm-job-bar-catalog")).to_be_empty()
    for name in ("delta", "full", "usebuild", "recheck", "try", "suggest"):
        expect(page.locator(f"#adm-lock-{name} button")).to_be_enabled()
        expect(page.locator(f"#adm-lock-{name}")).to_have_attribute("title", "")


def test_the_end_of_a_job_redraws_overview_and_the_lists_and_keeps_the_search(
    make_live_page, admin_live  # noqa: F811
):
    page = open_admin(make_live_page, admin_live)
    expect(body_of(page, "overview")).to_contain_text("2 AI proposals to review")
    click_tab(page, "capability")
    names = page.locator("#adm-cat-list tbody tr")
    expect(names.nth(1)).to_be_visible()  # more than one capability before the search
    page.locator("#adm-cat-search").fill("Uploads deputy")  # one made-up senior, one capability
    page.locator("#adm-cat-search").press("Enter")
    expect(names).to_have_count(1)

    admin_live.start_job()
    expect(page.locator("#adm-job-bar-catalog")).to_contain_text("Reading code")
    wait_polls(page)
    admin_live.save_cards("one", "two", "three")
    admin_live.end_job()

    expect(page.locator("#adm-cat-view")).to_contain_text("Review queue (3)")
    expect(page.locator("#adm-cat-search")).to_have_value("Uploads deputy")
    expect(names).to_have_count(1)
    expect(page.locator("#adm-rq-list")).to_contain_text("src/demo/three.py", use_inner_text=False)
    expect(body_of(page, "overview")).to_contain_text(
        "3 AI proposals to review", use_inner_text=False
    )


def test_the_users_list_fills_when_the_tab_opens(make_live_page, admin_live):  # noqa: F811
    asked = da_accounts.request_account(
        admin_live.settings, "DEE001", "Dee Tan", "dee001@uobgroup.com", PASSWORD, PASSWORD
    )
    assert asked.ok, asked.errors
    page = open_admin(make_live_page, admin_live)
    click_tab(page, "users")
    expect(page.locator("#da-users-table")).to_contain_text("Dee Tan")
    expect(page.locator("#da-users-status")).to_contain_text("Pending (1)")
    expect(page.locator("#da-users-admins")).to_contain_text("Admins come from the Admin list")


def test_a_save_shows_in_the_header_and_in_the_version_history(
    make_live_page, admin_live  # noqa: F811
):
    page = open_admin(make_live_page, admin_live)
    click_tab(page, "build")
    body = body_of(page, "build")
    body.get_by_role("button", name="Edit", exact=True).click()
    body.get_by_label("Max fix rounds").fill("4")
    body.get_by_label("Change note (required)").fill("Four rounds")
    body.get_by_role("button", name="Save as new version").click()
    expect(body).to_contain_text("Saved as v2")
    expect(page.locator("#da-admin-header-version")).to_contain_text("Active rulebook v2")
    click_tab(page, "history")
    expect(body_of(page, "history")).to_contain_text("Four rounds")


def test_the_overview_links_open_the_queue_and_tick_the_missing_backup_chip(
    make_live_page, admin_live  # noqa: F811
):
    admin_live.save_without_a_backup()
    page = open_admin(make_live_page, admin_live)
    page.get_by_role("button", name="Open Review queue").first.click()
    expect(page.locator("#adm-cat-pane-queue")).to_be_visible()
    expect(page.locator("#adm-cat-pane-caps")).to_be_hidden()
    click_tab(page, "overview")
    page.get_by_role("button", name="Assign", exact=True).first.click()
    expect(page.locator("#adm-cat-missing")).to_be_checked()


def test_the_stall_check_runs_on_every_poll_while_overview_is_open(
    make_live_page, admin_live, monkeypatch  # noqa: F811
):
    seen = []
    monkeypatch.setattr(admin_cb, "check_stall", lambda db_path: seen.append(db_path))
    page = open_admin(make_live_page, admin_live)
    before = len(seen)
    page.wait_for_timeout(6000)
    assert len(seen) >= before + 3
