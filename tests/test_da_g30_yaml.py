"""G30 step 3: with the Agent standard on, a .yaml file in a build gets the YAML check (Y1, Y2).

PyYAML is not installed at home, so the load is replaced by a stand-in for the structure tests.
"""

from agents import da_agent_yaml as agent_yaml
from agents import da_build_checks as checks
from pydantic_classes.da_build_models import Contract, ContractFile, ContractItem

PATH = "src/configs/harbour_agents.yaml"
VALID = "harbour_agents:\n  RATE_LOOKUP:\n    enabled: true\n"


def layer_a(policy, text, path=PATH):
    contract = Contract(files=[ContractFile(path=path, items=[
        ContractItem(name="x", kind="function", args=[], summary="x")])])
    context = checks.LayerAContext(
        planned_paths=[path], policy=policy, contract=contract, codevision_modules=set())
    return checks.check_layer_a({path: text}, context)


def on(seed_rulebook):
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


def test_g30_6_valid_yaml_has_no_a1_when_the_standard_is_on(seed_rulebook):
    result = layer_a(on(seed_rulebook), VALID)

    assert [p.code for p in result.problems] == []


def test_g30_6_standard_off_keeps_todays_a1(seed_rulebook):
    off = seed_rulebook.policy.model_copy(update={"agent_standard_on": False})

    assert [p.code for p in layer_a(off, VALID).problems] == ["A1"]


def test_g30_7_tab_character_is_a13_with_the_line_number(seed_rulebook):
    result = layer_a(on(seed_rulebook), "harbour_agents:\n\tRATE_LOOKUP: 1\n")

    assert [(p.code, "Line 2:" in p.text) for p in result.problems] == [("A13", True)]


def test_empty_yaml_file_is_a13(seed_rulebook):
    result = layer_a(on(seed_rulebook), "  \n")

    assert [p.code for p in result.problems] == ["A13"]


def test_g30_8_pyyaml_missing_gives_a_warning_and_no_fail(seed_rulebook, monkeypatch):
    def absent(text):  # stands in for the module missing (it is missing at home)
        raise agent_yaml.YamlMissing

    monkeypatch.setattr(agent_yaml, "load_yaml_text", absent)
    result = layer_a(on(seed_rulebook), VALID)

    assert result.problems == []
    assert [w.code for w in result.warnings] == ["A13"]
    assert "PyYAML is not installed" in result.warnings[0].text


def test_load_error_is_a13_with_the_line(seed_rulebook, monkeypatch):
    def broken(text):
        raise agent_yaml.YamlLoadError("mapping values are not allowed here", 3)

    monkeypatch.setattr(agent_yaml, "load_yaml_text", broken)
    result = layer_a(on(seed_rulebook), VALID)

    assert [(p.code, "Line 3:" in p.text) for p in result.problems] == [("A13", True)]


def test_a_py_file_is_checked_as_before_with_the_standard_on(seed_rulebook):
    path = "src/agents/rate_helper.py"

    assert [p.code for p in layer_a(on(seed_rulebook), "def (:\n", path).problems] == ["A1"]
