"""Fix G52 Part D: an open rule draft shows on every way a tab is opened (G52-1, 2, 3, 7), and the
watcher draws the banner again only when the state of its report changed (G52-5)."""

from datetime import datetime, timedelta

import pytest

from agents import da_admin_job as job
from agents.da_rule_draft import (
    STATE_DISCARDED,
    STATE_PUBLISHED,
    close_draft,
    draft_report_state,
    read_draft,
    set_report_state,
    write_draft,
)
from callbacks.screen_callbacks import da_admin_page_callbacks as page_cb
from layouts.da_admin_address import TAB_KEYS
from layouts.da_admin_common import ADMIN_TABS, body_id
from layouts.da_admin_draft import DRAFT_MARK
from layouts.da_admin_page import ADMIN_PATH
from tests.test_da_admin_page import all_text, walk

ADMIN = "admin-0001"
NEW_TITLE = "A made-up title that only the draft has"
RULE_OF = {"coding": "CV-PY-001", "ui": "CV-UI-001"}
KEY_OF = {tab: key for key, tab in TAB_KEYS.items()}
ALL_TABS = [tab for tab, _, _ in ADMIN_TABS]


@pytest.fixture
def settings(make_settings, published_rulebook, monkeypatch, tmp_path):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    return make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)


def draft_on(settings, rulebook, tab: str, user: str = ADMIN) -> dict:
    """An open draft made on this tab: one rule of the tab has another title. It replaces a draft
    that is open already."""
    rules = [
        r.model_copy(update={"title": NEW_TITLE}) if r.rule_id == RULE_OF[tab] else r
        for r in rulebook.rules
    ]
    changed = rulebook.model_copy(update={"rules": rules})
    return write_draft(settings.db_path, changed, 1, tab, "Reworded", user, replace=True)


def by_click(settings, tab: str):
    return page_cb.open_tab_body(settings, tab, ALL_TABS)


def by_address(settings, tab: str):
    page = page_cb.admin_content(settings, ADMIN_PATH, f"?tab={KEY_OF[tab]}")
    return next(c for c in walk(page) if getattr(c, "id", None) == body_id(tab))


WAYS = pytest.mark.parametrize("opened", [by_click, by_address])


@WAYS
@pytest.mark.parametrize("tab", ["coding", "ui"])
def test_g52_1_2_the_banner_and_the_draft_values_are_there(
    settings, published_rulebook, tab, opened
):
    draft_on(settings, published_rulebook.rulebook, tab)

    text = all_text(opened(settings, tab))

    assert f"Draft based on v1 by {ADMIN}" in text and "Impact report: not started" in text
    assert "Publish as v2" in text and "Discard draft" in text
    assert NEW_TITLE in text
    assert (DRAFT_MARK in text) == (tab == "ui")  # the read view of Coding standards has no counter


def test_g52_2_the_page_header_still_names_the_active_version(settings, published_rulebook):
    draft_on(settings, published_rulebook.rulebook, "coding")

    text = all_text(page_cb.admin_content(settings, ADMIN_PATH, "?tab=coding"))

    assert "Active rulebook v1" in text


@WAYS
def test_g52_1_2_a_report_that_hangs_says_failed_at_once(settings, published_rulebook, opened):
    """D2: the stall check runs before the banner is drawn."""
    draft = draft_on(settings, published_rulebook.rulebook, "coding")
    set_report_state(settings.db_path, "running", draft_id=draft["draft_id"])
    long_ago = datetime.now() - timedelta(minutes=30)
    job.begin(None, long_ago, ADMIN, "impact", "Check impact")
    job.progress(None, 120, 480, now=long_ago, stage="exact")

    text = all_text(opened(settings, "coding"))

    assert "Impact report: failed" in text and "Run report" in text
    assert draft_report_state(read_draft(settings.db_path)) == "failed"


@WAYS
@pytest.mark.parametrize("tab", [tab for tab in ALL_TABS if tab != "coding"])
def test_g52_3_no_other_tab_shows_the_draft(settings, published_rulebook, tab, opened):
    draft_on(settings, published_rulebook.rulebook, "coding")

    text = all_text(opened(settings, tab))

    assert "Draft based on" not in text and "Discard draft" not in text
    assert NEW_TITLE not in text and DRAFT_MARK not in text


@WAYS
@pytest.mark.parametrize("state", [STATE_PUBLISHED, STATE_DISCARDED])
def test_g52_7_a_closed_draft_has_no_banner(settings, published_rulebook, state, opened):
    draft_on(settings, published_rulebook.rulebook, "coding")
    assert "Draft based on" in all_text(opened(settings, "coding"))  # it was there before
    close_draft(settings.db_path, state)

    text = all_text(opened(settings, "coding"))

    assert "Draft based on" not in text and NEW_TITLE not in text
