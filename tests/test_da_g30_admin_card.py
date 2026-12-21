"""G30 step 2b: the Agent standard card on Build and test, and its save."""

from agents.da_admin_forms import (
    AGENT_SWITCH,
    LOCK_CHAT_SWITCH,
    RESULT_PROBLEMS,
    RESULT_SAVED,
    rulebook_from_form,
    save_from_form,
)
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from layouts.da_admin_build_tab import AGENT_REMINDER, build_view
from layouts.da_admin_common import TAB_BUILD
from tests.test_da_admin_page import all_text, walk

TRIGGERS = {
    "cap_hit_twice": True, "out_of_scope": True, "dispute": True,
    "tester_unable_twice": True, "get_help": True,
}  # fmt: skip
ADMIN = "admin-0001"


def card_form(**changes):
    return {
        "triggers": {**TRIGGERS, AGENT_SWITCH: True},
        "agent_workflow_files": "src/harbour_flows/*/flow_*.py\nsrc/harbour_more/*/flow_*.py",
        "agent_step_files": "src/harbour_steps/*/*.py",
        "agent_state_class": "HarbourState",
        **changes,
    }


def test_the_card_shows_in_the_read_and_edit_views(published_rulebook):
    read = all_text(build_view(published_rulebook))
    edit = build_view(published_rulebook, editable=True)

    assert "Agent standard" in read and "Agent standard on" in read and AGENT_REMINDER in read
    ids = [c.id for c in walk(edit) if isinstance(getattr(c, "id", None), dict)]
    names = {i.get("name") for i in ids}
    assert {AGENT_SWITCH, "agent_workflow_files", "agent_llm_call"} <= names


def test_the_card_form_sets_the_policy_and_leaves_the_five_triggers_alone(seed_rulebook):
    form = card_form(agent_synthesizer="  WRITER  ", agent_standard_on_ignored="x")
    form["triggers"][AGENT_SWITCH] = False

    saved = rulebook_from_form(seed_rulebook, TAB_BUILD, form).policy

    assert saved.agent_standard_on is False
    assert saved.agent_workflow_files == [
        "src/harbour_flows/*/flow_*.py", "src/harbour_more/*/flow_*.py",
    ]
    assert saved.agent_synthesizer == "WRITER"
    assert [(t.name, t.on) for t in saved.escalation_triggers] == list(TRIGGERS.items())


def test_one_save_makes_exactly_one_version_with_the_note(db_path, published_rulebook):
    result = save_from_form(db_path, TAB_BUILD, card_form(), 1, ADMIN, "Agent patterns")

    assert result.kind == RESULT_SAVED and len(list_versions(db_path)) == 2
    active = get_active_version(db_path)
    assert active.change_note == "Agent patterns"
    assert len(active.rulebook.policy.agent_workflow_files) == 2


def test_a_bad_state_class_is_refused_and_nothing_is_saved(db_path, published_rulebook):
    form = card_form(agent_state_class="formats.HarbourState")

    result = save_from_form(db_path, TAB_BUILD, form, 1, ADMIN, "Bad")

    assert result.kind == RESULT_PROBLEMS and len(list_versions(db_path)) == 1
    assert "plain name" in result.message


def test_a_draft_with_the_switch_does_not_add_a_fake_trigger_row(published_rulebook):
    draft = {"triggers": {**TRIGGERS, LOCK_CHAT_SWITCH: True, AGENT_SWITCH: True}}

    view = build_view(published_rulebook, editable=True, draft=draft)

    switches = [c for c in walk(view) if type(c).__name__ == "Switch"]
    assert len(switches) == 7
