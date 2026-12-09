"""G13 K7 (G13-20): Coding standards shows the old library list as Notes and the installed list."""

import pytest
from dash.exceptions import PreventUpdate

from agents import da_installed_packages as ip
from callbacks.screen_callbacks.da_admin_page_callbacks import installed_list_action
from layouts.da_admin_page import TAB_CODING, tab_content
from tests.test_da_admin_page import all_text
from tests.test_da_admin_rule_screen import ADMIN, settings_for

OUT = "yaml\tPyYAML\t6.0\npydantic\tpydantic\t2.9\n"


@pytest.fixture(autouse=True)
def _fake_list(monkeypatch):
    ip._cache.clear()
    calls = []

    def probe(path, args):
        calls.append(path)
        return OUT

    monkeypatch.setattr(ip, "_probe", probe)
    return calls


def test_coding_standards_shows_notes_and_the_installed_list(published_rulebook):
    text = all_text(tab_content(TAB_CODING, published_rulebook))
    assert "Notes (no longer used for checks)" in text
    assert "Approved libraries" not in text
    assert "Installed on the server" in text
    assert "Check again" in text


def test_search_filters_and_check_again_reads_fresh(make_settings, _fake_list):
    settings = settings_for(make_settings)
    shown = all_text(installed_list_action(settings, "yam", False))
    assert "PyYAML" in shown and "pydantic" not in shown
    before = len(_fake_list)
    installed_list_action(settings, "", True)
    assert len(_fake_list) == before + 1


def test_only_an_admin_reads_the_list(make_settings):
    other = make_settings(admin_ids=(ADMIN,), developer_id="someone-else")
    with pytest.raises(PreventUpdate):
        installed_list_action(other, "", False)
