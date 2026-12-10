"""Upgrade I step 8: "Where this goes" (B1, B5, UI-7). No rules set means nothing changes (UI-9)."""

import json

import pytest

from agents import da_approach_flow as flow
from agents.da_approach_agent import ApproachContext, build_prompt, parse_reply
from agents.da_approach_checks import PROPOSE
from agents.da_approach_placement import (
    BEFORE_UPGRADE_LINE,
    NO_RULES_LINE,
    chosen_component,
    clean_components,
    placement_prompt_lines,
    where_line,
)
from agents.da_arch_demo import DEMO_RULES
from db_table_functions.db_tbl_da_approach import ApproachError
from db_table_functions.db_tbl_da_rulebook import publish_first_version, save_new_version
from db_table_functions.db_tbl_da_understand import StaleRevisionError
from layouts.da_approach_panel import WHERE_HEAD, WHERE_TYPE, approach_panel
from pydantic_classes.da_approach_models import ApproachReply, ApproachState, PlannedFile
from pydantic_classes.da_rulebook_models import ArchComponent, ArchRules
from tests.conftest import SEED_PUBLISHED_AT
from tests.da_approach_play import Tweaked, discovery_confirmed_id

# The scripted plan writes src/agents/*.py; this component claims them.
RULES = DEMO_RULES.model_copy(
    update={
        "components": [
            *DEMO_RULES.components,
            ArchComponent(name="Upload service", layer_id="L1", path_patterns=["src/agents/*"]),
        ]
    }
)


def _with_rules(rulebook, rules):
    return rulebook.model_copy(
        update={"charter": rulebook.charter.model_copy(update={"arch_rules": rules})}
    )


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def with_rules(settings, seed_rulebook):
    rulebook = _with_rules(seed_rulebook, RULES)
    publish_first_version(settings.db_path, rulebook, "admin-0001", "v1", now=SEED_PUBLISHED_AT)


def _review(settings, request_id, component=None):
    def tweak(data):
        data["design_choices"] = []
        if component:
            for item in data["files"]:
                item["component"] = component
                item["component_reason"] = "It holds the business rules."

    return flow.start_approach(settings, request_id, 0, generator=Tweaked("propose", tweak))


def _item(path="a.py", action="create", component=""):
    return PlannedFile(path=path, action=action, purpose="x", component=component)


# --- pure functions ---


def test_no_rules_the_prompt_text_is_empty_and_components_are_blanked():
    assert placement_prompt_lines(ArchRules()) == ""
    reply = ApproachReply(
        summary="s", files=[_item(component="Loan service")]
    )
    cleaned = clean_components(reply, ArchRules())
    assert cleaned.files[0].component == "" and cleaned.files[0].component_reason == ""


def test_prompt_carries_rules_and_component_names():
    text = placement_prompt_lines(RULES)
    assert "Allowed call: L0 to L1" in text and "Loan service" in text
    assert "component_reason" in text


def test_an_unknown_component_name_is_blanked_a_known_one_kept():
    reply = ApproachReply(
        summary="s",
        files=[_item("a.py", component="Loan service"), _item("b.py", component="Made up")],
    )
    cleaned = clean_components(reply, RULES)
    assert [f.component for f in cleaned.files] == ["Loan service", ""]


def test_chosen_component_order():
    planner = _item("services/x.py", "modify", "Loan screen")
    # the developer's choice always wins
    assert chosen_component(planner, {"services/x.py": "Loan store"}, RULES, None, False) == (
        "Loan store"
    )
    # enhance: where the module lives comes before the planner's pick
    assert chosen_component(planner, {}, RULES, None, False) == "Loan service"
    # a new program: the planner's pick
    assert chosen_component(planner, {}, RULES, None, True) == "Loan screen"
    assert chosen_component(_item("zzz.py"), {}, RULES, None, False) == ""


def test_enhance_placement_reads_a_src_path_in_the_source_folder_form():
    # the plan saves src/services/x.py, the patterns are written for services/*
    planner = _item("src/services/x.py", "modify", "Loan screen")
    assert chosen_component(planner, {}, RULES, None, False) == "Loan service"


def test_where_line_texts():
    assert where_line(ArchRules(), ArchRules()) == NO_RULES_LINE
    assert where_line(ArchRules(), RULES) == BEFORE_UPGRADE_LINE
    assert "choose a component" in where_line(RULES, RULES)


def test_old_models_load_without_the_new_fields():
    item = PlannedFile.model_validate({"path": "a.py", "action": "create", "purpose": "x"})
    assert item.component == "" and item.component_reason == ""
    state = ApproachState.model_validate({"request_id": "CVDA-2026-0001"})
    assert state.placements == {}


def test_parse_reply_blanks_components_with_no_rules(settings, published_rulebook):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id, component="Loan service")
    assert all(f.component == "" for f in view.approach.plan.files)  # no rules: blanked
    assert view.arch_components == [] and view.where_line == NO_RULES_LINE
    assert "Architecture rules" not in view.approach.plan.summary


