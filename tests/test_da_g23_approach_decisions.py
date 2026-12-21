"""Fix G23 U5 (G23-6): a design decision must agree with the accepted criteria.
Gian chose Option B on #164: the criterion is changed in Understand, no v2 number."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from agents import da_approach_flow as flow
from agents.da_approach_checks import decision_conflicts
from db_table_functions.db_tbl_da_approach import ApproachError
from pydantic_classes.da_approach_models import ApproachDecision
from pydantic_classes.da_request_record_models import AcceptanceCriterion, Decision, RequestRecord
from tests.da_approach_play import at_review, discovery_confirmed_id

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def _record(**changes):
    criterion = AcceptanceCriterion(
        id="AC-2", kind="failure", given="a short name", when="it is checked",
        then="print 'Username is too short.'",
    )
    return RequestRecord.model_construct(
        **{"request_id": "CVDA-2026-0001", "decisions": [], "acceptance_criteria": [criterion],
           **changes}
    )


def _decision(text, cls=Decision):
    fields = {"question": "What do failures print?", "choice": text, "decided_at": NOW}
    return cls(**fields, **({"custom": False} if cls is ApproachDecision else {}))


NEW = datetime(2026, 12, 20, tzinfo=UTC)  # saved after G23 went live
OLD = datetime(2026, 12, 1, tzinfo=UTC)  # saved before G23 went live


def _approach(created_at=NEW, decisions=()):
    return type("A", (), {"decisions": list(decisions), "created_at": created_at})


def test_decision_for_all_failures_clashes_with_a_criterion_result():
    record = _record(decisions=[_decision("Print INVALID USERNAME for all failures")])

    assert decision_conflicts(record, _approach()) == [
        "Understand decision 1 says every failure prints INVALID USERNAME, but AC-2 expects "
        "'Username is too short.'."
    ]


def test_approach_decisions_are_read_too_and_numbered_from_dd_1_like_every_other_screen():
    chosen = _decision("Always print 'BAD NAME'", ApproachDecision)
    approach = _approach(decisions=[chosen])
    record = _record(decisions=[_decision("Use a regex")])

    found = decision_conflicts(record, approach)

    assert len(found) == 1
    assert found[0].startswith("DD-1 says every failure prints BAD NAME")


@pytest.mark.parametrize(
    "text", ["Print INVALID USERNAME", "Print 'Username is too short.' for all failures"]
)
def test_no_clash_without_a_cover_all_phrase_or_when_the_result_matches(text):
    assert decision_conflicts(_record(decisions=[_decision(text)]), _approach()) == []


@pytest.mark.parametrize("created_at", [OLD, None])
def test_an_old_request_or_one_without_a_saved_date_is_not_checked(created_at):
    """Approved by Gian on #175 (Option B): no marker, or a marker before G23, means skip."""
    record = _record(decisions=[_decision("Print XYZ for all failures")])

    assert decision_conflicts(record, _approach(created_at)) == []
    assert decision_conflicts(record, None) == []


def test_an_old_request_can_accept_approach(make_settings, published_rulebook, monkeypatch):
    settings = make_settings()
    request_id = discovery_confirmed_id(settings)
    view = at_review(settings, request_id)
    original = flow._snapshot
    clashing = _record(decisions=[_decision("Print XYZ for all failures")])

    def old(*a):
        snap = original(*a)
        saved = snap.approach.model_copy(update={"created_at": OLD})
        return replace(snap, record=clashing, approach=saved)

    monkeypatch.setattr(flow, "_snapshot", old)

    flow.accept_approach(settings, request_id, view.revision)  # no ApproachError


def test_accept_approach_is_blocked_by_a_clash(make_settings, published_rulebook, monkeypatch):
    settings = make_settings()
    request_id = discovery_confirmed_id(settings)
    view = at_review(settings, request_id)
    original = flow._snapshot
    clashing = _record(decisions=[_decision("Print XYZ for all failures")])

    def new(*a):
        snap = original(*a)
        saved = snap.approach.model_copy(update={"created_at": NEW})
        return replace(snap, record=clashing, approach=saved)

    monkeypatch.setattr(flow, "_snapshot", new)

    with pytest.raises(ApproachError, match="Accept approach stays blocked"):
        flow.accept_approach(settings, request_id, view.revision)


def test_the_proposal_text_names_the_clash_before_accept_is_pressed():
    plan = type("P", (), {"files": [], "summary": "S.", "design_choices": []})
    version = type(
        "V", (), {"decisions": [], "approach_version": 1, "plan": plan, "created_at": NEW}
    )
    record = _record(decisions=[_decision("Print XYZ for all failures")])

    assert "Accept approach stays blocked until they match." in flow._proposal_text(version, record)
    assert "blocked" not in flow._proposal_text(version, _record())
