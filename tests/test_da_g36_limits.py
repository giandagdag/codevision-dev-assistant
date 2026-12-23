"""Fix G36 Part A: the lists hold 20 items (T1, G36-1), and the prompts say the same number."""

import pytest
from pydantic import ValidationError

from agents.da_tester_agent import build_plan_prompt
from agents.da_understand_agent import build_prompt
from agents.da_understand_rules import with_gap_criterion
from pydantic_classes.da_request_record_models import (
    LIST_FIELDS,
    LIST_LENGTH_LIMIT,
    RequestRecord,
)
from pydantic_classes.da_rule_conflict_models import Gap
from tests.da_approach_samples import sample_record


def criteria(count: int) -> list[dict]:
    return [
        {"id": f"AC-{n}", "kind": "success", "given": f"case {n}", "when": "it runs",
         "then": f"it prints line {n}"}
        for n in range(1, count + 1)
    ]  # fmt: skip


def make_record(**changes) -> RequestRecord:
    return RequestRecord(**({"request_id": "CVDA-2026-0001", "rulebook_version": 1} | changes))


def test_t1_twenty_criteria_load_and_twenty_one_are_refused():
    assert len(make_record(acceptance_criteria=criteria(20)).acceptance_criteria) == 20
    with pytest.raises(ValidationError):
        make_record(acceptance_criteria=criteria(21))


@pytest.mark.parametrize("name", LIST_FIELDS)
def test_t1_twenty_list_items_load_and_twenty_one_are_refused(name):
    assert len(getattr(make_record(**{name: ["one item"] * 20}), name)) == 20
    with pytest.raises(ValidationError):
        make_record(**{name: ["one item"] * 21})


def test_g36_1_the_twentieth_criterion_is_saved():
    gap = Gap("empty file", "What then?", "Given an empty file, when it runs, then it prints EMPTY")

    record = with_gap_criterion(make_record(acceptance_criteria=criteria(19)), gap)

    assert record.acceptance_criteria[-1].id == "AC-20"
    assert RequestRecord.model_validate(record.model_dump()) == record  # it loads again


def test_t1_the_understand_prompt_shows_the_limit_in_both_places(seed_rulebook):
    prompt = build_prompt("A question", "An answer", make_record(), seed_rulebook.charter, 1)

    assert f"up to {LIST_LENGTH_LIMIT} items of up to 300 characters" in prompt
    assert f"Up to {LIST_LENGTH_LIMIT} criteria." in prompt
    assert "list_limit" not in prompt


def test_a4_the_test_plan_prompt_asks_for_every_criterion_once_first():
    prompt = " ".join(build_plan_prompt(sample_record(), []).split())

    assert "Cover every criterion once first." in prompt
    assert "Add second and third cases only while the total stays within 30." in prompt
