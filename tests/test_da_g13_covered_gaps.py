"""G13 P7-3 (P7-d): a gap a Given value or an out-of-scope line already covers is not asked."""

import pytest

from agents.da_rule_conflicts import Gap, keep_real_gaps
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord

BIG = Gap("very large number", "What if the input is a very large number?", "Given x, when y, then z")  # noqa: E501
AGE = Gap("maximum age limit", "Is there a maximum age limit?", "Given a, when b, then c")


@pytest.fixture
def rulebook():
    return load_rulebook_file(SEED_RULEBOOK_FILE)


def _record(given="input age is 200", **changes) -> RequestRecord:
    criterion = AcceptanceCriterion(
        id="AC-10", kind="failure", given=given, when="it runs", then="it prints 'ELIGIBLE'"
    )
    base = {"request_id": "CVDA-2026-0001", "rulebook_version": 1,
            "acceptance_criteria": [criterion]}  # fmt: skip
    return RequestRecord(**(base | changes))


def test_a_given_with_a_big_number_covers_a_very_large_number_gap(rulebook):
    assert keep_real_gaps([BIG], _record(), rulebook) == []


def test_a_given_with_a_small_number_does_not_cover_it(rulebook):
    assert [g.case for g in keep_real_gaps([BIG], _record("input age is 20"), rulebook)] == [
        "very large number"
    ]


def test_an_out_of_scope_line_covers_the_age_limit_gap(rulebook):
    line = "ages significantly higher than typical limits"
    record = _record("input age is 20", out_of_scope=[line])

    assert keep_real_gaps([AGE], record, rulebook) == []


def test_a_gap_about_something_else_is_kept(rulebook):
    other = Gap("empty file", "What about an empty file?", "Given a file, when run, then 'E'")

    assert [g.case for g in keep_real_gaps([other], _record(), rulebook)] == ["empty file"]
