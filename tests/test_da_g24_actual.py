"""Fix G24 V1 (G24-1, G24-2): the After of "My edit is right" comes from the recorded Actual."""

from types import SimpleNamespace

import pytest

from agents import da_refine_actual as actual
from agents import da_refine_lanes as lanes
from agents.da_refine_actual import after_from_actual
from db_table_functions.da_db import open_db
from pydantic_classes.da_refine_models import CriterionOp
from tests.da_build_play import chat
from tests.da_refine_play import lane_reply, rev, written_request
from tests.da_stub_client import StubClient

pytestmark = pytest.mark.usefixtures("published_rulebook")

NEW_THEN = "print 'REJECTED INPUT' now"  # long enough to pass the "not vague" check


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    request_id, _ = written_request(settings)
    lanes.suggest(
        settings, request_id, "Reject it", rev(settings, request_id),
        StubClient(lane_reply("requirement")),
    )  # fmt: skip
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    with open_db(settings.db_path) as conn:
        conn.execute(
            "UPDATE da_refine_state SET state = json_set(state, '$.pending_source', 'failed_check')"
        )
        conn.commit()
    return request_id


def test_the_expected_value_in_the_then_is_replaced_by_the_actual():
    then = "print 'INVALID INPUT' for 18.5"

    assert after_from_actual(then, "'INVALID INPUT'", '"REJECTED"') == "print 'REJECTED' for 18.5"
    assert after_from_actual(then, "'NOT THERE'", "'x'") is None
    assert after_from_actual(then, "''", "'x'") is None


def test_g24_1_a_plain_after_is_used_and_the_ai_is_not_called(settings, request_id, monkeypatch):
    op = CriterionOp(op="change", id="AC-1", then=NEW_THEN)
    monkeypatch.setattr(lanes, "plain_after_ops", lambda conn, rid, record: ([op], []))
    client = StubClient()

    state = lanes.revise(settings, request_id, rev(settings, request_id), client=client)

    assert client.prompts == []
    assert state.step == "req_checkpoint"
    assert {c.id: c.then for c in state.pending_record.acceptance_criteria}["AC-1"] == NEW_THEN


def test_g24_2_the_chat_line_is_fixed_text_with_no_rule_words(settings, request_id, monkeypatch):
    op = CriterionOp(op="change", id="AC-1", then=NEW_THEN)
    monkeypatch.setattr(lanes, "plain_after_ops", lambda conn, rid, record: ([op], []))

    lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient())

    said = chat(settings, request_id, "assistant")
    assert any(
        line.startswith("Your edit changes what AC-1 expects: before '")
        and line.endswith(f"after '{NEW_THEN}'.")
        for line in said
    )
    assert not [line for line in said if "CV-" in line or "rulebook" in line.lower()]


def test_g24_1_no_readable_actual_asks_him_to_type_it_and_no_ai_writes_it(
    settings, request_id, monkeypatch
):
    monkeypatch.setattr(lanes, "plain_after_ops", lambda conn, rid, record: ([], ["AC-1"]))
    client = StubClient()

    state = lanes.revise(settings, request_id, rev(settings, request_id), client=client)

    assert client.prompts == [] and state.step == "req_revise" and state.pending_record is None
    assert chat(settings, request_id, "assistant")[-1] == (
        "I could not read the actual result for AC-1. Type the new result, "
        "for example: Change AC-1 to: <the new result>."
    )


def test_g24_1_free_words_after_an_unread_actual_do_not_call_the_ai_or_loop_silently(
    settings, request_id, monkeypatch
):
    monkeypatch.setattr(lanes, "plain_after_ops", lambda conn, rid, record: ([], ["AC-1"]))
    client = StubClient()
    lanes.revise(settings, request_id, rev(settings, request_id), client=client)

    lanes.revise(
        settings,
        request_id,
        rev(settings, request_id),
        correction="It should print NO",
        client=client,
    )

    assert client.prompts == []
    assert "Change AC-1 to:" in chat(settings, request_id, "assistant")[-1]  # the format is named


def _evidence(expected, actual, match=False, cut=False):
    return SimpleNamespace(expected=expected, actual=actual, match=match, cut=cut)


def _plain_ops(monkeypatch, evidence, then="print 'INVALID INPUT'", items=("AC-1",)):
    """plain_after_ops itself, run on stored-shape data (the DB reads are replaced)."""
    failures = [SimpleNamespace(test_id=f"T-{i}", criterion_id=c) for i, c in enumerate(items, 1)]
    rounds = [SimpleNamespace(failure_report=SimpleNamespace(items=failures))]
    monkeypatch.setattr(
        actual, "read_build_state", lambda conn, rid: SimpleNamespace(build_number=1)
    )
    monkeypatch.setattr(actual, "read_rounds", lambda conn, rid, number: rounds)
    monkeypatch.setattr(actual, "latest_evidence", lambda rounds: evidence)
    record = SimpleNamespace(acceptance_criteria=[SimpleNamespace(id=c, then=then) for c in items])
    return actual.plain_after_ops(None, "CVDA-2026-0001", record)


def test_g24_1_the_real_actual_gives_the_after(monkeypatch):
    ops, unread = _plain_ops(monkeypatch, {"T-1": [_evidence("'INVALID INPUT'", "'REJECTED'")]})

    assert unread == [] and [(o.id, o.then) for o in ops] == [("AC-1", "print 'REJECTED'")]


def test_g24_1_cut_several_or_missing_evidence_is_unread(monkeypatch):
    cut = {"T-1": [_evidence("'INVALID INPUT'", "'REJ", cut=True)]}
    several = {"T-1": [_evidence("'INVALID INPUT'", "'A'"), _evidence("'INVALID INPUT'", "'B'")]}

    assert _plain_ops(monkeypatch, cut) == ([], ["AC-1"])
    assert _plain_ops(monkeypatch, several) == ([], ["AC-1"])
    assert _plain_ops(monkeypatch, {}) == ([], ["AC-1"])


def test_g24_2_after_my_edit_is_right_the_lane_reason_is_not_in_the_chat(settings):
    request_id, _ = written_request(settings)
    reply = lane_reply("requirement")
    reply["reason"] = "This conflicts with the rulebook's constraint CV-PY-001."

    lanes.suggest(
        settings, request_id, "My edit is intended.", rev(settings, request_id),
        StubClient(reply), source="failed_check",
    )  # fmt: skip

    said = chat(settings, request_id, "assistant")
    assert not [line for line in said if "CV-" in line or "rulebook" in line.lower()]
