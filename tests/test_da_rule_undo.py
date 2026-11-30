from agents.da_admin_audit import read_admin_events
from agents.da_rule_undo import KIND_REFUSED, KIND_UNDONE, changed_items, item_of, undo_item
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    list_versions,
    next_rule_id,
    save_new_version,
)

ADMIN = "admin-0001"
RULE = "CV-UI-001"
ITEM = f"rules[{RULE}]"


def edit_rule(rulebook, why):
    rules = [r.model_copy(update={"why": why}) if r.rule_id == RULE else r for r in rulebook.rules]
    return rulebook.model_copy(update={"rules": rules})


def set_rounds(rulebook, value):
    policy = rulebook.policy.model_copy(update={"build_max_rounds": value})
    return rulebook.model_copy(update={"policy": policy})


def save(db_path, rulebook, note):
    base = get_active_version(db_path).version_number
    return save_new_version(db_path, rulebook, base, ADMIN, note)


def rule(version, rule_id=RULE):
    return next((r for r in version.rulebook.rules if r.rule_id == rule_id), None)


def two_changes(db_path, seed_rulebook):
    """v2 changes one rule and one setting together."""
    save(db_path, set_rounds(edit_rule(seed_rulebook, "A new why."), 4), "Two changes")


def test_item_of_cuts_a_path_at_the_list_item():
    assert item_of("rules[CV-UI-001].why") == ("rules", "CV-UI-001")
    assert item_of("charter.purpose") == ("charter.purpose", None)
    assert item_of("policy.approved_libraries[pandas]") == ("policy.approved_libraries", "pandas")


def test_the_changed_items_of_a_version_are_listed_once_each(
    db_path, published_rulebook, seed_rulebook
):
    two_changes(db_path, seed_rulebook)

    items = {i["item"]: i["what"] for i in changed_items(db_path, 2)}

    assert items == {ITEM: "changed", "policy.build_max_rounds": "changed"}
    assert changed_items(db_path, 1) == []


def test_h19_undo_puts_back_only_that_item_as_a_new_version(
    db_path, published_rulebook, seed_rulebook, tmp_path
):
    two_changes(db_path, seed_rulebook)

    result = undo_item(db_path, 2, ITEM, ADMIN, audit_dir=tmp_path)

    v3 = get_active_version(db_path)
    assert (result.kind, result.version_number) == (KIND_UNDONE, 3)
    assert rule(v3).why == rule(published_rulebook).why  # back as in v1
    assert v3.rulebook.policy.build_max_rounds == 4  # everything else as in v2
    assert v3.change_note == "Undo Rules CV-UI-001 from v2" and len(list_versions(db_path)) == 3
    event = read_admin_events(tmp_path)[0]
    assert event["kind"] == "rule_undone" and "v3" in event["text"]


def test_h20_an_item_that_changed_again_is_refused_naming_the_newer_version(
    db_path, published_rulebook, seed_rulebook
):
    two_changes(db_path, seed_rulebook)
    save(db_path, edit_rule(get_active_version(db_path).rulebook, "Changed once more."), "Again")

    result = undo_item(db_path, 2, ITEM, ADMIN)

    assert result.kind == KIND_REFUSED
    assert result.message == (
        "This item changed again in v3. Undo the change in v3 instead."
    )
    assert len(list_versions(db_path)) == 3  # nothing saved


def test_undo_of_an_added_rule_removes_it_and_of_a_deleted_rule_brings_it_back(
    db_path, published_rulebook, seed_rulebook
):
    base = get_active_version(db_path).rulebook
    new_id = next_rule_id(db_path, base.rules[0].kind)
    extra = base.rules[0].model_copy(update={"rule_id": new_id, "title": "Extra rule"})
    save(db_path, base.model_copy(update={"rules": [*base.rules, extra]}), "Add a rule")
    assert undo_item(db_path, 2, f"rules[{new_id}]", ADMIN).kind == KIND_UNDONE
    assert rule(get_active_version(db_path), new_id) is None

    now = get_active_version(db_path).rulebook
    gone = now.model_copy(update={"rules": [r for r in now.rules if r.rule_id != RULE]})
    save(db_path, gone, "Delete a rule")
    assert rule(get_active_version(db_path)) is None
    undone = undo_item(db_path, 4, ITEM, ADMIN)

    assert undone.kind == KIND_UNDONE
    assert rule(get_active_version(db_path)).why == rule(published_rulebook).why


def test_undo_twice_or_of_an_unknown_item_is_refused_without_a_version(
    db_path, published_rulebook, seed_rulebook
):
    two_changes(db_path, seed_rulebook)
    assert undo_item(db_path, 2, ITEM, ADMIN).kind == KIND_UNDONE

    again = undo_item(db_path, 2, ITEM, ADMIN)

    assert again.kind == KIND_REFUSED  # the active rulebook already has the old value
    assert undo_item(db_path, 9, ITEM, ADMIN).kind == KIND_REFUSED
    assert len(list_versions(db_path)) == 3
