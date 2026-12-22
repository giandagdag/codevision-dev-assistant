"""Fix G17 part B (G17-6): the remembered-folder button reads "Use /<name>" and is the filled one;
"Choose workspace folder" turns light. With nothing remembered the server's drawing stays.

The string check runs everywhere; the browser check runs the real page and is skipped (not failed)
when Playwright is missing. The plan marks the browser check as required for B2."""

import pytest

from callbacks.screen_callbacks import da_workspace_callbacks as wcb
from tests.da_browser import INIT_SCRIPT, PICKER_SCRIPT
from tests.da_workspace_play import ready_to_build_id
from tests.test_da_g9_inbox_browser import WAIT_MS, serve, settings  # noqa: F401

pytestmark = pytest.mark.usefixtures("published_rulebook")

# Stands in for the remembered folder: the page's own script is wrapped when it is defined.
REMEMBER_SCRIPT = """
Object.defineProperty(window, 'daWorkspace', {configurable: true, get() { return undefined; },
  set(value) {
    value.chip = () => Promise.resolve({name: %s, permission: 'granted'});
    Object.defineProperty(window, 'daWorkspace', {value, writable: true, configurable: true});
  }});
"""
VARIANT_JS = "(el) => el.getAttribute('data-variant')"


def test_b1_the_label_has_a_slash_and_no_tooltip_is_added():
    assert "'Use /' + chip.name" in wcb.USE_BODY
    assert "Tooltip" not in wcb.USE_BODY


def test_b2_use_is_filled_choose_turns_light_and_no_folder_leaves_both_alone():
    assert "'filled']" in wcb.USE_BODY  # Use filled
    assert "[{display: 'none'}, nothing, nothing]" in wcb.USE_BODY  # nothing remembered: no change
    assert "chip.name ? 'light' : nothing" in wcb.CHOOSE_BODY  # Choose light, in its own callback


def _open(_chromium, url, remembered):
    context = _chromium.new_context()
    page = context.new_page()
    page.add_init_script(INIT_SCRIPT)
    page.add_init_script(PICKER_SCRIPT)
    page.add_init_script(REMEMBER_SCRIPT % (f"'{remembered}'" if remembered else "''"))
    page.goto(url)
    return context, page


@pytest.mark.parametrize("remembered", ["practice", ""])
def test_g17_6_the_start_step_colours(_chromium, settings, serve, remembered):  # noqa: F811
    request_id = ready_to_build_id(settings)
    context, page = _open(_chromium, f"{serve()}/?request={request_id}", remembered)
    try:
        choose = page.get_by_role("button", name="Choose workspace folder", exact=True)
        choose.wait_for(timeout=WAIT_MS)
        if remembered:
            use = page.get_by_role("button", name="Use /practice", exact=True)
            use.wait_for(timeout=WAIT_MS)
            assert use.get_attribute("data-variant") == "filled"
            assert choose.get_attribute("data-variant") == "light"
        else:
            assert page.get_by_role("button", name="Use /practice").count() == 0
            assert choose.get_attribute("data-variant") == "filled"
    finally:
        context.close()