# --- flow, with rules set ---


def test_prompt_with_rules_then_planner_pick_and_view(settings, with_rules):
    request_id = discovery_confirmed_id(settings)
    client = Tweaked("propose", lambda d: d.update(design_choices=[]) or [
        i.update(component="Upload service", component_reason="Rules.") for i in d["files"]
    ])
    view = flow.start_approach(settings, request_id, 0, generator=client)
    assert "Components:" in client.prompts[0]
    assert view.arch_components[-1] == "Upload service"  # and the prompt names it
    assert set(view.placements.values()) == {"Upload service"}
    assert "choose a component" in view.where_line


def test_ai_leaves_every_component_blank_shows_not_set_not_before_upgrade(
    settings, with_rules
):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id)
    assert set(view.placements.values()) == {""}
    assert "before Upgrade I" not in view.where_line


def test_choose_placement_saves_and_reads_back(settings, with_rules):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id)
    path = view.approach.plan.files[0].path
    after = flow.choose_placement(settings, request_id, path, "Loan store", view.revision)
    assert after.placements[path] == "Loan store"
    assert flow.get_approach_view(settings, request_id).placements[path] == "Loan store"
    back = flow.choose_placement(settings, request_id, path, "", after.revision)
    assert back.placements[path] == ""


def test_choose_placement_refusals(settings, with_rules):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id)
    path = view.approach.plan.files[0].path
    with pytest.raises(ApproachError):
        flow.choose_placement(settings, request_id, path, "Made up", view.revision)
    with pytest.raises(ApproachError):
        flow.choose_placement(settings, request_id, "nope.py", "Loan store", view.revision)
    with pytest.raises(StaleRevisionError):
        flow.choose_placement(settings, request_id, path, "Loan store", view.revision + 5)


def test_choose_placement_refused_when_not_at_review(settings, with_rules):
    request_id = discovery_confirmed_id(settings)
    def keep_choice(data):
        pass
    view = flow.start_approach(settings, request_id, 0, generator=Tweaked("propose", keep_choice))
    assert view.step == "choices"
    with pytest.raises(ApproachError):
        flow.choose_placement(
            settings, request_id, view.approach.plan.files[0].path, "Loan store", view.revision
        )


def test_rules_come_from_the_pinned_version_not_the_active_one(settings, seed_rulebook):
    published = publish_first_version(
        settings.db_path, seed_rulebook, "admin-0001", "v1", now=SEED_PUBLISHED_AT
    )
    request_id = discovery_confirmed_id(settings)  # pinned to a version with no rules
    save_new_version(
        settings.db_path, _with_rules(seed_rulebook, RULES), published.version_number,
        "admin-0001", "rules",
    )
    view = _review(settings, request_id, component="Loan service")
    assert view.arch_components == []
    assert view.where_line == BEFORE_UPGRADE_LINE
    assert all(f.component == "" for f in view.approach.plan.files)


# --- the screen (UI-7) ---


def _ids(node, found):
    if isinstance(node, (list, tuple)):
        for child in node:
            _ids(child, found)
    elif hasattr(node, "to_plotly_json"):
        props = node.to_plotly_json()["props"]
        found.append(props.get("id"))
        _ids(props.get("children"), found)
    return found


def test_ui_7_dropdown_at_review_plain_text_after_and_none_without_rules(settings, with_rules):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id, component="Upload service")
    ids = _ids(approach_panel(view), [])
    wheres = [i for i in ids if isinstance(i, dict) and i.get("type") == WHERE_TYPE]
    assert len(wheres) == len(view.approach.plan.files)
    assert WHERE_HEAD in json.dumps(
        [p.to_plotly_json() for p in approach_panel(view)], default=str
    )
    done = view.model_copy(update={"step": "tests"})
    after = _ids(approach_panel(done), [])
    assert not [i for i in after if isinstance(i, dict) and i.get("type") == WHERE_TYPE]


def test_ui_9_no_rules_no_dropdown_and_the_b5_line(settings, published_rulebook):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id)
    ids = _ids(approach_panel(view), [])
    assert not [i for i in ids if isinstance(i, dict) and i.get("type") == WHERE_TYPE]
    assert "da-where-line" in ids and view.where_line == NO_RULES_LINE


def test_build_prompt_has_no_rules_section_without_rules(settings, published_rulebook):
    request_id = discovery_confirmed_id(settings)
    view = _review(settings, request_id)
    assert view.where_line == NO_RULES_LINE
    # the prompt function itself, byte for byte
    from db_table_functions.db_tbl_da_requests import get_rulebook_for_request

    pinned = get_rulebook_for_request(settings.db_path, request_id)
    context = ApproachContext(
        charter=pinned.rulebook.charter, record=flow._snapshot(settings, request_id, 1).record,
        discovery=flow._snapshot(settings, request_id, 1).discovery, policy=pinned.rulebook.policy,
    )
    assert "Architecture rules" not in build_prompt(PROPOSE, context)
    assert parse_reply  # imported for the agent-level test above
