"""Fix G10 step 2: the purpose question is asked when nothing says who reads the output (P2)."""

import copy

import pytest

from agents.da_purpose import PURPOSE_CHOICES, PURPOSE_QUESTION
from agents.da_understand_flow import UnderstandError, choose_option, submit_answer
from db_table_functions.db_tbl_da_audit import list_audit_events
from tests.da_stub_client import StubClient, stub_reply
from tests.test_da_understand_form import FILLED, create, rid, submit

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _updates(**changes):
    updates = copy.deepcopy(FILLED["updates"]) | changes
    if changes.get("output_consumer") is None:
        updates.pop("output_consumer", None)
    return updates


def _view(settings, **changes):
    client = StubClient(stub_reply(_updates(**changes), []))
    return submit(settings, create(settings), client=client)


def test_g10_8_question_is_asked_and_blocks_confirm(settings):
    view = _view(settings)  # outputs set, no reader named
    assert view.input_mode == "choices"
    assert PURPOSE_QUESTION in view.prompt
    assert [c for c in view.choices if c in PURPOSE_CHOICES] == list(PURPOSE_CHOICES)
    assert view.request.status == "DECISION_REQUIRED"  # Confirm is not offered


def test_answer_sets_the_field_and_unblocks(settings):
    view = _view(settings)
    view = choose_option(settings, rid(view), "Another program", view.revision, client=StubClient(
        stub_reply({}, [])
    ))
    assert view.record.output_consumer == "program"
    assert PURPOSE_QUESTION not in view.prompt
    assert view.request.status != "DECISION_REQUIRED"


def test_a_typed_answer_is_refused(settings):
    view = _view(settings)
    with pytest.raises(UnderstandError):
        submit_answer(settings, rid(view), "whatever", view.revision)


def test_clear_text_fills_it_without_a_question(settings):
    view = _view(settings, objective="Write the rates to feed into the limits program")
    assert view.record.output_consumer == "program"
    assert PURPOSE_QUESTION not in view.prompt
    events = [e.event_type for e in list_audit_events(settings.db_path, rid(view))]
    assert "decision_asked" not in events


def test_ai_proposal_is_used_and_a_bad_one_is_not(settings):
    assert _view(settings, output_consumer="person").record.output_consumer == "person"
    bad = _view(settings, output_consumer="robot")
    assert bad.record.output_consumer == ""
    assert PURPOSE_QUESTION in bad.prompt


def test_a_request_with_no_output_asks_nothing(settings):
    view = _view(
        settings,
        outputs="",
        objective="Check that a rate is in range",
        expected_behaviour="The check says yes or no",
        functional_flow=["Read the rate", "Compare it"],
    )
    assert PURPOSE_QUESTION not in view.prompt
