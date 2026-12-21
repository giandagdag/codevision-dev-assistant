"""G30 step 6: agent list entries (Y3, Y4, Y7, Y8, Y9). PyYAML is absent at home: the text of
each list file is the key of a stand-in for `load_yaml_text`."""

import pytest

from agents import da_agent_yaml as agent_yaml
from agents import da_build_checks as checks
from pydantic_classes.da_build_models import Contract, ContractFile

LIST_PATH = "src/configs/harbour_agents.yaml"
RATE_FLOW = "src/harbour_flows/rate/flow_rate.py"
CHECK_FLOW = "src/harbour_flows/rate/flow_check.py"
CHECK_STEP = "src/harbour_steps/rate/step_check.py"


def entry(module, cls, **more):
    return {"enabled": True, "description": "d", "module": module, "class": cls} | more


LOOKUP = entry("harbour_flows.rate.flow_rate", "RateFlow")
CHECK = entry("harbour_flows.rate.flow_check", "CheckFlow", needs=["RATE_LOOKUP"])
OLD = {"harbour_agents": {"RATE_LOOKUP": LOOKUP}}
DATA = {"old": OLD, "new": {"harbour_agents": {"RATE_LOOKUP": LOOKUP, "RATE_CHECK": CHECK}}}
FLOW_CHECK = "class CheckFlow:\n    pass\n"
READS = 'def run(state):\n    return state["step_results"].get("RATE_LOOKUP", {})\n'


@pytest.fixture(autouse=True)
def fake_yaml(monkeypatch):
    monkeypatch.setattr(agent_yaml, "load_yaml_text", lambda text: DATA.get(text))


@pytest.fixture
def policy(seed_rulebook):
    folders = [*seed_rulebook.policy.allowed_folders, "src/harbour_steps/rate"]
    return seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "allowed_folders": folders}
    )


def run(policy, files, extra=None, start=None):
    contract = Contract(files=[ContractFile(path=p, items=[]) for p in files])
    context = checks.LayerAContext(
        planned_paths=list(files), policy=policy, contract=contract, codevision_modules=set(),
        agent_files=extra or {}, start_texts={LIST_PATH: "old"} if start is None else start,
    )
    return checks.check_layer_a(files, context)


def a13(result):
    return [p.text for p in result.problems if p.code == "A13"]


def flows(text=FLOW_CHECK):
    return {CHECK_FLOW: text, RATE_FLOW: "class RateFlow:\n    pass\n"}


def test_a_complete_new_entry_passes(policy):
    result = run(policy, {LIST_PATH: "new"} | flows())

    assert a13(result) == []


def test_y3_workflow_without_an_entry_is_a13(policy):
    DATA["thin"] = OLD
    result = run(policy, {LIST_PATH: "thin", CHECK_FLOW: FLOW_CHECK})

    assert a13(result) == [
        "The agent list has no entry whose module is harbour_flows.rate.flow_check."
    ]


def test_y3_entry_missing_a_required_field(policy):
    DATA["bare"] = {"harbour_agents": {"RATE_CHECK": {"module": CHECK["module"]}}}

    found = a13(run(policy, {LIST_PATH: "bare", CHECK_FLOW: FLOW_CHECK}, start={}))

    assert "RATE_CHECK is missing the field description." in found


def test_y3_no_top_level_section(policy):
    DATA["flat"] = {"RATE_CHECK": CHECK}

    found = a13(run(policy, {LIST_PATH: "flat", CHECK_FLOW: FLOW_CHECK}))

    assert found and "top-level section `harbour_agents`" in found[0]


def test_g30_4c_class_not_in_the_workflow_is_a13(policy):
    found = a13(run(policy, {LIST_PATH: "new"} | flows("class Other:\n    pass\n")))

    assert found == [
        f"The agent list says class CheckFlow for RATE_CHECK, but {CHECK_FLOW} has no class "
        "CheckFlow."
    ]


def test_y9_an_old_faulty_entry_is_not_flagged(policy):
    DATA["faulty"] = {"harbour_agents": {"RATE_LOOKUP": LOOKUP, "RATE_CHECK": CHECK}}
    files = {LIST_PATH: "faulty"} | flows("class Other:\n    pass\n")

    result = run(policy, files, start={LIST_PATH: "faulty"})

    assert a13(result) == []


def test_g30_9_step_reads_an_agent_not_listed_under_needs(policy):
    DATA["noneeds"] = {"harbour_agents": {
        "RATE_LOOKUP": LOOKUP, "RATE_CHECK": entry(CHECK["module"], "CheckFlow")}}
    flow = "from harbour_steps.rate import step_check\n\n\nclass CheckFlow:\n    pass\n"
    files = {LIST_PATH: "noneeds", CHECK_STEP: READS} | flows(flow)

    found = a13(run(policy, files))

    assert found == ["RATE_CHECK reads RATE_LOOKUP results, so list RATE_LOOKUP under needs."]


def test_y4_listed_prerequisite_is_fine(policy):
    flow = "from harbour_steps.rate import step_check\n\n\nclass CheckFlow:\n    pass\n"

    result = run(policy, {LIST_PATH: "new", CHECK_STEP: READS} | flows(flow))

    assert a13(result) == []


def test_y8_prerequisite_not_in_the_list_is_a13(policy):
    DATA["ghost"] = {"harbour_agents": {
        "RATE_CHECK": entry(CHECK["module"], "CheckFlow", needs=["GHOST"])}}

    found = a13(run(policy, {LIST_PATH: "ghost", CHECK_FLOW: FLOW_CHECK}))

    assert found == ["RATE_CHECK needs GHOST, which is not in the agent list."]


@pytest.mark.parametrize("changed_side", ["enabled agent", "disabled prerequisite"])
def test_y8_enabled_agent_needing_a_switched_off_one_is_a_warning(policy, changed_side):
    off = {"harbour_agents": {"RATE_LOOKUP": entry(LOOKUP["module"], "RateFlow", enabled=False),
                              "RATE_CHECK": CHECK}}
    DATA["off"] = off
    before = {"harbour_agents": {"RATE_LOOKUP": LOOKUP if changed_side == "disabled prerequisite"
                                 else off["harbour_agents"]["RATE_LOOKUP"], "RATE_CHECK": CHECK}}
    if changed_side == "enabled agent":
        before["harbour_agents"]["RATE_CHECK"] = entry(CHECK["module"], "CheckFlow")
    DATA["before"] = before

    result = run(policy, {LIST_PATH: "off"} | flows(), start={LIST_PATH: "before"})

    assert [w.text for w in result.warnings] == [
        "RATE_CHECK needs RATE_LOOKUP, which is switched off."
    ]
    assert a13(result) == []


def test_standard_off_checks_no_entries(policy):
    off = policy.model_copy(update={"agent_standard_on": False})

    result = run(off, {LIST_PATH: "a: [", CHECK_FLOW: "class Other:\n    pass\n"})

    assert [p.code for p in result.problems] == ["A1"]


def test_list_file_not_in_the_round_is_not_checked(policy):
    result = run(policy, flows("class Other:\n    pass\n"))

    assert a13(result) == []
