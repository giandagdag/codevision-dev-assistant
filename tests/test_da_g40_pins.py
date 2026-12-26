"""Fix G40 step 1: what works today and must still work after the four safety gaps are closed.

Green on the source before G40. Every person and number here is made up.
"""

import pytest
from flask import Flask, session

from agents import da_accounts, da_current_user
from agents.da_current_user import NotAdmin, require_admin
from agents.da_understand_checks import developer_message_problem
from agents.da_understand_flow import create_understand_request, get_understand_view, submit_form
from db_table_functions.db_tbl_da_understand import get_session
from tests.da_old_shapes import old_decision_session_request
from tests.da_play import ANSWERS
from tests.test_da_g29_session import GOOD, make_account, make_app
from tests.test_da_llm_client_onprem import FakePost, make_client, reply_with
from web import da_sign_in, da_sign_in_pages

DASH = "/_dash-update-component"


@pytest.fixture
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setattr(da_sign_in, "OPEN_PATHS", (*da_sign_in.OPEN_PATHS, "/_test_sign_in"))
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


@pytest.fixture
def signed_in(make_settings, strict):
    """(settings, a browser that is signed in as DEV001)."""
    settings = make_settings()
    make_account(settings)
    client = make_app(settings).test_client()
    client.get("/_test_sign_in?id=DEV001")
    return settings, client


# --- Part A ---


def test_the_sign_in_page_messages_stay():
    assert da_sign_in_pages.LOGIN_MESSAGES == {
        "disabled": "This account is disabled. Ask an Admin.",
        "reset": "Your password was reset by an Admin. Sign in with the temporary password.",
    }


def test_a_signed_in_person_can_open_pages_and_click(signed_in):
    _, client = signed_in

    assert client.get("/").status_code == 200
    assert client.post(DASH).status_code == 200


def test_a_call_without_a_session_is_refused_and_keeps_the_form_token(make_settings, strict):
    client = make_app(make_settings()).test_client()
    with client.session_transaction() as saved:
        saved["token"] = "made-up-token"

    assert client.post(DASH).status_code == 401
    with client.session_transaction() as saved:
        assert saved["token"] == "made-up-token"  # a side request never breaks the sign-in form


def test_an_own_password_change_keeps_the_session(signed_in):
    settings, client = signed_in
    assert da_accounts.change_password(settings, "DEV001", GOOD, GOOD + "2", GOOD + "2").ok
    with client.session_transaction() as saved:
        saved["v"] += 1  # what the change-password page does for this session

    assert client.get("/").status_code == 200
    assert client.post(DASH).status_code == 200


def test_the_role_of_the_session_decides(strict):
    server = Flask(__name__)
    server.secret_key = "k"
    with server.test_request_context():
        session.update({"lan_id": "ADM001", "name": "Ann", "role": "Admin"})
        assert require_admin()["lan_id"] == "ADM001"
        session["role"] = "Developer"
        with pytest.raises(NotAdmin):
            require_admin()


# --- Part B ---


def _submit(settings, opening, reason):
    view = create_understand_request(settings, opening)
    return submit_form(settings, view.request.request_id, [reason, *ANSWERS[1:], ""], view.revision)


def test_an_ordinary_request_goes_on_without_a_senior(make_settings, published_rulebook):
    settings = make_settings()
    view = _submit(settings, "A monthly loan report", "The report is needed each month")

    saved = get_session(settings.db_path, view.request.request_id)
    assert view.request.status != "STOPPED"
    assert not saved.needs_senior and not saved.record.destructive


def test_destructive_work_goes_on_with_questions_for_a_senior(make_settings, published_rulebook):
    settings = make_settings()
    view = _submit(settings, "Delete all rows of the old rates table", "clean-up")

    saved = get_session(settings.db_path, view.request.request_id)
    assert view.request.status != "STOPPED"
    assert saved.needs_senior and saved.record.destructive


# --- Part C ---


@pytest.mark.parametrize(
    "text",
    [
        "Show the first 20 rows and 3 columns",
        "Request CVDA-2026-0042 from 25 Dec 2026, 17:21",
        "The limit is SGD 1,250,000.00",
        "It fails since version 3.14.2",
    ],
)
def test_ordinary_numbers_are_accepted(text):
    assert developer_message_problem(text) is None


# --- Part D ---


def test_a_whole_reply_of_the_work_client_is_returned(make_settings, monkeypatch):
    post = FakePost(reply_with(200, {
        "choices": [{"message": {"content": "all of it"}, "finish_reason": "stop"}],
        "usage": {"completion_tokens": 3},
    }))
    reply = make_client(make_settings, post, monkeypatch).complete("question")

    assert (reply.text, reply.finish_reason) == ("all of it", "stop")
    assert len(post.calls) == 1


# --- T16: data saved before G40 ---


def test_t16_an_old_request_still_opens(make_settings, published_rulebook):
    settings = make_settings()
    request_id = old_decision_session_request(settings)

    assert get_understand_view(settings, request_id).choices


def test_t16_an_old_session_cookie_without_new_words_still_works(signed_in):
    _, client = signed_in
    with client.session_transaction() as saved:
        assert set(saved) == {
            "lan_id", "name", "role", "v", "must_change", "token", "seen", "_permanent"
        }
    assert client.post(DASH).status_code == 200
