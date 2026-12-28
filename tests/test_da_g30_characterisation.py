"""G30 step 1: what works today, written down before any agent-standard change (G13 Part 0).

These tests pass on the untouched code and must keep passing: with the Agent standard off, every
Layer A, Approach and Tester result is today's result.
"""

import hashlib

import pytest

from agents import da_build_checks as checks
from agents.da_admin_forms import RESULT_SAVED, _policy_from_build_form, save_from_form
from agents.da_approach_checks import _file_problems
from agents.da_tester_agent import build_plan_prompt
from db_table_functions.db_tbl_da_rulebook import list_versions
from pydantic_classes.da_approach_models import ApproachReply, PlannedFile
from pydantic_classes.da_build_models import Contract, ContractFile, ContractItem
from tests.da_approach_samples import sample_record

PATH = "src/agents/rate_helper.py"
CLEAN = "def check(rate):\n    return rate > 0\n"


@pytest.fixture
def policy(seed_rulebook):
    # The home seed has the standard on; these tests record the "off" behaviour (G30-1).
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": False})


def run(policy, text, path=PATH, planned=None, contract=None, modules=("agents",)):
    # A contract needs one file; this one matches CLEAN and no other path in these tests.
    default = Contract(files=[ContractFile(path=PATH, items=[
        ContractItem(name="check", kind="function", args=["rate"], summary="x")])])
    context = checks.LayerAContext(
        planned_paths=[PATH] if planned is None else planned,
        policy=policy,
        contract=contract or default,
        codevision_modules=set(modules),
    )
    return [(p.code, p.text) for p in checks.check_layer_a({path: text}, context).problems]


def codes(found):
    return [code for code, _text in found]


# --- Layer A, A1 to A10, on today's file kinds ---


def test_a_clean_python_file_has_no_problem(policy):
    assert run(policy, CLEAN) == []


def test_a1_syntax_error(policy):
    assert codes(run(policy, "def (:\n")) == ["A1"]


def test_a1_a_yaml_file_still_fails_with_a_syntax_error_when_the_standard_is_off(policy):
    path = "src/configs/harbour_agents.yaml"
    policy = policy.model_copy(update={"agent_standard_on": False})  # home seed is on
    found = run(policy,"harbour_agents:\n  RATE_LOOKUP:\n    enabled: true\n", path, [path])

    assert codes(found) == ["A1"]


def test_a2_bad_path_test_folder_and_not_in_plan(policy):
    assert codes(run(policy, CLEAN, "../evil.py", ["../evil.py"])) == ["A2"]
    assert codes(run(policy, CLEAN, "tests/test_x.py", ["tests/test_x.py"])) == ["A2"]
    assert codes(run(policy, CLEAN, "src/agents/other.py")) == ["A2"]


def test_a3_protected_file(policy):
    path = "src/web/web_server.py"
    assert codes(run(policy, CLEAN, path, [path])) == ["A3"]


def test_a4_import_not_installed(policy):
    found = run(policy, "import nosuchlib\n" + CLEAN)

    assert codes(found) == ["A4"] and "'nosuchlib' is not installed" in found[0][1]


def test_a5_risky_call(policy):
    assert codes(run(policy, "def check(rate):\n    return eval(rate)\n")) == ["A5"]


def test_a6_contract_mismatch(policy):
    item = ContractItem(name="check", kind="function", args=["rate", "limit"], summary="x")
    contract = Contract(files=[ContractFile(path=PATH, items=[item])])

    found = run(policy, CLEAN, contract=contract)

    assert codes(found) == ["A6"] and "must take (rate, limit)" in found[0][1]


def test_a10_exit_call(policy):
    found = run(policy, "import sys\n\ndef check(rate):\n    sys.exit(1)\n")

    assert codes(found) == ["A10"]


# --- Approach: folder and new-file-name checks ---


def reply(path, action="create"):
    file = PlannedFile(path=path, action=action, purpose="a purpose")
    return ApproachReply(summary="s", files=[file])


def test_approach_not_allowed_folder(policy):
    problems = _file_problems(reply("src/harbour_flows/rates/flow_rates.py"), policy)

    assert len(problems) == 1 and "is not in an allowed folder" in problems[0]


def test_approach_refuses_a_new_yaml_file_by_the_name_pattern(policy):
    problems = _file_problems(reply("src/configs/harbour_agents.yaml"), policy)

    assert len(problems) == 1 and "a new file name must match" in problems[0]


def test_approach_allows_changing_an_existing_yaml_file(policy):
    assert _file_problems(reply("src/configs/harbour_agents.yaml", "modify"), policy) == []


def test_approach_protected_file(policy):
    problems = _file_problems(reply("src/web/web_server.py", "modify"), policy)

    assert len(problems) == 1 and "is protected" in problems[0]


# --- the Tester's test-plan prompt ---

# Hash of today's prompt for the fixed sample record. Any change to the prompt text, even when the
# Agent standard is off, breaks this on purpose (G30-1). Fix G36 A4 added two sentences to it.
# Fix G45 added the information lines and their wording (tests/test_da_g45_information.py, G45-6).
PLAN_PROMPT_SHA256 = "666ed924f7ab0c1313932aa8d2d7c26eb4544ed633cfd1a41623bead237c59bb"


def test_the_tester_test_plan_prompt_is_unchanged():
    prompt = build_plan_prompt(sample_record(), [])

    assert hashlib.sha256(prompt.encode()).hexdigest() == PLAN_PROMPT_SHA256


# --- the Build and test tab save ---


def test_the_build_form_with_a_zone_gives_the_same_policy(policy):
    zone = {"name": "Rates", "description": "Rate tables", "path_patterns": "src/agents/*.py"}
    form = {"zones": [zone], "protected_files": "a.py\nb.py"}

    new = _policy_from_build_form(policy, form)

    assert new.protected_files == ["a.py", "b.py"]
    assert [(z.name, z.path_patterns) for z in new.flag_review_zones] == [
        ("Rates", ["src/agents/*.py"])
    ]
    assert new.model_copy(update={"protected_files": policy.protected_files,
                                  "flag_review_zones": policy.flag_review_zones}) == policy


def test_one_save_of_the_build_tab_makes_one_new_version(db_path, published_rulebook):
    form = {"build_max_rounds": "4"}

    result = save_from_form(db_path, "build", form, 1, "admin-0001", "More rounds")

    assert result.kind == RESULT_SAVED and len(list_versions(db_path)) == 2
