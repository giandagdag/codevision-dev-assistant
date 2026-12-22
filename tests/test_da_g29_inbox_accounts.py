"""G29 step 13: account cards in the Inbox, two Overview rows (A-5, A-6, A-10, G29-3, G29-5)."""

from datetime import UTC, datetime, timedelta

import pytest

from agents import da_accounts as accounts
from agents import da_current_user
from agents.da_account_cards import account_cards, pending_count
from agents.da_admin_overview import build_overview
from agents.da_inbox import senior_open_count
from callbacks.screen_callbacks import da_inbox_page_callbacks as inbox
from layouts.da_admin_overview_tab import _attention_list
from tests.da_tree import all_text

pytestmark = pytest.mark.usefixtures("published_rulebook")
PASSWORD = "a-long-first-password"
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)


def as_person(monkeypatch, tmp_path, lan_id, role="Admin", name="Boss Lee"):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": name, "role": role}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))


def ask(settings, lan_id, name="Dee Tan"):
    result = accounts.request_account(
        settings, lan_id, name, f"{lan_id.lower()}@uobgroup.com", PASSWORD, PASSWORD
    )
    assert result.ok, result.errors


@pytest.fixture
def settings(make_settings):
    return make_settings(admin_ids=("BOSS01", "BOSS02"), admins_file=None)


def test_g29_3_a_pending_account_is_a_card_with_checks_and_role(settings):
    ask(settings, "DEE001")
    ask(settings, "BOSS02", "Second Boss")

    cards = {c.lan_id: c for c in account_cards(settings, NOW)}

    assert cards["DEE001"].state == "pending" and cards["DEE001"].role_if_approved == "Developer"
    assert cards["BOSS02"].role_if_approved == "Admin"
    assert all(ok for _, ok in cards["DEE001"].checks) and len(cards["DEE001"].checks) == 3


def test_the_card_shows_for_every_admin_in_both_filters(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    for who in ("BOSS01", "BOSS02"):
        as_person(monkeypatch, tmp_path, who)
        for mine in (True, False):
            view = inbox.inbox_view(settings, inbox.INBOX_PATH, "", who, mine=mine)
            text = all_text(view.listing)
            assert "Account requests" in text and "DEE001" in text
            assert "can't tell if this LAN ID really belongs to Dee Tan" in text
            assert "Any one Admin can decide" in text


def test_a_developer_gets_no_cards_only_the_no_access_card(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "DEV001", "Developer")
    view = inbox.inbox_view(settings, inbox.INBOX_PATH, "", "DEV001")
    assert "Account requests" not in all_text(view.listing)


def test_g29_5_first_click_wins_and_the_card_then_says_who(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01", name="Boss One")
    first = inbox.decide_account(settings, "approve", "DEE001", None)
    assert first == ("DEE001: Approved.", "green")
    as_person(monkeypatch, tmp_path, "BOSS02", name="Boss Two")
    text, colour = inbox.decide_account(settings, "approve", "DEE001", None)
    assert (text, colour) == ("Already approved by Boss One.", "red")

    view = inbox.inbox_view(settings, inbox.INBOX_PATH, "", "BOSS02")
    shown = all_text(view.listing)
    assert "Approved by Boss One" in shown
    assert "Reason (needed only to reject)" not in shown  # a decided card has no buttons


def test_a_reject_needs_a_reason_and_the_card_shows_rejected_by(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01", name="Boss One")
    assert inbox.decide_account(settings, "reject", "DEE001", " ")[1] == "red"
    assert inbox.decide_account(settings, "reject", "DEE001", "Not on the team")[1] == "green"
    assert "Rejected by Boss One" in all_text(inbox.account_section(account_cards(settings)))


def test_a_decided_card_goes_after_seven_days(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01", name="Boss One")
    accounts.approve(settings, "DEE001", "BOSS01", "Boss One", now=NOW)
    assert len(account_cards(settings, NOW + timedelta(days=6))) == 1
    assert account_cards(settings, NOW + timedelta(days=8)) == []


def test_the_inbox_count_includes_pending_accounts(settings, monkeypatch, tmp_path):
    as_person(monkeypatch, tmp_path, "BOSS01")
    before = senior_open_count(settings, "BOSS01")
    ask(settings, "DEE001")
    assert pending_count(settings) == 1
    assert senior_open_count(settings, "BOSS01") == before + 1


def test_a_developer_session_cannot_decide_an_account(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "DEV001", "Developer")
    with pytest.raises(da_current_user.NotAdmin):
        inbox.decide_account(settings, "approve", "DEE001", None)
    assert pending_count(settings) == 1


# --- A-10: the two Overview rows ---


def rows_of(settings):
    return [item.text for item in build_overview(settings, NOW).attention]


def test_a10_the_account_row_appears_above_zero_and_not_at_zero(settings):
    assert not [t for t in rows_of(settings) if "account request" in t]
    ask(settings, "DEE001")
    assert "1 account request to approve." in rows_of(settings)
    ask(settings, "EVA001", "Eva Ng")
    assert "2 account requests to approve." in rows_of(settings)


def test_a10_the_senior_row_counts_saved_seniors_who_are_not_admins(settings):
    # the made-up seed names its seniors as plain text, none of them an Admin
    assert any(t.endswith("need an Admin senior.") for t in rows_of(settings))
    seed_rows = build_overview(settings, NOW).attention
    assert all(item.level != "red" for item in seed_rows if "Admin senior" in item.text)


def test_a10_the_new_rows_draw_as_buttons_that_open_the_right_tab(settings):
    ask(settings, "DEE001")
    items = build_overview(settings, NOW).attention
    drawn = _attention_list(items)
    text = all_text(drawn)
    assert "account request" in text and "Open Users" in text
    assert "Open Capability catalog" in text
