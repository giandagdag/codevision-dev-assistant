"""Upgrade I step 9 (B2): the builder prompt carries only the chosen component's layer text."""

import pytest

from agents import da_build_agent as agent
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents.da_approach_placement import resolved_placements
from agents.da_arch_demo import DEMO_RULES
from agents.da_arch_map import layer_block
from db_table_functions.db_tbl_da_rulebook import publish_first_version
from pydantic_classes.da_approach_models import ApproachReply, ApproachVersion, PlannedFile
from pydantic_classes.da_rulebook_models import ArchLayer, ArchRules
from tests.conftest import SEED_PUBLISHED_AT
from tests.da_build_play import (
    RecordingFactory,
    make_context,
    ready_with_workspace,
)

BLOCK = "Architecture: where this file goes"


def test_empty_with_no_rules_or_an_unknown_component():
    assert layer_block(ArchRules(), "Loan service") == ""
    assert layer_block(DEMO_RULES, "Made up") == ""
    assert layer_block(DEMO_RULES, "") == ""


def test_a_component_whose_layer_is_missing_gives_nothing():
    broken = DEMO_RULES.model_copy(update={"layers": [ArchLayer(layer_id="L9", name="Other")]})
    assert layer_block(broken, "Loan service") == ""


def test_only_the_chosen_layers_text_is_in_the_block():
    text = layer_block(DEMO_RULES, "Loan service")
    assert "Loan service" in text and "L1 Services" in text
    assert "Business rules" in text  # L1's owns line
    assert "Layers it may call: L2, L3" in text
    assert "Screens only" not in text and "Only layer that touches the database" not in text
    assert "<svg" not in text


def test_gateway_lines_differ_for_the_gateway_and_the_others():
    assert "Never call requests directly, go through Partner link." in layer_block(
        DEMO_RULES, "Loan service"
    )
    assert "You are the only component that may call requests." in layer_block(
        DEMO_RULES, "Partner link"
    )
    assert "Layers it may call: none" in layer_block(DEMO_RULES, "Loan store")


def _approach(paths, actions=None):
    files = [
        PlannedFile(path=p, action=(actions or {}).get(p, "create"), purpose="x") for p in paths
    ]
    return ApproachVersion.model_construct(plan=ApproachReply(summary="s", files=files))


def test_resolved_placements_uses_the_developers_choice_and_nothing_without_rules(seed_rulebook):
    approach = _approach(["services/a.py", "zzz.py"])
    assert resolved_placements(approach, {}, ArchRules(), seed_rulebook.policy, True) == {}
    chosen = {"zzz.py": "Loan store"}
    got = resolved_placements(approach, chosen, DEMO_RULES, seed_rulebook.policy, True)
    assert got == {"services/a.py": "", "zzz.py": "Loan store"}
    # enhance: a modify file starts from where the module lives
    modify = _approach(["services/a.py"], {"services/a.py": "modify"})
    again = resolved_placements(modify, {}, DEMO_RULES, seed_rulebook.policy, False)
    assert again == {"services/a.py": "Loan service"}


def test_the_code_prompt_is_unchanged_without_a_placement_and_ends_with_the_block_with_one(
    seed_rulebook,
):
    plain = make_context(seed_rulebook)
    charter = seed_rulebook.charter.model_copy(update={"arch_rules": DEMO_RULES})
    from dataclasses import replace

    ruled = replace(plain, charter=charter)
    contract = _contract()
    base = agent.build_code_prompt(plain, contract, "a.py", "create", 1, "T", "")
    assert agent.build_code_prompt(ruled, contract, "a.py", "create", 1, "T", "") == base
    placed = replace(ruled, placements={"a.py": "Loan service"})
    text = agent.build_code_prompt(placed, contract, "a.py", "create", 1, "T", "")
    assert text == base + layer_block(DEMO_RULES, "Loan service")
    assert text.endswith("Never call requests directly, go through Partner link.\n")


def _contract():
    from pydantic_classes.da_build_models import Contract

    return Contract.model_validate({"files": [{"path": "a.py", "items": []}]})


# --- the loader hands the placements to the prompt ---


@pytest.fixture
def settings(make_settings):
    return make_settings()


def test_the_build_loader_fills_the_context_and_the_generator_prompt_carries_the_block(
    settings, seed_rulebook, monkeypatch
):
    # Rules are published BEFORE the request exists, so the request is pinned to them.
    rulebook = seed_rulebook.model_copy(
        update={"charter": seed_rulebook.charter.model_copy(update={"arch_rules": DEMO_RULES})}
    )
    publish_first_version(settings.db_path, rulebook, "admin-0001", "v1", now=SEED_PUBLISHED_AT)
    request_id, _ = ready_with_workspace(settings)
    seen = {}

    def fake_resolved(approach, state_placements, rules, policy, new_program):
        assert rules == DEMO_RULES  # the pinned rules reach the loader
        paths = [item.path for item in approach.plan.files]
        seen["paths"] = paths
        return dict.fromkeys(paths, "Loan service")

    monkeypatch.setattr(loop, "resolved_placements", fake_resolved)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    factory = RecordingFactory()
    assert loop.run_build(settings, request_id, factory) == "done"
    generator = factory.prompts("generator")
    assert generator and any(BLOCK in prompt for prompt in generator)
    assert not any(BLOCK in prompt for prompt in factory.prompts("tester"))
    assert not any("<svg" in prompt for _, prompt in factory.calls)
