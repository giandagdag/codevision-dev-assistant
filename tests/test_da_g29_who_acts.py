"""G29 step 7: whoever is signed in is the one who acts and whose requests are listed (W-1, R-1)."""

import pytest

from agents import da_current_user
from agents.da_current_user import NotSignedIn, acting_id
from agents.da_enhance_flow import start_enhance_request
from agents.da_understand_flow import create_understand_request, list_my_requests
from db_table_functions.db_tbl_da_requests import list_my_requests as list_in_db

FIRST = "Add an expiry date to the limits report so I can see old limits"


def as_person(monkeypatch, lan_id):
    """Pretend a signed-in session of `lan_id` (the real session needs a Flask request)."""
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": "x", "role": "Developer"}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)


def test_a_new_request_saves_the_signed_in_lan_id_and_lists_only_mine(
    make_settings, published_rulebook, monkeypatch
):
    settings = make_settings(developer_id="dev-home-01")
    as_person(monkeypatch, "DEV001")
    mine = create_understand_request(settings, FIRST).request.request_id
    as_person(monkeypatch, "DEV002")
    other = create_understand_request(settings, FIRST).request.request_id
    enhance = start_enhance_request(settings).request_id

    assert [r.request_id for r in list_my_requests(settings)] == [enhance, other]
    as_person(monkeypatch, "DEV001")
    assert [r.request_id for r in list_my_requests(settings)] == [mine]


def test_the_list_ignores_case_r1(make_settings, published_rulebook):
    settings = make_settings()
    made = create_understand_request(settings, FIRST, developer_id="DEV001")
    request_id = made.request.request_id

    assert [r.request_id for r in list_in_db(settings.db_path, "dev001")] == [request_id]


def test_with_no_session_nobody_acts(make_settings, monkeypatch):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    with pytest.raises(NotSignedIn):
        acting_id(make_settings())


def test_with_the_test_switch_the_actor_is_the_settings_developer(make_settings):
    assert acting_id(make_settings(developer_id="dev-0007")) == "dev-0007"
