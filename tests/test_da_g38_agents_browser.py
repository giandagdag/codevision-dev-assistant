"""G38 step 3 (T10): the Agents view in a real browser at 1366 px. Skipped when Playwright or its
browser is missing."""

import re

import pytest

from agents import da_agent_yaml
from agents.da_agent_links_store import make_links, save_links
from db_table_functions.db_tbl_da_rulebook import get_active_version
from tests.da_admin_live import (  # noqa: F401  (admin_live is a fixture)
    admin_live,
    click_tab,
    expect,
    open_with_console,
    wait_built,
    wait_polls,
)
from tests.da_g31_demo import G38_ENTRIES, demo_texts

ROWS = "#adm-agent-list .mantine-Accordion-item"


@pytest.fixture
def live(admin_live, monkeypatch):  # noqa: F811
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: G38_ENTRIES)
    save_agents(admin_live)
    return admin_live


def save_agents(live, *without: str) -> None:
    texts = {path: text for path, text in demo_texts().items() if path not in without}
    policy = get_active_version(live.settings.db_path).rulebook.policy
    assert policy.agent_standard_on  # the seed rulebook has the Harbour card filled in
    save_links(make_links(texts, policy), live.folder)


def wide_page(make_live_page, url: str):
    page, errors = open_with_console(make_live_page, url)
    page.set_viewport_size({"width": 1366, "height": 768})
    return page, errors


def open_agents(page) -> None:
    click_tab(page, "capability")
    wait_built(page, "capability")
    page.locator("#adm-cat-view").get_by_text("Agents (4)").click()
    expect(page.locator(ROWS)).to_have_count(4)


def test_t10_the_view_opens_by_a_click_and_stays_after_f5(make_live_page, live):
    page, errors = wide_page(make_live_page, live.url)
    open_agents(page)
    page.wait_for_url("**tab=catalog&view=agents", timeout=20000)

    page.reload()
    expect(page.locator(ROWS)).to_have_count(4)
    expect(page.locator("#adm-cat-pane-caps")).to_be_hidden()
    for label, shown in (("Review queue", "queue"), ("Capabilities", "caps")):
        page.locator("#adm-cat-view").get_by_text(label).click()
        expect(page.locator(f"#adm-cat-pane-{shown}")).to_be_visible()
        expect(page.locator("#adm-cat-pane-agents")).to_be_hidden()
    wait_polls(page)
    assert errors == []


def test_t10_a_shared_address_opens_the_view_and_nothing_overlaps(make_live_page, live):
    page, errors = wide_page(make_live_page, live.url + "?tab=catalog&view=agents")
    # by the name at the start of the row's button: other rows can name this agent too
    named = page.get_by_role("button", name=re.compile("^RATE_CHECK"))
    row = page.locator(ROWS).filter(has=named)
    row.first.get_by_role("button").click()
    expect(row.first).to_contain_text("Checks a quoted rate against the table.")
    expect(row.first.get_by_text("Step files")).to_be_visible()

    for number in range(4):  # the five cells of a row stand side by side, inside the row
        head = page.locator(ROWS).nth(number).get_by_role("button")
        cells = head.locator("div[style*='grid-template-columns'] > *")
        assert cells.count() == 5
        boxes = [cells.nth(n).bounding_box() for n in range(5)]
        for left, right in zip(boxes, boxes[1:], strict=False):
            assert left["x"] + left["width"] <= right["x"] + 1
        last, whole = boxes[-1], head.bounding_box()
        assert last["x"] + last["width"] <= whole["x"] + whole["width"] + 1
    assert page.evaluate("document.documentElement.scrollWidth") <= 1366
    assert errors == []


def test_the_search_and_a_job_that_ends_while_the_view_is_open(make_live_page, live):
    page, errors = wide_page(make_live_page, live.url)
    open_agents(page)
    page.locator("#adm-agent-search").fill("rate check")
    expect(page.locator(ROWS)).to_have_count(1)
    expect(page.locator(ROWS)).to_contain_text("2 files")

    live.start_job()
    wait_polls(page)
    save_agents(live, "src/harbour_steps/rate/step_check.py")
    live.end_job()

    expect(page.locator(ROWS)).to_contain_text("1 file")
    expect(page.locator(ROWS)).not_to_contain_text("2 files")
    expect(page.locator("#adm-agent-search")).to_have_value("rate check")
    expect(page.locator(ROWS)).to_have_count(1)
    assert errors == []


def test_a_job_that_ends_while_another_view_or_tab_is_open(make_live_page, live):
    page, errors = wide_page(make_live_page, live.url)
    for _ in range(2):  # first the catalog tab is not built yet, then it is on Capabilities
        live.start_job()
        wait_polls(page)
        live.end_job()
        wait_polls(page)
        click_tab(page, "capability")
        wait_built(page, "capability")
    expect(page.locator("#adm-cat-view")).to_contain_text("Agents (4)")
    assert page.locator(ROWS).count() == 0
    assert errors == []
