"""Fix G10 step 6: keep only real advice; plain code backs the rules (A4, A5, G10-1,2,3,9,10)."""

import pytest

from agents import da_advisor_rules as rules
from agents.da_advisor_checks import how_matches
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord
from pydantic_classes.da_rulebook_models import AdviceRule


def _record(then: str, consumer: str) -> RequestRecord:
    criterion = AcceptanceCriterion(
        id="AC-2", kind="success", given="A report exists", when="The tool runs", then=then
    )
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, output_consumer=consumer,
        acceptance_criteria=[criterion],
    )  # fmt: skip


def _ai(**values) -> AdviceItem:
    base = {"about": "AC-2", "asked": "markdown", "suggest": "json", "rule": "none"}
    return AdviceItem(**(base | values))


def _backed(then, consumer, rulebook):
    record = _record(then, consumer)
    return rules.rule_backed_advice(record, rulebook, how_matches(record))


def test_g10_1_ai_search_reader_with_markdown_gets_no_advice(seed_rulebook):
    assert _backed("It writes the report as markdown", "ai_search", seed_rulebook) == []


def test_g10_2_program_reader_with_markdown_is_backed_without_the_ai(seed_rulebook):
    advice = _backed("It writes the report as markdown", "program", seed_rulebook)

    assert [(a.about, a.asked, a.suggest, a.rule, a.consumer) for a in advice] == [
        ("AC-2", "markdown", "json", "ADV-1", "program")
    ]
    assert advice[0].why and advice[0].trade_off


def test_md_is_markdown_and_csv_is_an_allowed_answer(seed_rulebook):
    assert _backed("It writes the report as csv", "program", seed_rulebook) == []
    assert _backed("It writes the report as md", "ai_search", seed_rulebook) == []
    assert _backed("It writes the report as md", "mixed", seed_rulebook)[0].rule == "ADV-3"


def test_no_reader_known_or_no_how_gives_no_backed_advice(seed_rulebook):
    assert _backed("It writes the report as markdown", "", seed_rulebook) == []
    assert _backed("It writes the report", "program", seed_rulebook) == []


def test_a_hand_written_rule_in_the_fixed_form_backs_itself(seed_rulebook):
    rule = AdviceRule(
        rule_id="ADV-6", when="output read by person and xml is asked", suggest="html",
        why="People open html.", trade_off="Bigger files.", source="admin",
    )  # fmt: skip
    book = seed_rulebook.model_copy(update={"design_advice": [rule]})

    advice = _backed("It writes the report as xml", "person", book)

    assert [(a.rule, a.suggest) for a in advice] == [("ADV-6", "html")]


def test_a_free_text_rule_is_not_plain_backed(seed_rulebook):
    adv4 = next(r for r in seed_rulebook.design_advice if r.rule_id == "ADV-4")

    assert rules.parse_when(adv4) is None
    assert _backed("It reads the Excel file by hand", "person", seed_rulebook) == []


@pytest.mark.parametrize(
    ("item", "kind"),
    [
        (_ai(about="AC-9"), "unknown place"),
        (_ai(suggest="MarkDown"), "no change"),
        (_ai(suggest="requests", asked="csv"), "refused library"),
        (_ai(suggest="the lxml library", asked="csv"), "refused library"),
        (_ai(rule="ADV-99"), "unknown rule"),
        (_ai(rule="CV-PY-001"), "unknown rule"),
    ],
)
def test_g10_9_untrue_advice_is_dropped(seed_rulebook, caplog, item, kind):
    record = _record("It writes the report as markdown", "")

    kept = rules.keep_real_advice([item], record, seed_rulebook, how_matches(record))

    assert kept == []
    assert kind in caplog.text
    assert "markdown" not in caplog.text.replace("kind", "")  # count and kind only


def test_g10_3_advice_that_contradicts_a_matching_rule_is_dropped(seed_rulebook):
    record = _record("It writes the report as markdown", "program")
    matches = how_matches(record)

    kept = rules.keep_real_advice(
        [_ai(suggest="yaml"), _ai(suggest="csv"), _ai(suggest="json", rule="adv-1")],
        record, seed_rulebook, matches,
    )  # fmt: skip

    assert [(a.suggest, a.rule) for a in kept] == [("csv", "none"), ("json", "ADV-1")]


def test_an_approved_library_may_be_suggested(seed_rulebook):
    record = _record("It reads the Excel file", "")

    kept = rules.keep_real_advice(
        [_ai(about="AC-2", asked="excel", suggest="the openpyxl library")],
        record, seed_rulebook, how_matches(record),
    )  # fmt: skip

    assert len(kept) == 1


def test_g10_10_final_advice_puts_rule_advice_first_and_keeps_two_of_the_ai(seed_rulebook):
    record = _record("It writes the report as markdown with sqlite and regex", "program")
    ai = [
        _ai(suggest="json", rule="ADV-1"),  # same point as the rule: not repeated
        _ai(asked="sqlite", suggest="a flat file"),
        _ai(asked="regex", suggest="string methods"),
        _ai(asked="markdown", suggest="csv"),
    ]

    final = rules.final_advice(ai, record, seed_rulebook, how_matches(record))

    assert [(a.rule, a.asked) for a in final] == [("ADV-1", "markdown"), ("none", "sqlite")]


def test_the_excel_input_gets_no_output_advice(seed_rulebook):
    # The director's sentence: Excel is what is read; only markdown is the output.
    text = "An Excel ingestion module that creates markdown"

    assert _backed(text, "ai_search", seed_rulebook) == []
    assert [(a.asked, a.rule) for a in _backed(text, "program", seed_rulebook)] == [
        ("markdown", "ADV-1")
    ]
