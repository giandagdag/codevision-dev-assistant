"""Fix G14 Z2: pin behaviour that G14 must not break and that no older test pins.

Every test passes on the untouched source. Upgrade H H-1 to H-23 are pinned by test_da_check_impact,
test_da_rule_draft, test_da_rule_impact*, test_da_rule_publish and test_da_admin_draft_screen;
G11 Find related by test_da_g11_*; G12 V/U by test_da_version_summary*. Mapping in the plan, Notes.
"""

from agents.da_admin_forms import (
    RESULT_PROBLEMS,
    RESULT_SAVED,
    check_impact_from_form,
    save_from_form,
)
from agents.da_find_related import find_related, result_line
from agents.da_rule_draft import read_draft
from db_table_functions.db_tbl_da_rulebook import list_versions
from tests.da_find_samples import CAPS, GRAPH, TAGS
from tests.test_da_check_impact import ADMIN, ui_form


def test_g14_3_a_tab_that_cannot_change_how_code_is_judged_has_no_draft(
    db_path, published_rulebook
):
    result = check_impact_from_form(db_path, "build", {}, 1, ADMIN, "A note about it")

    assert result.kind == RESULT_PROBLEMS
    assert result.problems == ["This tab saves at once; it has no draft."]
    assert read_draft(db_path) == {} and len(list_versions(db_path)) == 1


def test_save_on_the_ui_tab_makes_one_version_and_no_draft(db_path, published_rulebook):
    form = ui_form(published_rulebook.rulebook, why="A new reason for this rule.")

    result = save_from_form(db_path, "ui", form, 1, ADMIN, "Reworded the reason")

    assert result.kind == RESULT_SAVED and result.version_number == 2
    assert len(list_versions(db_path)) == 2 and read_draft(db_path) == {}


def test_find_related_keeps_its_four_keys_and_the_ran_line_words():
    result = find_related(GRAPH, TAGS, "Markdown", CAPS)

    assert {"line", "seeds", "candidates", "skipped"} <= set(result)
    assert result_line("Markdown", 7, 2) == (
        "Find related for Markdown: 7 suggestions, 2 programs skipped "
        "(they already have an open suggestion)."
    )
    assert result_line("Markdown", 1, 0) == "Find related for Markdown: 1 suggestion."
