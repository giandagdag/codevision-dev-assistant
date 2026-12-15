"""Fix G21 B1: the shared page-ready wait (the browser rows are skipped without Playwright)."""

import pytest

from tests.da_browser import PAGE_READY_JS, wait_page_ready


def test_the_wait_script_checks_the_opening_text_and_the_target():
    assert "Opening..." in PAGE_READY_JS and "querySelector(target)" in PAGE_READY_JS
    assert "disabled" in PAGE_READY_JS and "getClientRects" in PAGE_READY_JS


def test_a_page_with_the_opening_text_is_not_ready_until_it_goes(make_page):
    page = make_page()
    page.set_content("<p>Opening...</p><button id='go'>Go</button>")
    with pytest.raises(Exception, match="Timeout"):
        wait_page_ready(page, timeout=300)
    page.evaluate("document.querySelector('p').remove()")
    wait_page_ready(page, "#go", timeout=2000)


def test_the_stuck_page_message_is_not_ready_either(make_page):
    page = make_page()
    page.set_content("<p>Still opening. The server has not answered yet.</p>")
    with pytest.raises(Exception, match="Timeout"):
        wait_page_ready(page, timeout=300)


def test_a_disabled_or_hidden_target_is_not_ready(make_page):
    page = make_page()
    page.set_content("<button id='go' disabled>Go</button><div id='h' style='display:none'>x</div>")
    for target in ("#go", "#h", "#missing"):
        with pytest.raises(Exception, match="Timeout"):
            wait_page_ready(page, target, timeout=300)
