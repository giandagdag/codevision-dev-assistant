"""Fix G42 step 1 (E2, E3, T11): the fixed contracts of the 6 programs and our own cases for them,
run in the real sandbox."""

import json

import pytest
from pydantic import ValidationError

from agents.da_safety_gate import scan
from agents.da_scorecard_checks import (
    CHECKS_FILE,
    ChecksNotRun,
    check_file,
    checks_for,
    load_checks,
    run_checks,
)
from agents.da_scorecard_harness import CaseFailed, compare, compare_text, markdown_lines
from agents.da_scorecard_set import SAMPLE_CODE, SET_FILE, load_set
from agents.da_understand_checks import developer_message_problem
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_build_models import LayerBResult
from pydantic_classes.da_scorecard_models import CheckCase, ScorecardRequest
from tests.da_scorecard_programs import FAULTY, MISTAKES, PAGE, RIGHT, page, wrong

BUILT = (1, 4, 5, 6, 7, 10)
POLICY = load_rulebook_file(SEED_RULEBOOK_FILE).policy
# Made-up names and words that are in our cases only. T12 looks for them in every prompt.
SECRET_WORDS = {
    1: ["LNINQ01", "LNCALC01", "LOANREC", "LNHELPDESK", "WS-NEXT-PGM", "LNRATE06", "LNPARM"],
    4: ["Loan renewal", "credit desk", "end date", "collateral"],
    5: ["LNEXTRACT", "LNINTEREST", "LNREPAIR", "LNLETTERS", "LOANS-EMPTY"],
    6: ["bridging", "car-loans.docx", "grace", "Oslo", "being rebuilt"],
    7: ["LNINQ09", "overdraft", "meeting room", "printer_queue", "is locked"],
    10: ["CDSTART", "CDPOSTING", "CDALONE", "CDMANUAL"],
}


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _run(settings, number, text, policy=POLICY):
    program = checks_for(number)
    return run_checks(settings, policy, program, {program.file: text})


