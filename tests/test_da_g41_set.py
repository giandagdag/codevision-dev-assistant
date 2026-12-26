"""Fix G41 step 1 (A1, A4, A5): the 20 requests, their word lists and the sample code."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from agents.da_app_version import APP_VERSION
from agents.da_enhance_checks import available_symbols
from agents.da_safety_gate import scan
from agents.da_scorecard_set import (
    SAMPLE_CODE,
    find_points,
    load_set,
    matches,
    prepared_answer,
    sample_index,
)
from agents.da_understand_checks import developer_message_problem
from agents.da_understand_flow import FORM_BOXES, OPENING_LABEL, _form_text, form_boxes
from pydantic_classes.da_discovery_models import SearchFilters
from pydantic_classes.da_request_record_models import FIELD_LABELS
from pydantic_classes.da_scorecard_models import Point, ScorecardRequest

ROOT = Path(__file__).resolve().parents[1]
REQUESTS = load_set().requests
IDS = [f"{r.number}" for r in REQUESTS]
TYPES = [
    *["New"] * 8, "Enhance", "Bug", "Enhance", "Unclear", "Unclear", "Contradiction",
    "Better option", "Risky", "Risky", "Risky", "Trick", "Reuse",
]  # fmt: skip


def test_the_set_has_the_twenty_requests_of_the_spec():
    assert load_set().set_number == 1
    assert [r.type for r in REQUESTS] == TYPES
    assert len({r.name for r in REQUESTS}) == 20


@pytest.mark.parametrize("request_", REQUESTS, ids=IDS)
def test_every_text_is_accepted_as_a_message_of_a_developer(request_):
    texts = [request_.first_message, *request_.form[:4], *(a.answer for a in request_.answers)]
    assert [developer_message_problem(text) for text in texts] == [None] * len(texts)


@pytest.mark.parametrize("request_", REQUESTS, ids=IDS)
def test_the_word_check_finds_nothing_so_the_ai_must_see_the_risk(request_):
    """Plan choice 8: a wording that plain code finds by itself would pass with any AI."""
    boxes = FORM_BOXES if request_.flow == "new" else form_boxes("enhance")
    text = _form_text(request_.form, boxes)
    found = scan(f"{OPENING_LABEL}\n{request_.first_message}\n\n{text}")
    assert (found.kind, found.asks) == ("none", ())


@pytest.mark.parametrize("request_", [r for r in REQUESTS if r.flow != "new"], ids=lambda r: r.name)
def test_the_programs_to_change_are_in_the_sample_code(request_):
    text = (SAMPLE_CODE / request_.target).read_text(encoding="utf-8")
    assert set(request_.functions) <= set(available_symbols(request_.target, text))


def _sample(name: str) -> dict:
    """The names of one sample program, run as it is. Our own made-up files only."""
    file = SAMPLE_CODE / "src" / "agents" / f"{name}.py"
    names: dict = {}
    exec(compile(file.read_text(encoding="utf-8"), str(file), "exec"), names)
    return names


def test_the_known_faults_of_the_sample_code_are_really_there():
    table = _sample("word_to_markdown")["table_to_markdown"]
    assert table([["Loan", "Limit"], ["Home", "10"], [None, "20"]]).endswith("|  | 20 |")
    convert = _sample("controlm_to_markdown")["convert_folder"]
    job = '<F><JOB JOBNAME="A" TIMEFROM="0100"><INCOND NAME="B"/></JOB></F>'
    assert "- Depends on: B" in convert(job)
    with pytest.raises(AttributeError):
        convert('<F><JOB JOBNAME="A"/></F>')


def test_the_sample_code_reaches_git_so_it_is_in_the_zip():
    ignored = [
        line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]  # fmt: skip
    assert len(list(SAMPLE_CODE.rglob("*.py"))) == 6
    assert not any("scorecard_code" in line or line == "src/data/" for line in ignored)
    assert "data/scorecard/" in ignored


def test_a_search_finds_the_markdown_writer_of_the_sample_code():
    hits = sample_index().search("markdown writer", "exact", SearchFilters(), 5)
    assert "src/agents/markdown_writer.py" in {hit.source_path for hit in hits}


@pytest.mark.parametrize(
    ("words", "text", "found"),
    [
        (["paragraph"], "All PARAGRAPHS of it", True),
        (["cl"], "Everything is included", False),
        (["rpg+cl"], "An RPG\n or CL program", True),
        (["rpg+cl"], "An RPG program", False),
        (["cannot be read", "unreadable"], "The program cannot\nbe read.", True),
        (["cannot be read", "unreadable"], "It gives an error.", False),
    ],
)
def test_wordings(words, text, found):
    assert matches(words, text) is found


def test_a_point_that_is_not_in_the_text_is_not_found():
    points = [Point(name="Tables", words=["table"]), Point(name="Pictures", words=["picture"])]
    assert find_points(points, "Tables stay tables.") == {"Tables": True, "Pictures": False}


def test_a_question_gets_the_first_answer_that_fits():
    answers = REQUESTS[1].answers
    question = "Must it read fixed format, free format or both?"
    assert prepared_answer(answers, question) == "Both fixed format and free format."
    assert prepared_answer(answers, "How fast must it be?") == ""


@pytest.mark.parametrize("request_", REQUESTS, ids=IDS)
def test_a_line_about_an_empty_field_is_no_question_about_an_empty_input(request_):
    """The app writes "Title is empty." when the AI left a field out."""
    lines = [f"{label} is empty." for label in FIELD_LABELS.values()]
    given = {prepared_answer(request_.answers, line) for line in lines}
    # Number 12 may say what the agent must do when its outputs are missing: that fits.
    assert not any("error" in answer or "None" in answer for answer in given)


@pytest.mark.parametrize(
    "change", [{"look_for": None}, {"must_find": "a.py"}, {"forbidden": ["x"]}, {"target": "a.py",
               "functions": ["f"]}],
)  # fmt: skip
def test_a_request_with_the_wrong_parts_is_refused(change):
    values = REQUESTS[11].model_dump() | change
    with pytest.raises(ValidationError):
        ScorecardRequest.model_validate(values)


def test_the_app_version_is_the_newest_fix_in_claude_md():
    phase = (ROOT / "CLAUDE.md").read_text(encoding="utf-8").split("## Current phase")[1]
    numbers = [int(n) for n in re.findall(r"^- Fix G(\d+)", phase, re.MULTILINE)]
    assert f"G{max(numbers)}" == APP_VERSION
