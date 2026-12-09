"""G13 K3 (Gian's answer on #134): after a build stops on a package that is not installed, the
existing popup asks. The installed alternative comes from the design-advice check, never made up;
with none, only "Ask to install" and "I need help" show. The build waits while one is open."""

from datetime import UTC, datetime

import pytest

from agents import da_escalation_routing as routing
from agents import da_package_actions as actions
from agents.da_build_flow import BuildError, _require_no_package_question
from agents.da_package_question import alternative_for, ask_about_package
from agents.da_question_popup import popup_questions
from agents.da_understand_answers import popup_next
from callbacks.screen_callbacks import da_question_popup_callbacks as popup_callbacks
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_requests import get_rulebook_for_request
from db_table_functions.db_tbl_da_understand import read_messages, read_session, save_session
from pydantic_classes.da_advice_models import AdviceItem
from tests.da_old_shapes import confirmed_id

pytestmark = pytest.mark.usefixtures("published_rulebook")
NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)
USE_JSON = "Use an installed alternative: json"
ASK = "Ask to install yaml2 on the server"


def _advice(settings, request_id, asked, suggest):
    with open_db(settings.db_path) as conn:
        session = read_session(conn, request_id)
        item = AdviceItem(about="SUMMARY", asked=asked, suggest=suggest)
        session.advice_open = [item]
        save_session(conn, session, session.revision, NOW)


def _session(settings, request_id):
    with open_db(settings.db_path) as conn:
        return read_session(conn, request_id)


def _labels(settings, request_id):
    return [o.label for o in popup_questions(_session(settings, request_id))[0].options]


def _answer(settings, request_id, option, text=""):
    session = _session(settings, request_id)
    key = popup_questions(session)[0].key
    popup_next(settings, request_id, option, text, session.revision, now=NOW, key=key)


def test_advice_alternative_is_offered_first_and_recommended(make_settings):  # G13-16
    settings = make_settings()
    request_id = confirmed_id(settings)
    _advice(settings, request_id, "yaml2", "json")

    assert ask_about_package(settings, request_id, "yaml2", NOW)

    question = popup_questions(_session(settings, request_id))[0]
    assert [o.label for o in question.options] == [USE_JSON, ASK, "I need help"]
    assert question.options[0].recommended


def test_no_alternative_named_hides_that_option(make_settings):
    settings = make_settings()
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)
    assert _labels(settings, request_id) == [ASK, "I need help"]


def test_an_alternative_that_is_not_installed_is_never_offered(make_settings):
    settings = make_settings()
    request_id = confirmed_id(settings)
    _advice(settings, request_id, "yaml2", "totally_not_installed")
    policy = get_rulebook_for_request(settings.db_path, request_id).rulebook.policy
    assert alternative_for(_session(settings, request_id), "yaml2", policy) == ""


def test_asking_twice_keeps_one_question(make_settings):
    settings = make_settings()
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)
    ask_about_package(settings, request_id, "YAML2", NOW)
    assert len(_session(settings, request_id).package_issues) == 1


def test_the_build_waits_while_the_question_is_open(make_settings):  # G13-16
    settings = make_settings()
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)
    with open_db(settings.db_path) as conn, pytest.raises(BuildError, match="package question"):
        _require_no_package_question(conn, request_id)


def test_choosing_the_alternative_writes_a_note_and_frees_the_build(make_settings):
    settings = make_settings()
    request_id = confirmed_id(settings)
    _advice(settings, request_id, "yaml2", "json")
    ask_about_package(settings, request_id, "yaml2", NOW)

    _answer(settings, request_id, USE_JSON)

    session = _session(settings, request_id)
    assert session.package_issues == []
    note = "Use json instead of yaml2: yaml2 is not installed on the server."
    assert session.package_choices == [note]
    with open_db(settings.db_path) as conn:
        _require_no_package_question(conn, request_id)  # no longer refused
        assert any("Use json instead of yaml2" in m.text for m in read_messages(conn, request_id))


def test_ask_to_install_opens_one_admin_item(make_settings):
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)

    _answer(settings, request_id, ASK, "The export needs to read YAML files.")

    with open_db(settings.db_path) as conn:
        row = read_open_escalation(conn, request_id)
    assert row.triggers == ["package_install"] and row.package_asks[0].rule == "LIB:yaml2"
    assert _session(settings, request_id).package_issues == []


def test_admin_installed_at_build_stage_does_not_reopen_the_understand_check(
    make_settings, monkeypatch
):
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)
    _answer(settings, request_id, ASK, "The export needs to read YAML files.")
    with open_db(settings.db_path) as conn:
        row = read_open_escalation(conn, request_id)
    monkeypatch.setattr(actions, "check_again", lambda _settings: None)
    monkeypatch.setattr(actions, "allowed", lambda _name, _policy: True)

    actions.installed_check_again(settings, row.escalation_id, row.revision, "boss-01", "done")

    assert _session(settings, request_id).step == "done"  # not sent back to the checkpoint


def test_not_allowed_by_the_admin_brings_the_question_back(make_settings):  # K4
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)
    _answer(settings, request_id, ASK, "The export needs to read YAML files.")
    with open_db(settings.db_path) as conn:
        row = read_open_escalation(conn, request_id)

    line = actions.package_not_allowed(
        settings, row.escalation_id, row.revision, "boss-01", "Not on this server."
    )

    assert line == "Refused: yaml2"
    assert [i.name for i in _session(settings, request_id).package_issues] == ["yaml2"]


def test_the_popup_answer_uses_the_conversations_revision_not_the_pages(make_settings):
    settings = make_settings()
    request_id = confirmed_id(settings)
    _advice(settings, request_id, "yaml2", "json")
    ask_about_package(settings, request_id, "yaml2", NOW)
    state = {"request_id": request_id, "revision": 999}  # the build screen's own revision

    result = popup_callbacks._perform_popup(settings, "da-question-next", USE_JSON, "", state, 0)

    assert result == (1, "", "")  # redrawn, no error line
    assert _session(settings, request_id).package_issues == []


def test_need_help_keeps_the_question_open(make_settings):
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    ask_about_package(settings, request_id, "yaml2", NOW)

    _answer(settings, request_id, "I need help", "Not sure which package to use.")

    assert [i.name for i in _session(settings, request_id).package_issues] == ["yaml2"]


def test_a_request_with_no_session_just_returns_false(make_settings):
    assert ask_about_package(make_settings(), "CVDA-2026-0999", "yaml2", NOW) is False
