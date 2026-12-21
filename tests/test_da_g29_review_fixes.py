"""G29 code review round 1: old owner IDs, Admin file routing, Inbox role, Users tab messages."""

import json

import pytest
from flask import Flask

from agents import da_current_user
from agents import da_escalation_routing as routing
from agents.da_request_search import assign_owner, everyone_rows
from agents.da_senior_access import can_open_inbox
from agents.da_users_list import BAD_FILE_PREFIX, admin_card, admin_file_missing
from layouts import da_admin_users_tab as users_tab
from pydantic_classes.da_escalation_models import ADMIN_LABEL, UNASSIGNED
from pydantic_classes.da_rulebook_models import Capability
from tests.da_tree import all_text
from tests.test_da_g29_home_search import OTHER_TEXT, add_account, as_person, make

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_an_old_owner_id_with_no_account_is_unknown_and_can_be_assigned(
    make_settings, monkeypatch, tmp_path
):
    settings = make_settings()
    request_id = make(settings, monkeypatch, tmp_path, "dev-home-01", OTHER_TEXT)
    add_account(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "ADM001", "Admin")

    assert [row.owner_label for row in everyone_rows(settings)] == ["Owner unknown"]
    assert assign_owner(settings, request_id, "DEE001") == ""
    assert everyone_rows(settings)[0].owner_label == "Dee Tan (DEE001)"
    # now an account has it: first click wins, a second Admin cannot take it over
    assert assign_owner(settings, request_id, "DEE001") == "This request already has an owner."


def test_routing_goes_to_all_admins_when_only_the_admin_file_names_admins(make_settings, tmp_path):
    settings = make_settings(admins_file=tmp_path / "da_admins.json", admin_ids=())
    settings.admins_file.write_text(json.dumps([{"lan_id": "ADM001", "name": "Dee Tan"}]))
    routing.configure_admins(settings)
    try:
        route = routing.route_for(
            [Capability(name="L", description="d", named_senior="gone", path_patterns=["*"])],
            "L", [],
        )
        assert route.senior_label == UNASSIGNED
        assert routing.with_admin_fallback(route).senior_label == ADMIN_LABEL
    finally:
        routing.configure_admins(None)


def test_g29_15_an_admin_removed_from_the_file_keeps_the_role_until_sign_in_again(
    make_settings, tmp_path, monkeypatch
):
    settings = make_settings(admins_file=tmp_path / "da_admins.json", admin_ids=())
    settings.admins_file.write_text(json.dumps([{"lan_id": "ADM001", "name": "Dee Tan"}]))
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    app = Flask("t")
    app.secret_key = "x"
    with app.test_request_context("/"):
        from flask import session

        session.update({"lan_id": "ADM001", "name": "Dee Tan", "role": "Admin"})
        assert can_open_inbox(settings, "ADM001")
        settings.admins_file.write_text("[]")  # removed from the file after sign-in
        assert can_open_inbox(settings, "ADM001")  # the session role decides (W-2)
        session["role"] = "Developer"  # what the next sign-in would give
        assert not can_open_inbox(settings, "ADM001")


def test_the_users_tab_says_when_the_admin_file_is_bad_or_missing(make_settings, tmp_path):
    settings = make_settings(admins_file=tmp_path / "da_admins.json", admin_ids=("ADM001",))
    assert admin_file_missing(settings)
    assert "DA_ADMIN_IDS decides" in all_text(users_tab.admins_card("", [], True))

    settings.admins_file.write_text("not json")
    error, _ = admin_card(settings)
    assert error.startswith(BAD_FILE_PREFIX)
    assert not admin_file_missing(settings)
    assert BAD_FILE_PREFIX in all_text(users_tab.admins_card(error, []))
