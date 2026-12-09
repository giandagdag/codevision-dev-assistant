"""G15 E1/E4: the error contract in the contract, and the Approach tab words."""

import pytest
from pydantic import ValidationError

from agents.da_error_text import NOT_AGREED_OLD, NOT_AGREED_YET, how_errors_are_reported
from layouts.da_approach_panel import _error_contract
from pydantic_classes.da_build_models import Contract, ContractItem


def _contract_json(error_contract: str = "", cli_output: str = "") -> str:
    item = {"name": "count_words", "kind": "function", "args": ["text"], "summary": "Count."}
    if error_contract:
        item["error_contract"] = error_contract
    if cli_output:
        item["cli_output"] = cli_output
    return Contract(files=[{"path": "a.py", "items": [item]}]).model_dump_json()


def test_old_contract_without_the_field_loads():
    item = '{"name": "f", "kind": "function", "summary": "x"}'
    old = '{"files": [{"path": "a.py", "items": [' + item + "]}]}"
    assert Contract.model_validate_json(old).files[0].items[0].error_contract == ""


def test_error_contract_must_say_returns_or_raises():
    with pytest.raises(ValidationError):
        ContractItem(name="f", kind="function", summary="x", error_contract="maybe")
    ContractItem(name="f", kind="function", summary="x", error_contract="raises ValueError")


def test_lines_for_an_agreed_contract_with_cli_output():
    text = _contract_json("raises ValueError", "prints INVALID INPUT, exit code 1")
    lines, note = how_errors_are_reported(text)
    assert lines == ["count_words raises ValueError; prints INVALID INPUT, exit code 1"]
    assert note == ""


def test_old_contract_says_not_agreed_and_no_contract_says_agreed_at_build():
    assert how_errors_are_reported(_contract_json()) == ([], NOT_AGREED_OLD)
    assert how_errors_are_reported(None) == ([], NOT_AGREED_YET)
    assert how_errors_are_reported("not json") == ([], NOT_AGREED_OLD)


def test_panel_shows_the_note_or_the_lines():
    class View:
        error_lines = ["f raises ValueError"]
        error_note = ""

    assert "f raises ValueError" in str(_error_contract(View))
    View.error_lines, View.error_note = [], NOT_AGREED_OLD
    assert NOT_AGREED_OLD in str(_error_contract(View))
