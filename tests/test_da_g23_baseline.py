"""Fix G23 step 1 (Z2): characterisation tests. They pass on the code as it was before G23 and pin
what Parts 1 to 4 must not change by accident."""

from pathlib import Path

from agents.da_rule_conflicts import plain_conflicts
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from layouts.da_developer_assistant_page import CODE_BANNER, CODE_WRITTEN_BANNER
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord

SRC = Path(__file__).resolve().parents[1] / "src"


def _outcome(*criteria):
    record = RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, acceptance_criteria=list(criteria)
    )
    rulebook = load_rulebook_file(SEED_RULEBOOK_FILE)
    return [c for c in plain_conflicts(record, rulebook) if c.rule == "CONSISTENCY:outcome"]


def test_u3_cause_same_given_different_when_is_not_compared():
    """U3: AC-12 reads 18.0 and AC-1 reads 18 (same Given after G13 L1), but a different When is a
    different case, so the pair is skipped. This is why the compare stayed quiet."""
    first = AcceptanceCriterion(
        id="AC-1", kind="success", given="The age is 18", when="the form is sent", then="It passes"
    )
    second = AcceptanceCriterion(
        id="AC-12", kind="success", given="The age is 18.0", when="the loan is checked",
        then="It is refused",
    )  # fmt: skip

    assert _outcome(first, second) == []


def test_u3_same_given_and_when_is_still_a_conflict():
    first = AcceptanceCriterion(
        id="AC-1", kind="success", given="The age is 18", when="it is checked", then="It passes"
    )
    second = AcceptanceCriterion(
        id="AC-12", kind="success", given="The age is 18.0", when="it is checked",
        then="It is refused",
    )  # fmt: skip

    assert [c.criterion for c in _outcome(first, second)] == ["AC-12"]


def test_the_two_code_banners_keep_their_words():
    assert CODE_BANNER == "No code is written yet"
    assert CODE_WRITTEN_BANNER == "Code is written to your folder"


def test_the_rule_check_prompt_keeps_its_logic_line():
    prompt = (SRC / "data" / "da_rule_check_prompt.md").read_text(encoding="utf-8")

    assert 'Use "rule": "LOGIC" when an expected result is wrong' in prompt


def test_the_refine_revise_failure_line_keeps_its_words():
    source = (SRC / "agents" / "da_refine_lanes.py").read_text(encoding="utf-8")

    assert "I could not work out the change." in source
    assert "Say it again, or cancel." in source
