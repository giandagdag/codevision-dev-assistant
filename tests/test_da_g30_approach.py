"""G30 step 7: Approach shows the shared agent list warning (Y6) and the agent per file (W1)."""

import pytest

from agents import da_agent_yaml as agent_yaml
from agents.da_agent_state import agent_lines, read_agent_files
from agents.da_approach_checks import compute_warnings
from pydantic_classes.da_approach_models import ApproachReply
from pydantic_classes.da_discovery_models import DiscoveryResult
from pydantic_classes.da_rulebook_models import FlagReviewZone

from .test_da_approach_checks import file_entry, reply

LIST_PATH = "src/configs/harbour_agents.yaml"
FLOW = "src/harbour_flows/rate/flow_rate.py"
STEP = "src/harbour_steps/rate/step_rate.py"
WARNING = "Changes the shared agent list. A senior reviews it."
AGENTS = {"harbour_agents": {"RATE_CHECK": {"module": "harbour_flows.rate.flow_rate"}}}


@pytest.fixture
def discovery():
    return DiscoveryResult(
        request_id="CVDA-2026-0001", round=1, record_version=1, rulebook_version=1,
        search_provider="fake", queries=[], hits=[], findings=[], limitations=[],
        summary_source="ai",
    )


@pytest.fixture
def policy(seed_rulebook):
    zone = FlagReviewZone(name="Agent list", description="d", examples=["e"],
                          path_patterns=["src/configs/harbour_agents.yaml"])
    return seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "flag_review_zones": [zone]}
    )


def warn(policy, discovery, action="modify"):
    plan: ApproachReply = reply(files=[file_entry(LIST_PATH, action)])
    return compute_warnings(plan, policy, discovery)[0]


def test_y6_changing_the_list_inside_a_zone_warns(policy, discovery):
    assert WARNING in warn(policy, discovery)


def test_y6_no_zone_no_warning(policy, discovery):
    bare = policy.model_copy(update={"flag_review_zones": []})

    assert WARNING not in warn(bare, discovery)


def test_y6_standard_off_no_warning(policy, discovery):
    off = policy.model_copy(update={"agent_standard_on": False})

    assert WARNING not in warn(off, discovery)


def test_w1_lines_name_the_agent_of_a_workflow_and_a_step_file(policy, monkeypatch):
    monkeypatch.setattr(agent_yaml, "load_yaml_text", lambda text: AGENTS)
    texts = {LIST_PATH: "agents", FLOW: "from harbour_steps.rate import step_rate\n"}

    lines = agent_lines([FLOW, STEP, "src/other.py"], texts, policy)

    assert lines == [f"{FLOW}: Agent: RATE_CHECK (from the agent list)",
                     f"{STEP}: Agent: RATE_CHECK (from the agent list)"]


def test_w1_an_unknown_agent_gets_no_line(policy):
    assert agent_lines([FLOW], {}, policy) == []


def test_read_agent_files_reads_the_list_and_workflows(policy, tmp_path):
    (tmp_path / "src/configs").mkdir(parents=True)
    (tmp_path / LIST_PATH).write_text("a: 1\n", encoding="utf-8")
    (tmp_path / "src/harbour_flows/rate").mkdir(parents=True)
    (tmp_path / FLOW).write_text("x = 1\n", encoding="utf-8")

    assert read_agent_files(tmp_path, policy) == {LIST_PATH: "a: 1\n", FLOW: "x = 1\n"}