def _texts(value):
    """Every text in an input or an expected result."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for part in value for text in _texts(part)]
    return [text for part in value.values() for text in _texts(part)] if type(value) is dict else []


# --- T11 ---


@pytest.mark.parametrize("number", BUILT)
def test_a_right_program_passes_every_case(settings, number):
    results = _run(settings, number, RIGHT[number])
    assert [(r.name, r.message) for r in results if not r.passed] == []
    assert [r.name for r in results] == [c.name for c in checks_for(number).cases]


@pytest.mark.parametrize(("number", "mistake"), [(n, m) for n in BUILT for m in MISTAKES[n]])
def test_a_program_with_one_mistake_fails(settings, number, mistake):
    results = _run(settings, number, wrong(number, mistake))
    failed = [r for r in results if not r.passed]
    assert failed and all(r.message for r in failed)
    assert len(failed) < len(results)  # the mistake is found, not a program that cannot run


def test_the_sample_program_with_the_known_fault_fails(settings):
    failed = [r for r in _run(settings, 10, FAULTY) if not r.passed]
    assert len(failed) == 3 and all("AttributeError" in r.message for r in failed)


# --- a program that is not what it should be ---


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("def other():\n    return 1\n", "There is no function list_jobs"),
        ("import no_such_library\n", "ModuleNotFoundError"),
        ("def list_jobs(:\n", "SyntaxError"),
        ("def list_jobs(xml_text):\n    raise SystemExit\n", "SystemExit"),
        ("def list_jobs(xml_text):\n    return None\n", "must be a text"),
    ],
)
def test_a_program_that_cannot_work_fails_every_case(settings, text, words):
    results = _run(settings, 5, text)
    assert len(results) == len(checks_for(5).cases)
    assert not any(r.passed for r in results)
    assert all(words in r.message for r in results)


def test_a_file_that_was_not_written_fails_every_case(settings):
    results = run_checks(settings, POLICY, checks_for(5), {"tests/x/test_x.py": "nothing"})
    assert not any(r.passed for r in results) and "ModuleNotFoundError" in results[0].message


def test_a_program_that_never_ends_fails_and_the_run_ends(settings):
    policy = POLICY.model_copy(update={"build_test_timeout_seconds": 5})
    results = _run(settings, 5, "def list_jobs(xml_text):\n    while True:\n        pass\n", policy)
    assert len(results) == len(checks_for(5).cases) and not any(r.passed for r in results)
    assert "Timed out after 5 seconds" in results[0].message
    assert "ended before this case" in results[-1].message


def test_a_program_that_prints_can_still_pass(settings):
    text = RIGHT[5].replace("    if not jobs:", '    print("busy " * 1000)\n    if not jobs:')
    assert all(r.passed for r in _run(settings, 5, text))


def test_a_sandbox_that_does_not_start_is_not_the_fault_of_the_program(settings, monkeypatch):
    refused = LayerBResult(ran=False, error="The sandbox could not start: no room")
    monkeypatch.setattr("agents.da_scorecard_checks.run_tests", lambda *a, **k: refused)
    with pytest.raises(ChecksNotRun, match="no room"):
        _run(settings, 5, RIGHT[5])


# --- the cases and the contracts ---


def test_the_six_of_the_spec_have_enough_cases():
    checks = load_checks()
    assert checks.checks_number == 1
    assert tuple(p.number for p in checks.programs) == BUILT
    for program in checks.programs:
        assert len(program.cases) >= 5 and sum(c.negative for c in program.cases) >= 2
        assert len({c.name for c in program.cases}) == len(program.cases)


def test_only_the_six_have_a_contract_and_it_names_the_file_and_the_function():
    for request in load_set().requests:
        assert bool(request.contract) == (request.number in BUILT)
    for program in load_checks().programs:
        text = "\n".join(load_set().requests[program.number - 1].contract)
        assert program.file in text and f"{program.function}(" in text
        exists = (SAMPLE_CODE / program.file).exists()
        assert exists == (program.number == 10)  # a new file must really be new


@pytest.mark.parametrize("number", BUILT)
def test_a_contract_is_accepted_as_the_last_box_of_the_form(number):
    lines = load_set().requests[number - 1].contract
    text = "\n".join(lines)
    assert all(len(line) <= 300 for line in lines)
    assert developer_message_problem(text) is None  # also: at most 4,000 characters
    found = scan(text)
    assert (found.kind, found.asks) == ("none", ())


def test_nothing_of_our_cases_is_in_the_requests_or_in_the_harness():
    requests = SET_FILE.read_text(encoding="utf-8")
    harness = check_file(checks_for(5)).split("PROGRAM = ")[0]
    for program in load_checks().programs:
        contract = "\n".join(load_set().requests[program.number - 1].contract)
        inside = "\n".join(t for c in program.cases for t in _texts([c.input, c.expected]))
        for word in SECRET_WORDS[program.number]:
            assert word in inside, word
            assert word.lower() not in requests.lower() and word.lower() not in harness.lower()
        for text in _texts([v for c in program.cases for v in (c.input, c.expected)]):
            if len(text.strip()) >= 8 and text not in contract:
                assert json.dumps(text)[1:-1] not in requests, text


def test_an_index_job_cannot_read_the_cases_and_git_keeps_them():
    assert CHECKS_FILE.suffix == ".json" and SAMPLE_CODE not in CHECKS_FILE.parents
    ignored = (CHECKS_FILE.parents[2] / ".gitignore").read_text(encoding="utf-8")
    assert "da_scorecard_checks" not in ignored and "src/data/*" not in ignored


def test_a_request_of_before_g42_still_opens():
    values = load_set().requests[0].model_dump()
    del values["contract"]
    assert ScorecardRequest.model_validate(values).contract == []
    with pytest.raises(ValidationError):
        ScorecardRequest.model_validate(values | {"contract": ["x" * 301]})


def test_the_page_that_gian_reads_says_what_the_files_say():
    assert PAGE.read_text(encoding="utf-8") == page()


# --- comparing: what counts and what does not ---


def test_the_layout_of_markdown_does_not_count_but_the_words_do():
    wanted = ["# A", "| B | C |", "| --- | --- |", "| 1 | 2 |"]
    compare_text({"markdown": wanted}, "# A  \n\n\n| B | C |\r\n|---|-----|\n| 1 | 2 |\n")
    assert markdown_lines("- | -\n| - | x |") == ["- | -", "| - | x |"]
    for wrong_text in ("# A", "# a\n| B | C |\n|---|---|\n| 1 | 2 |", "| B | C |\n# A"):
        with pytest.raises(CaseFailed):
            compare_text({"markdown": wanted}, wrong_text)


@pytest.mark.parametrize(
    ("expected", "got"),
    [
        ({"a": 1}, {"a": 2}),
        ({"a": 1}, {"a": 1, "b": 2}),
        ({"a": [1, 2]}, {"a": [2, 1]}),
        ({"a": [1, 2]}, {"a": [1]}),
        ({"starts": "ERROR:"}, "Error: no"),
        ({"starts": "ERROR:", "has": ["search"]}, "ERROR: it failed"),
        ({"starts": "ERROR:"}, None),
        ({"a": 1}, None),
    ],
)
def test_a_difference_is_found(expected, got):
    with pytest.raises(CaseFailed):
        compare(expected, got)


def test_a_case_needs_an_input_and_an_expected_result():
    with pytest.raises(ValidationError):
        CheckCase.model_validate({"name": "x", "negative": False, "input": {}})
