"""G38 step 1 (A1 to A3, T1): each agent as one item with its files."""

import json

import pytest

from agents import da_agent_yaml
from agents.da_agent_items import agent_items
from agents.da_agent_links_store import load_links, make_links, no_links, save_links
from tests.da_g31_demo import G38_ENTRIES, demo_texts

CHECK_STEP = "src/harbour_steps/rate/step_check.py"
LOOKUP_STEP = "src/harbour_steps/rate/step_lookup.py"
WRITER_STEP = "src/harbour_steps/answer/step_writer.py"


@pytest.fixture
def policy(seed_rulebook, monkeypatch):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: G38_ENTRIES)
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


@pytest.fixture
def items(policy):
    return agent_items(make_links(demo_texts(), policy))


def test_t1_every_agent_of_the_list_is_an_item_in_name_order(items):
    assert list(items) == ["ANSWER_WRITER", "OLD_FAULTY", "RATE_CHECK", "RATE_LOOKUP"]


def test_t1_two_agents_in_one_folder_have_their_own_files(items):
    lookup, check = items["RATE_LOOKUP"], items["RATE_CHECK"]
    assert lookup.files == ["src/harbour_flows/rate/flow_lookup.py", LOOKUP_STEP]
    assert check.files == ["src/harbour_flows/rate/flow_check.py", CHECK_STEP]


def test_t1_a_step_file_of_two_agents_is_under_both(items):
    assert items["ANSWER_WRITER"].steps == [WRITER_STEP, CHECK_STEP]
    assert CHECK_STEP in items["RATE_CHECK"].steps


def test_t1_a3_an_entry_without_a_workflow_file_still_shows(items):
    faulty = items["OLD_FAULTY"]
    assert (faulty.workflow, faulty.steps, faulty.files) == ("", [], [])
    assert faulty.enabled and faulty.description == ""


def test_t1_a_switched_off_agent_is_in_the_items(items):
    assert [name for name, item in items.items() if not item.enabled] == ["ANSWER_WRITER"]


def test_a1_the_description_is_one_line_and_the_prerequisites_are_kept(items):
    assert items["RATE_LOOKUP"].description == "Reads the made-up rate table and returns the rate."
    assert items["ANSWER_WRITER"].description == "Writes the final answer."  # field in capitals
    assert items["RATE_CHECK"].needs == ["ANSWER_WRITER"] and items["RATE_LOOKUP"].needs == []


def test_a1_the_items_come_back_from_the_saved_file(policy, items, tmp_path):
    save_links(make_links(demo_texts(), policy), tmp_path)

    assert agent_items(load_links(tmp_path)) == items
    assert [p.name for p in tmp_path.iterdir()] == ["da_agent_links.json"]  # no second file


def test_a_file_made_by_g31_has_no_items_yet_but_still_loads(policy, tmp_path):
    data = make_links(demo_texts(), policy)
    for agent in data["agents"].values():  # as Fix G31 saved it
        del agent["description"], agent["needs"]
    (tmp_path / "da_agent_links.json").write_text(json.dumps(data), encoding="utf-8")

    assert load_links(tmp_path) == data  # the impact card, the map and the report still read it
    assert agent_items(load_links(tmp_path)) is None


def test_no_file_gives_none_and_no_agents_gives_an_empty_list(policy):
    assert agent_items(None) is None
    assert agent_items(no_links(policy, "made up")) == {}
