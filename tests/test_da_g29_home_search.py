"""G29 step 11: Home search, Mine / Everyone, Owner, Assign owner (R-2, R-3, R-7, G29-10, -14)."""

import json
from types import SimpleNamespace

import pytest
from dash.exceptions import PreventUpdate

from agents import da_current_user
from agents.da_admin_audit import read_admin_events
from agents.da_request_search import (
    NOT_FOUND,
    assign_owner,
    assignable_accounts,
    everyone_rows,
    search_requests,
)
from agents.da_understand_flow import create_understand_request, list_my_requests
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import insert_account
from tests.da_tree import all_text

pytestmark = pytest.mark.usefixtures("published_rulebook")

EMAIL_TEXT = "Send an email when a limit expires"
OTHER_TEXT = "Show the branch code on the statement"


def as_person(monkeypatch, tmp_path, lan_id, role="Developer"):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": "Some Person", "role": role}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))


def make(settings, monkeypatch, tmp_path, lan_id, text):
    """A request with one confirmed record whose objective is `text` (the words search reads it)."""
    as_person(monkeypatch, tmp_path, lan_id)
    request_id = create_understand_request(settings, text, developer_id=lan_id).request.request_id
    record = json.dumps({"title": "A change", "objective": text, "acceptance_criteria": []})
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT INTO da_request_records VALUES (?, 1, ?, ?, '2026-12-01T00:00:00Z')",
            (request_id, record, lan_id),
        )
    return request_id


def add_account(settings, lan_id, status="active"):
    with open_db(settings.db_path) as conn:
        insert_account(conn, {
            "lan_id": lan_id, "email": f"{lan_id.lower()}@example.test", "full_name": "Dee Tan",
            "password_hash": "x", "status": status, "created_at": "2026-12-01T00:00:00Z",
        })  # fmt: skip


def test_words_search_finds_only_my_own_requests(make_settings, monkeypatch, tmp_path):
    settings = make_settings()
    mine = make(settings, monkeypatch, tmp_path, "DEV001", EMAIL_TEXT)
    make(settings, monkeypatch, tmp_path, "DEV002", EMAIL_TEXT)
    as_person(monkeypatch, tmp_path, "DEV001")

    result = search_requests(settings, "email")

    assert [r.request_id for r in result.rows] == [mine]
    assert result.line == "1 of your requests match 'email'"
    assert [r.request_id for r in list_my_requests(settings)] == [mine]


def test_a_full_id_gives_a_card_for_anyones_request_and_case_is_ignored(
    make_settings, monkeypatch, tmp_path
):
    settings = make_settings()
    make(settings, monkeypatch, tmp_path, "DEV001", EMAIL_TEXT)
    theirs = make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    as_person(monkeypatch, tmp_path, "DEV001")

    card = search_requests(settings, theirs.lower()).card

    assert card.request_id == theirs
    assert card.mine is False
    assert card.owner_label == "Owner unknown"  # no account has DEV002 (old-data rule)


def test_a_partial_id_searches_only_my_own_and_an_unknown_id_says_so(
    make_settings, monkeypatch, tmp_path
):
    settings = make_settings()
    theirs = make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    as_person(monkeypatch, tmp_path, "DEV001")

    assert search_requests(settings, theirs[:-1]).rows == []
    assert search_requests(settings, "CVDA-2099-9999").line == NOT_FOUND


def test_everyone_is_for_admins_only(make_settings, monkeypatch, tmp_path):
    settings = make_settings()
    make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    as_person(monkeypatch, tmp_path, "DEV001")
    with pytest.raises(da_current_user.NotAdmin):
        everyone_rows(settings)
    with pytest.raises(da_current_user.NotAdmin):
        assign_owner(settings, "CVDA-2026-0001", "DEV002")
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")
    assert [r.owner for r in everyone_rows(settings)] == ["DEV002"]


