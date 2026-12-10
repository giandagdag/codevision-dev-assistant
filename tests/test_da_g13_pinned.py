"""Fix G13 Z2: pin behaviour that G13 must not break and that no older test pins.

Every test passes on the untouched source. The other named behaviours (G9, G10, G12, G5) are
already pinned by older tests; the mapping is in specs/fix-g-13-plan.md, "Notes".
"""

import pytest

from agents.da_rule_conflicts import (
    SUMMARY,
    RuleConflict,
    keep_real_conflicts,
    plain_conflicts,
    record_fingerprint,
)
from agents.da_understand_rules import open_conflicts
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_request_record_models import (
    AcceptanceCriterion,
    RequestRecord,
    UnderstandSession,
)


@pytest.fixture
def rulebook():
    return load_rulebook_file(SEED_RULEBOOK_FILE)


def _record(then="The text is shown", **changes) -> RequestRecord:
    criterion = AcceptanceCriterion(
        id="AC-1", kind="success", given="A user opens the page", when="They press go", then=then
    )
    base = {
        "request_id": "CVDA-2026-0001",
        "rulebook_version": 1,
        "acceptance_criteria": [criterion],
    }
    return RequestRecord(**(base | changes))


def _session(record, conflicts, state="ok") -> UnderstandSession:
    return UnderstandSession(
        request_id=record.request_id,
        record=record,
        rule_conflicts=conflicts,
        rule_check_state=state,
        rule_check_for=record_fingerprint(record),
    )


@pytest.mark.parametrize(
    "rule",
    ["CHARTER:out_of_scope:1", "LIB:requests", "ZONE:Destructive change (data or code)",
     "CONSISTENCY:outcome", "CV-PY-001"],
)  # fmt: skip
def test_every_kind_of_open_conflict_blocks_confirm_today(rule):
    """Z2: today any open conflict blocks Confirm. G13 L5 narrows this for Should fix/FYI rules
    only; CHARTER, LIB, ZONE and CONSISTENCY must keep blocking (and LOGIC joins them)."""
    record = _record()
    session = _session(record, [RuleConflict("AC-1", rule, "why", "fix")])

    assert [c.rule for c in open_conflicts(session)] == [rule]


def test_a_check_that_read_older_text_blocks_nothing():
    record = _record()
    session = _session(record, [RuleConflict("AC-1", "LIB:requests", "why", "")])
    changed = session.model_copy(update={"record": _record(then="Another text is shown")})

    assert open_conflicts(changed) == []


def test_a_failed_or_missing_check_lists_no_conflicts():
    record = _record()
    conflict = RuleConflict("AC-1", "LIB:requests", "why", "")

    assert open_conflicts(_session(record, [conflict], state="failed")) == []
    assert open_conflicts(_session(record, [conflict], state="not_run")) == []


def test_blocked_import_in_the_summary_text_is_refused_without_ai(rulebook):
    """G9-4 for the summary place (the older test covers a criterion and a decision)."""
    record = _record(objective="Send the result with the subprocess module")

    found = plain_conflicts(record, rulebook)

    assert [(c.criterion, c.rule) for c in found] == [(SUMMARY, "LIB:subprocess")]


def test_evidence_quote_ignores_case_and_punctuation(rulebook):
    """Reviewer round 2: the evidence check keeps the old compare when L1 changes `_norm` for
    numbers. A quote that differs only in case and punctuation still counts."""
    record = _record(then="The user types a password, to see the text")
    cite = RuleConflict(
        "AC-1", "CHARTER:out_of_scope:1", "why", "fix", evidence="TYPES A PASSWORD to see"
    )

    assert keep_real_conflicts([cite], record, rulebook) == [cite]
