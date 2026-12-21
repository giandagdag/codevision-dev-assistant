"""G30 step 9: the Harbour demo fixtures pass or fail the way the spec says (G30-3, 4, 4b),
and G30-12: no tracked file holds a line of the private denylist."""

import subprocess
from pathlib import Path

import pytest

from agents import da_build_checks as checks
from pydantic_classes.da_build_models import Contract, ContractFile

ROOT = Path(__file__).resolve().parent.parent
DEMO = Path(__file__).parent / "fixtures" / "harbour_agents"


@pytest.fixture
def policy(seed_rulebook):
    folders = [*seed_rulebook.policy.allowed_folders, "src/harbour_flows/rate",
               "src/harbour_flows/answer", "src/harbour_steps/rate", "src/harbour_steps/answer"]
    return seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "allowed_folders": folders}
    )


def layer_a(policy, *names):
    files = {n: (DEMO / n).read_text(encoding="utf-8") for n in names}
    contract = Contract(files=[ContractFile(path=p, items=[]) for p in files])
    context = checks.LayerAContext(
        planned_paths=list(files), policy=policy, contract=contract,
        codevision_modules={"harbour_flows", "harbour_steps"},
    )
    return checks.check_layer_a(files, context)


def codes(result):
    return [(p.code, p.path) for p in result.problems if p.code in ("A11", "A12")]


def test_the_three_demo_workflows_have_no_a11(policy):
    result = layer_a(policy, "src/harbour_flows/rate/flow_lookup.py",
                     "src/harbour_flows/rate/flow_check.py",
                     "src/harbour_flows/answer/flow_writer.py")

    assert codes(result) == []


def test_the_broken_workflow_gets_a11(policy):
    result = layer_a(policy, "src/harbour_flows/rate/flow_broken.py")

    assert {c for c, _ in codes(result)} == {"A11"}


def test_the_demo_steps_write_only_under_their_own_agent(policy):
    result = layer_a(policy, "src/harbour_flows/rate/flow_lookup.py",
                     "src/harbour_flows/rate/flow_check.py",
                     "src/harbour_steps/rate/step_lookup.py",
                     "src/harbour_steps/rate/step_check.py")

    assert codes(result) == []


def test_the_demo_agent_list_has_no_tab_characters():
    assert "\t" not in (DEMO / "src/configs/harbour_agents.yaml").read_text(encoding="utf-8")


def test_g30_12_no_tracked_file_holds_a_denylist_line():
    denylist = ROOT / "logs" / "arch_denylist.txt"
    if not denylist.exists():
        pytest.skip("logs/arch_denylist.txt is not on this machine")
    lines = [x.strip() for x in denylist.read_text(encoding="utf-8").splitlines() if x.strip()]
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                             check=True).stdout.splitlines()
    hits = []
    for name in tracked:
        path = ROOT / name
        if path.suffix in (".png", ".db") or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        hits += [name for line in lines if line in text and name != "logs/arch_denylist.txt"]
    assert hits == []
