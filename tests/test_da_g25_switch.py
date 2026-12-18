"""Fix G25 A2: Switch works on a decision (DD-n), also when the plain swap finds nothing (G25-2)."""

import json
from datetime import UTC, datetime

import pytest

from agents.da_advice_reword import new_wording
from agents.da_llm_client import LLMReply
from agents.da_understand_rules import with_wording
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import Decision, RequestRecord
from pydantic_classes.da_rule_conflict_models import RuleConflict

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=UTC)


class NoWordingClient:
    """The fake script: a readable reply with an empty wording."""

    def complete(self, prompt, system=None):
        return LLMReply(text=json.dumps({"wording": ""}), provider="fake", model="fake")


def _record(choice: str) -> RequestRecord:
    decision = Decision(question="Limit?", choice=choice, decided_at=datetime.now(UTC))
    return RequestRecord(request_id="CVDA-2026-0025", rulebook_version=1, decisions=[decision])


ITEM = AdviceItem(about="DD-1", asked="hardcoded limit", suggest="configurable limit", rule="none")


def test_g25_2_a_decision_that_does_not_hold_the_asked_phrase_still_switches(make_settings):
    record = _record("Use a fixed 10 MB limit")

    wording = new_wording(make_settings(), record, ITEM, NoWordingClient())

    assert wording.startswith("configurable limit")
    assert "10 MB" in wording  # the detail is kept
    new, _ = with_wording(record, RuleConflict("DD-1", "", "", wording))  # what both paths do next
    assert new.decisions[0].choice == wording


def test_a_decision_that_holds_the_phrase_is_swapped_in_place(make_settings):
    wording = new_wording(make_settings(), _record("A hardcoded limit"), ITEM, NoWordingClient())

    assert wording == "A configurable limit"


def _dd_advised(settings):
    """A request whose open advice is about DD-1 (a decision), as the advisor would leave it."""
    from agents.da_understand_advice import advice_fingerprint
    from db_table_functions.da_db import open_db
    from db_table_functions.db_tbl_da_understand import read_session, save_session
    from tests.test_da_advice_buttons import _advised
    from tests.test_da_understand_advice import rid

    after = _advised(settings)
    with open_db(settings.db_path) as conn:
        session = read_session(conn, rid(after))
        decision = Decision(question="Limit?", choice="Use a fixed 10 MB limit", decided_at=NOW)
        session.record = session.record.model_copy(update={"decisions": [decision]})
        session.advice_open = [ITEM]
        session.advice_for = advice_fingerprint(session.record)
        save_session(conn, session, session.revision, NOW)
        return session.request_id, session.revision + 1


def _check(done, client):
    assert done.record.decisions[0].choice.startswith("configurable limit")
    assert "10 MB" in done.record.decisions[0].choice
    assert done.record.advice_notes[-1].startswith("AV-") and "switched hardcoded limit" in (
        done.record.advice_notes[-1]
    )
    assert client.other_calls == 1  # the rule check ran again


@pytest.mark.usefixtures("published_rulebook")
def test_g25_2_popup_path_switches_dd_1_records_av_and_rechecks(make_settings):
    from agents.da_understand_answers import popup_next
    from tests.test_da_advice_buttons import RewordClient

    settings = make_settings()
    request_id, revision = _dd_advised(settings)
    client = RewordClient(wording="")

    done = popup_next(settings, request_id, "", "", revision, client=client)

    _check(done, client)


@pytest.mark.usefixtures("published_rulebook")
def test_g25_2_chat_path_switches_dd_1_records_av_and_rechecks(make_settings):
    from agents import da_understand_flow as flow
    from tests.test_da_advice_buttons import RewordClient

    settings = make_settings()
    request_id, revision = _dd_advised(settings)
    client = RewordClient(wording="")

    done = flow.choose_option(
        settings, request_id, "Switch to configurable limit", revision, client=client
    )

    _check(done, client)
