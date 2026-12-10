"""G13 step 13 (K5, K6): a package that is not installed stops the build without using a round."""

from agents.da_build_checks import refused_packages
from agents.da_check_words import is_system_message
from agents.da_load_errors import classify_load_error, is_system_pause, pause_text
from pydantic_classes.da_build_models import LayerAProblem, LayerBResult, LoadError

# What pydantic really says for EmailStr without the extra: no "No module named" in it.
PYDANTIC_TEXT = "email-validator is not installed, run `pip install pydantic[email]`"


def _error(message, error_type="ImportError"):
    return LoadError(kind="import", error_type=error_type, message=message, traceback_tail=[])


def test_pydantic_email_validator_message_is_a_missing_library(tmp_path):  # G13-16
    fault, module = classify_load_error(_error(PYDANTIC_TEXT), tmp_path, ["src/agents/a.py"])
    assert (fault, module) == ("missing_library", "email-validator")


def test_the_stop_line_names_the_package_and_is_a_system_pause(tmp_path):  # G13-16
    fault = classify_load_error(_error(PYDANTIC_TEXT), tmp_path, [])[0]
    result = LayerBResult(load_error=_error(PYDANTIC_TEXT).model_copy(update={"fault": fault}))
    text = pause_text(result)
    assert text.startswith("Stopped: email-validator is needed but not installed on the server")
    assert is_system_pause(result) and is_system_message(text)


def test_a_wrong_import_of_our_own_code_is_still_planned_code(tmp_path):
    error = _error("cannot import name 'x' from 'agents.a'")
    assert classify_load_error(error, tmp_path, ["src/agents/a.py"])[0] == "planned_code"


def test_layer_a_import_refusal_names_the_package():  # G13-18
    text = "Line 2: 'yaml2' is not installed on the server (x); use it."
    refused = LayerAProblem(code="A4", path="src/a.py", text=text)
    other = LayerAProblem(code="A5", path="src/a.py", text="'zzz' is not installed on the server")
    assert refused_packages([refused, other]) == {"yaml2"}
