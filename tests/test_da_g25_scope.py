"""Fix G25 A1: design advice never goes against the request's out-of-scope list (G25-1)."""

from datetime import UTC, datetime

from agents import da_advisor_agent as agent
from agents import da_advisor_rules as rules
from agents.da_advisor_checks import how_matches
from agents.da_understand_advice import advice_line
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import Decision, RequestRecord

OUT = "Configuration of the 10 MB limit."


def _record(out_of_scope: list[str]) -> RequestRecord:
    return RequestRecord(
        request_id="CVDA-2026-0025", rulebook_version=1, out_of_scope=out_of_scope,
        decisions=[
            Decision(question="Limit?", choice="hardcoded limit", decided_at=datetime.now(UTC))
        ],
    )  # fmt: skip


def _item(suggest: str) -> AdviceItem:
    return AdviceItem(about="DD-1", asked="hardcoded limit", suggest=suggest, rule="none")


def test_g25_1_advice_that_the_request_rules_out_is_dropped(seed_rulebook, caplog):
    record = _record([OUT])

    kept = rules.final_advice([_item("configurable limit")], record, seed_rulebook, [])

    assert kept == []
    assert "out of scope" in caplog.text
    assert "configurable" not in caplog.text  # count only


def test_advice_with_no_clash_stays(seed_rulebook):
    record = _record([OUT])

    kept = rules.final_advice([_item("named constant")], record, seed_rulebook, [])

    assert [i.suggest for i in kept] == ["named constant"]


def test_no_out_of_scope_lines_keeps_the_advice(seed_rulebook):
    kept = rules.final_advice([_item("configurable limit")], _record([]), seed_rulebook, [])

    assert len(kept) == 1


def test_the_prompt_holds_the_out_of_scope_line(seed_rulebook):
    record = _record([OUT])

    prompt = agent.build_prompt(record, seed_rulebook, how_matches(record))

    assert f"- {OUT}" in prompt
    assert "Never suggest something the request puts out of scope." in prompt
    assert "{{" not in prompt


def test_g25_4_a_hardcoded_limit_cites_adv_5(seed_rulebook):
    kept = rules.final_advice([_item("configurable limit")], _record([]), seed_rulebook, [])

    assert kept[0].rule == "ADV-5"
    assert "(Rule ADV-5)" in advice_line(kept[0])


def test_an_unrelated_item_stays_uncited(seed_rulebook):
    item = AdviceItem(about="DD-1", asked="plain names", suggest="a database", rule="none")

    kept = rules.final_advice([item], _record([]), seed_rulebook, [])

    assert kept[0].rule == "none"


def test_a_marker_typed_in_an_out_of_scope_line_stays_text(seed_rulebook):
    prompt = agent.build_prompt(_record(["{{request}} x"]), seed_rulebook, [])

    assert "{{request}} x" in prompt