def test_assign_owner_on_an_unknown_owner_saves_and_audits(make_settings, monkeypatch, tmp_path):
    settings = make_settings()
    request_id = make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE da_requests SET developer_id = ''")
    add_account(settings, "DEE001")
    add_account(settings, "OLD001", "disabled")
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")

    assert [row.owner_label for row in everyone_rows(settings)] == ["Owner unknown"]
    assert [lan for lan, _ in assignable_accounts(settings)] == ["DEE001"]
    assert assign_owner(settings, request_id, "OLD001") == "Pick an active account."
    assert assign_owner(settings, request_id, "DEE001") == ""
    assert everyone_rows(settings)[0].owner_label == "Dee Tan (DEE001)"
    assert assign_owner(settings, request_id, "DEE001") == "This request already has an owner."
    event = [e for e in read_admin_events() if e["kind"] == "owner_assigned"]
    assert len(event) == 1
    assert event[0]["lan_id"] == "ADM001"
    assert request_id in event[0]["text"]
    assert "DEE001" in event[0]["text"]


# --- the Home screen ---


@pytest.fixture
def home(make_settings, monkeypatch):
    from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb

    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return cb, settings


def test_g29_10_a_developer_home_has_the_search_box_and_no_switch(home, monkeypatch, tmp_path):
    cb, settings = home
    mine = make(settings, monkeypatch, tmp_path, "DEV001", EMAIL_TEXT)
    make(settings, monkeypatch, tmp_path, "DEV002", EMAIL_TEXT)
    as_person(monkeypatch, tmp_path, "DEV001")

    text = all_text(cb.show_page("?q=email", 0))

    assert "Search" in text and "Words search only your own requests" in text
    assert "1 of your requests match 'email'" in text
    assert "Everyone" not in text
    assert mine in text


def test_g29_14_an_admin_sees_everyone_with_owner_and_assign_owner(home, monkeypatch, tmp_path):
    cb, settings = home
    make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE da_requests SET developer_id = ''")
    add_account(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")

    mine_text = all_text(cb.show_page("?", 0))
    everyone_text = all_text(cb.show_page("?view=everyone", 0))

    assert "Everyone" in mine_text and "Owner unknown" not in mine_text
    assert "Owner unknown" in everyone_text and "Assign owner" in everyone_text


def test_r7_assign_owner_is_in_the_banner_for_an_admin_only(home, monkeypatch, tmp_path):
    cb, settings = home
    request_id = make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE da_requests SET developer_id = ''")  # #201 option A: opens read only
    add_account(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")
    admin_text = all_text(cb.show_page(f"?request={request_id}", 0))
    assert "no known owner. Read only." in admin_text and "Assign owner" in admin_text
    as_person(monkeypatch, tmp_path, "DEV001")
    dev_text = all_text(cb.show_page(f"?request={request_id}", 0))
    assert "no known owner. Read only." in dev_text and "Assign owner" not in dev_text
    assert cb._assign_in_banner(settings, request_id, "Dee Tan") == []  # has an owner
    # the banner's button uses the same ids as the Everyone row, so the same click callback saves
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")
    monkeypatch.setattr(cb, "ctx", SimpleNamespace(triggered_id={"request": request_id}))
    assert cb.assign_owner_click(1, "DEE001") == "Saved."
    assert "Viewing" in all_text(cb.show_page(f"?request={request_id}", 0))
    assert "no known owner" not in all_text(cb.show_page(f"?request={request_id}", 0))


def test_creating_a_request_still_needs_an_owner(make_settings):
    from db_table_functions.db_tbl_da_requests import create_request

    settings = make_settings()
    with pytest.raises(ValueError):
        create_request(settings.db_path, "A title", "")


def test_a_developer_cannot_see_everyone_by_typing_the_address(home, monkeypatch, tmp_path):
    cb, settings = home
    make(settings, monkeypatch, tmp_path, "DEV002", OTHER_TEXT)
    as_person(monkeypatch, tmp_path, "DEV001")

    assert "DEV002" not in all_text(cb.show_page("?view=everyone", 0))


def test_the_assign_owner_click_refuses_a_developer_and_audits(home, monkeypatch, tmp_path):
    cb, settings = home
    as_person(monkeypatch, tmp_path, "DEV001")
    monkeypatch.setattr(cb, "ctx", SimpleNamespace(triggered_id={"request": "CVDA-2026-0001"}))

    with pytest.raises(PreventUpdate):
        cb.assign_owner_click(1, "DEV001")

    (row,) = [e for e in read_admin_events() if e["kind"] == "access_denied"]
    assert row["lan_id"] == "DEV001" and "assign_owner" in row["text"]
