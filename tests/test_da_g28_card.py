"""Fix G28 C1 (G28-1, G28-7, G28-8): the clash card at the review step and its two buttons.
The clash itself is built by hand (a record and an approach with the Username check decisions)
so each test says exactly what is different."""

from datetime import UTC, datetime

import pytest

from agents import da_approach_flow as flow
from db_table_functions.da_db import open_db
from pydantic_classes.da_approach_models import ApproachDecision
from pydantic_classes.da_request_record_models import AcceptanceCriterion
from tests.da_approach_play import at_review, discovery_confirmed_id, events_of

NEW = datetime(2026, 12, 20, tzinfo=UTC)
OLD = datetime(2026, 12, 1, tzinfo=UTC)
CLASH = (
    "DD-2 says every failure prints INVALID USERNAME, but AC-2 expects 'Username is too short.'."
)


def _decision(text):
    return ApproachDecision(
        question="What do failures print?", choice=text, decided_at=NEW, custom=False
    )


def _clash_world(monkeypatch, created_at=NEW, build=None):
    """Make the saved request read as the Username check one: AC-2 and DD-2 clash."""
    record_of, approach_of = flow.read_confirmed_record, flow.read_latest_approach
    criterion = AcceptanceCriterion(
        id="AC-2", kind="failure", given="a short name", when="it is checked",
        then="print 'Username is too short.'",
    )

    def record(conn, request_id, version):
        return record_of(conn, request_id, version).model_copy(
            update={"decisions": [], "acceptance_criteria": [criterion]}
        )

    def approach(conn, request_id):
        saved = approach_of(conn, request_id)
        decisions = [_decision("Use a regex"), _decision("Print INVALID USERNAME for all failures")]
        return saved.model_copy(update={"decisions": decisions, "created_at": created_at})

    monkeypatch.setattr(flow, "read_confirmed_record", record)
    monkeypatch.setattr(flow, "read_latest_approach", approach)
    monkeypatch.setattr(flow, "read_build_state", lambda conn, request_id: build)


@pytest.fixture
def review(make_settings, published_rulebook):
    settings = make_settings()
    request_id = discovery_confirmed_id(settings)
    return settings, request_id, at_review(settings, request_id)


def _labels(view):
    return [label for _key, label in view.buttons]


def test_a_clash_shows_both_buttons_and_the_sentence(review, monkeypatch):
    settings, request_id, _ = review
    _clash_world(monkeypatch)

    view = flow.get_approach_view(settings, request_id)

    assert _labels(view) == [
        "Accept approach", "Change the decision", "Change the criterion", "Get help"
    ]
    assert view.note == f"{CLASH} Accept approach stays blocked until they match."
    assert view.clash.criterion_id == "AC-2"
    assert view.can_change_criterion


def test_no_clash_no_card(review):
    settings, request_id, _ = review

    view = flow.get_approach_view(settings, request_id)

    assert _labels(view) == ["Accept approach", "Get help"]
    assert view.clash is None


def test_a_request_with_a_build_row_has_no_change_the_criterion_button(review, monkeypatch):
    settings, request_id, _ = review
    _clash_world(monkeypatch, build=object())

    view = flow.get_approach_view(settings, request_id)

    assert _labels(view) == ["Accept approach", "Change the decision", "Get help"]
    assert not view.can_change_criterion


def test_an_approach_saved_before_g23_has_no_card_and_no_button(review, monkeypatch):
    settings, request_id, _ = review
    _clash_world(monkeypatch, created_at=OLD)

    view = flow.get_approach_view(settings, request_id)

    assert _labels(view) == ["Accept approach", "Get help"]
    assert view.clash is None


@pytest.mark.parametrize(
    ("status", "offered"),
    [("APPROACH_PROPOSED", True), ("READY_TO_BUILD", True), ("BUILDING", False),
     ("READY_FOR_REVIEW", False)],
)
def test_the_button_is_only_for_approach_and_ready_to_build(review, monkeypatch, status, offered):
    settings, request_id, _ = review
    _clash_world(monkeypatch)
    view = flow.get_approach_view(settings, request_id)
    request = view.request.model_copy(update={"status": status})

    with open_db(settings.db_path) as conn:
        _clash, allowed = flow._clash_offer(conn, request, "review")

    assert allowed is offered


def test_a_clash_with_an_understand_decision_offers_only_change_the_decision(review, monkeypatch):
    settings, request_id, _ = review
    _clash_world(monkeypatch)
    approach_of = flow.read_latest_approach
    monkeypatch.setattr(
        flow, "read_latest_approach",
        lambda conn, rid: approach_of(conn, rid).model_copy(update={"decisions": []}),
    )
    record_of = flow.read_confirmed_record
    monkeypatch.setattr(
        flow, "read_confirmed_record",
        lambda conn, rid, v: record_of(conn, rid, v).model_copy(
            update={"decisions": [_decision("Print INVALID USERNAME for all failures")]}
        ),
    )

    view = flow.get_approach_view(settings, request_id)

    assert _labels(view) == ["Accept approach", "Change the decision", "Get help"]


def test_change_the_decision_opens_the_change_box(review, monkeypatch):
    settings, request_id, view = review
    _clash_world(monkeypatch)

    after = flow.request_change_decision(settings, request_id, view.revision)

    assert after.step == "change"
    assert after.text_prompt.startswith("What should change?")


def test_change_the_criterion_asks_first_and_cancel_goes_back_unchanged(review, monkeypatch):
    settings, request_id, view = review
    _clash_world(monkeypatch)

    asked = flow.ask_criterion_change(settings, request_id, view.revision)

    assert asked.step == "criterion_confirm"
    assert _labels(asked) == ["Go back to Understand", "Cancel"]
    assert (
        "This takes the request back to Understand so you can change AC-2. Your design answers "
        "are kept, except DD-2. The build plan will be made again."
    ) in [m.text for m in asked.messages]
    assert asked.request.status == "APPROACH_PROPOSED"

    back = flow.cancel_criterion_question(settings, request_id, asked.revision)

    assert back.step == "review"
    assert back.request.status == "APPROACH_PROPOSED"
    assert events_of(settings, request_id, "criterion_change_started") == []


def test_the_engine_refuses_the_button_when_it_is_not_offered(review, monkeypatch):
    settings, request_id, view = review
    _clash_world(monkeypatch, build=object())

    with pytest.raises(flow.ApproachError, match="only possible before the first build"):
        flow.ask_criterion_change(settings, request_id, view.revision)
