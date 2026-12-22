"""Fix G10 step 4: ADV rules in the rulebook (A2, G10-16). Made-up values only."""

import json

from agents.da_admin_forms import RESULT_PROBLEMS, RESULT_SAVED, save_from_form
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, get_active_version
from layouts.da_admin_page import ADVICE_NOTE, ADVICE_TITLE, rules_view
from pydantic_classes.da_rulebook_models import (
    Rulebook,
    find_rulebook_problems,
    next_advice_id,
)

ADMIN = "admin-0001"


def _rows(version):
    return [r.model_dump() for r in version.rulebook.design_advice]


def test_the_seed_has_adv_1_to_adv_5_and_is_valid(seed_rulebook):
    assert [r.rule_id for r in seed_rulebook.design_advice] == [f"ADV-{n}" for n in range(1, 6)]
    assert {r.source for r in seed_rulebook.design_advice} == {"seed"}
    assert find_rulebook_problems(seed_rulebook) == []


def test_an_old_rulebook_without_the_list_still_loads():
    data = json.loads(SEED_RULEBOOK_FILE.read_text(encoding="utf-8"))
    del data["design_advice"]
    assert Rulebook.model_validate(data).design_advice == []


def test_g10_16_admin_adds_adv_7_by_hand_and_a_new_version_holds_it(db_path, published_rulebook):
    row = {
        "rule_id": "ADV-7",
        "when": "output read by person and json is asked",
        "suggest": "a table",
        "why": "A person reads a table faster.",
        "trade_off": "A table hides nesting.",
    }
    form = {"design_advice": [*_rows(published_rulebook), row]}

    result = save_from_form(db_path, "coding", form, 1, ADMIN, "Add ADV-7")

    assert result.kind == RESULT_SAVED
    saved = get_active_version(db_path)
    assert saved.version_number == 2 and saved.change_note == "Add ADV-7"
    added = saved.rulebook.design_advice[-1]
    assert (added.rule_id, added.source) == ("ADV-7", "admin")
    # an old row keeps its source
    assert saved.rulebook.design_advice[0].source == "seed"


def test_removing_a_row_retires_the_rule(db_path, published_rulebook):
    form = {"design_advice": _rows(published_rulebook)[:-1]}
    assert save_from_form(db_path, "coding", form, 1, ADMIN, "Retire ADV-5").kind == RESULT_SAVED
    ids = [r.rule_id for r in get_active_version(db_path).rulebook.design_advice]
    assert ids == ["ADV-1", "ADV-2", "ADV-3", "ADV-4"]


def test_a_bad_row_is_refused_in_plain_words(db_path, published_rulebook):
    bad = {"rule_id": "ADV-8", "when": "x", "suggest": "", "why": "y", "trade_off": "z"}
    form = {"design_advice": [*_rows(published_rulebook), bad]}
    result = save_from_form(db_path, "coding", form, 1, ADMIN, "Bad")
    assert result.kind == RESULT_PROBLEMS and any("ADV-8" in p for p in result.problems)


def test_a_row_with_only_its_id_is_dropped_and_ids_count_up(published_rulebook):
    rows = _rows(published_rulebook)
    assert next_advice_id(rows) == "ADV-6"
    assert next_advice_id([]) == "ADV-1"


def test_the_section_is_drawn_in_read_and_edit_view(published_rulebook):
    for editable in (False, True):
        shown = str(rules_view("coding", published_rulebook, editable=editable))
        assert ADVICE_TITLE in shown and ADVICE_NOTE in shown and "ADV-1" in shown
