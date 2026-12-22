"""Fix G10 step 9: recorded, never silent (A7, G10-6)."""

import json

import pytest

from agents import da_understand_advice as advice
from agents import da_understand_flow as flow
from db_table_functions.db_tbl_da_audit import list_audit_events
from pydantic_classes.da_request_record_models import RequestRecord
from tests.test_da_advice_buttons import TEXT, _advised
from tests.test_da_understand_advice import rid

pytestmark = pytest.mark.usefixtures("published_rulebook")
KEPT = "AV-2: kept markdown for SUMMARY, suggested json (ADV-1), reason: The wiki needs markdown"
SWITCHED = "AV-1: switched csv to json for AC-1 (no rule)"


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _record(*notes):
    return RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1, advice_notes=list(notes))


def test_prompt_lines_list_every_av_line_and_nothing_without_notes():
    assert advice.prompt_lines(_record()) == ""
    text = advice.prompt_lines(_record(SWITCHED, KEPT))
    assert f"- {SWITCHED}" in text
    assert f"- {KEPT}" in text


def test_the_prompts_of_approach_build_and_tester_carry_the_lines():
    from agents import da_approach_agent, da_build_agent, da_tester_review

    for module in (da_approach_agent, da_build_agent, da_tester_review):
        assert module.advice_prompt_lines is advice.prompt_lines


def test_a_finding_against_a_kept_choice_is_named_by_its_av_number():
    record = _record(SWITCHED, KEPT)
    said = "A program cannot read it: use a table instead of Markdown"
    assert advice.kept_by("", said, record) == "AV-2"
    assert advice.kept_by("", "Markdown is used, json suits the program", record) == "AV-2"
    for defect in (  # real defects that only name the kept word stay as they are
        "The markdown writer crashes on an empty sheet",
        "AC-2: no markdown file is written",
        "The markdown file has the wrong date format",
        "The markdown writer crashes instead of returning",
    ):
        assert advice.kept_by("", defect, record) == ""
    assert advice.kept_by("ADV-1", "No format named", record) == "AV-2"
    assert advice.kept_by("", "Unrelated message", record) == ""
    assert advice.kept_by("", "csv is used", _record(SWITCHED)) == ""  # switched, not kept
    assert advice.kept_by("", "md is short", record) == ""  # whole words only


def test_g10_6_given_kept_and_switched_are_audited_with_short_labels(settings):
    after = _advised(settings)
    kept = flow.keep_advice(
        settings, rid(after), "Keep markdown", "The wiki needs markdown", after.revision
    )

    events = list_audit_events(settings.db_path, rid(kept))
    by_type = {e.event_type: e for e in events}
    assert {"advice_given", "advice_kept"} <= set(by_type)
    for name in ("advice_given", "advice_kept"):
        details = by_type[name].details
        assert details["about"] == "SUMMARY"
        assert details["rule"] == "ADV-1"
        assert details["asked"] == "markdown"
        assert details["suggest"] == "json"
        assert details["output_consumer"] == "program"
        text = json.dumps(details)
        assert "wiki" not in text  # the keep reason stays on the record
        assert "Another program needs" not in text  # so do why and trade-off
    assert kept.record.advice_notes[0].startswith("AV-1: kept markdown")
    assert TEXT in kept.record.expected_behaviour  # kept means the text is unchanged


def test_advice_is_audited_as_given_once_per_piece(settings):
    after = _advised(settings)
    given = [
        e for e in list_audit_events(settings.db_path, rid(after)) if e.event_type == "advice_given"
    ]
    assert len(given) == 1
