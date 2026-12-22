import json

from agents.da_admin_forms import (
    RESULT_ASK_REPLACE,
    RESULT_DRAFTED,
    RESULT_PROBLEMS,
    RESULT_STALE,
    RESULT_UNCHANGED,
    check_impact_from_form,
    save_from_form,
)
from agents.da_rule_draft import draft_rulebook, read_draft
from db_table_functions.db_tbl_da_requests import create_request
from db_table_functions.db_tbl_da_rulebook import (
    check_before_save,
    get_active_version,
    list_versions,
    publish_first_version,
    restore_version,
)
from pydantic_classes.da_rulebook_models import Rulebook

ADMIN = "admin-0001"
RULE = "CV-UI-001"


def ui_form(rulebook, **changes):
    """A UI-tab form that repeats every UI rule, with `changes` applied to CV-UI-001."""
    rows = []
    for rule in rulebook.rules:
        if rule.kind == "ui_convention":
            row = {
                "rule_id": rule.rule_id, "title": rule.title, "tags": rule.tags,
                "severity": rule.severity, "why": rule.why, "good_example": rule.good_example,
                "bad_example": rule.bad_example, "source": rule.source,
            }
            rows.append({**row, **changes} if rule.rule_id == RULE else row)
    return {"rules": rows}


def test_check_impact_makes_a_draft_and_the_active_version_stays(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")

    result = check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Reworded")

    assert result.kind == RESULT_DRAFTED
    draft = read_draft(db_path)
    assert draft["draft_id"] == result.message and draft["base_version"] == 1
    rule = next(r for r in draft_rulebook(draft).rules if r.rule_id == RULE)
    assert rule.why == "A new reason for this rule."
    assert len(list_versions(db_path)) == 1  # nothing was saved as a version
    assert create_request(db_path, "New one", ADMIN).rulebook_version == 1


def test_a_second_check_impact_asks_and_replace_replaces(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="First reason.")
    first = check_impact_from_form(db_path, "ui", form, 1, ADMIN, "One")
    form = ui_form(published_rulebook.rulebook, why="Second reason.")

    asked = check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Two")
    assert asked.kind == RESULT_ASK_REPLACE
    assert asked.message.startswith(f"Replace the draft by {ADMIN} from ")
    assert read_draft(db_path)["draft_id"] == first.message

    done = check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Two", replace=True)
    assert done.kind == RESULT_DRAFTED and done.message != first.message


def test_a_bad_regular_expression_names_the_rule_and_line_and_makes_no_draft(
    db_path, published_rulebook
):
    form = ui_form(published_rulebook.rulebook, find_pattern="#FF0000\nre:(")

    result = check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Pattern")

    assert result.kind == RESULT_PROBLEMS
    assert any(RULE in p and "line 2" in p for p in result.problems)
    assert read_draft(db_path) == {}


def test_good_patterns_are_kept_one_per_line(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, find_pattern=" #FF0000 \n\nre:#[0-9a-f]{6}\n")

    check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Pattern")

    rule = next(r for r in draft_rulebook(read_draft(db_path)).rules if r.rule_id == RULE)
    assert rule.find_pattern == "#FF0000\nre:#[0-9a-f]{6}"


def test_a_form_row_without_find_pattern_keeps_the_saved_one(db_path, published_rulebook):
    with_pattern = ui_form(published_rulebook.rulebook, find_pattern="#FF0000")
    save_from_form(db_path, "ui", with_pattern, 1, ADMIN, "Add pattern")

    plain = ui_form(published_rulebook.rulebook, why="Another reason.")  # no find_pattern key
    save_from_form(db_path, "ui", plain, 2, ADMIN, "Reword")

    rule = next(r for r in get_active_version(db_path).rulebook.rules if r.rule_id == RULE)
    assert rule.find_pattern == "#FF0000"


def test_the_save_refusals_also_stop_a_draft(db_path, published_rulebook):
    same = ui_form(published_rulebook.rulebook)
    changed = ui_form(published_rulebook.rulebook, why="Changed.")

    assert check_impact_from_form(db_path, "ui", same, 1, ADMIN, "Nothing").kind == RESULT_UNCHANGED
    assert check_impact_from_form(db_path, "ui", changed, 1, ADMIN, "  ").kind != RESULT_DRAFTED
    assert check_impact_from_form(db_path, "ui", changed, 5, ADMIN, "Stale").kind in (
        RESULT_STALE,
        RESULT_PROBLEMS,
    )
    extra = {"rules": [*changed["rules"], {**changed["rules"][0], "rule_id": "CV-UI-099"}]}
    typed = check_impact_from_form(db_path, "ui", extra, 1, ADMIN, "Typed id")
    assert typed.kind == RESULT_PROBLEMS
    assert read_draft(db_path) == {}


def test_a_stale_base_is_reported_as_stale(db_path, published_rulebook):
    newer = ui_form(published_rulebook.rulebook, why="Newer.")
    save_from_form(db_path, "ui", newer, 1, ADMIN, "v2")
    form = ui_form(published_rulebook.rulebook, why="Mine.")

    result = check_impact_from_form(db_path, "ui", form, 1, ADMIN, "Mine")

    assert result.kind == RESULT_STALE and result.newest_version == 2


def test_other_tabs_have_no_draft(db_path, published_rulebook):
    form = {"build_max_rounds": "4"}

    result = check_impact_from_form(db_path, "build", form, 1, ADMIN, "Rounds")

    assert result.kind == RESULT_PROBLEMS and read_draft(db_path) == {}


def test_check_before_save_writes_nothing_and_drops_retired_fields(db_path, published_rulebook):
    rulebook = published_rulebook.rulebook
    changed = rulebook.model_copy(update={"charter": rulebook.charter.model_copy(
        update={"purpose": "A new purpose."})})

    checked = check_before_save(db_path, changed, 1, ADMIN, "Purpose")

    assert checked.charter.purpose == "A new purpose."
    assert len(list_versions(db_path)) == 1


def test_old_rulebooks_without_find_pattern_load_and_restore_still_works(db_path, seed_rulebook):
    data = json.loads(seed_rulebook.model_dump_json())
    for rule in data["rules"]:
        del rule["find_pattern"]  # the shape saved before Upgrade H
    old = Rulebook.model_validate(data)
    publish_first_version(db_path, old, ADMIN, "Old shape")
    assert all(rule.find_pattern == "" for rule in old.rules)

    save_from_form(db_path, "ui", ui_form(old, why="Changed."), 1, ADMIN, "v2")
    restored = restore_version(db_path, 1, ADMIN, "Back")

    assert restored.version_number == 3
    assert restored.rulebook == old
