"""Upgrade I step 5: architecture rules save at once with the charter (R1, R2, R3, R5, option A)."""

from agents.da_admin_diff import diff_rulebooks
from agents.da_admin_forms import RESULT_PROBLEMS, RESULT_SAVED, save_from_form
from agents.da_arch_demo import DEMO_RULES, DEMO_SVG
from agents.da_version_summary import summary_lines
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from layouts.da_admin_page import charter_view
from tests.test_da_arch_map_save import upload
from tests.test_da_check_impact import ADMIN

NOTE = "Set the architecture rules"


def rows_of(items) -> list[dict]:
    """The demo rules as form rows (list cells as one item per line, as the screen sends them)."""
    return [
        {k: "\n".join(v) if isinstance(v, list) else v for k, v in item.model_dump().items()}
        for item in items
    ]


def demo_form() -> dict:
    return {
        "arch_layers": rows_of(DEMO_RULES.layers),
        "arch_components": rows_of(DEMO_RULES.components),
        "arch_calls": rows_of(DEMO_RULES.allowed_calls),
        "arch_gateway": rows_of(DEMO_RULES.gateway_rules),
    }


def test_the_rules_save_at_once_as_one_version(db_path, published_rulebook):
    result = save_from_form(db_path, "charter", demo_form(), 1, ADMIN, NOTE)

    assert result.kind == RESULT_SAVED
    assert len(list_versions(db_path)) == 2  # no draft, no Publish
    assert get_active_version(db_path).rulebook.charter.arch_rules == DEMO_RULES


def test_an_empty_row_is_dropped_and_an_untouched_form_changes_nothing(db_path, published_rulebook):
    form = demo_form()
    save_from_form(db_path, "charter", form, 1, ADMIN, NOTE)
    form["arch_layers"].append({"layer_id": "", "name": "", "owns": ""})

    again = save_from_form(db_path, "charter", form, 2, ADMIN, NOTE)

    assert again.kind == "unchanged"


def test_problems_in_the_rules_refuse_the_save(db_path, published_rulebook):
    form = demo_form()
    form["arch_calls"].append({"from_layer": "L1", "to_layer": "L9"})

    result = save_from_form(db_path, "charter", form, 1, ADMIN, NOTE)

    assert result.kind == RESULT_PROBLEMS
    assert any("L9" in line for line in result.problems)
    assert len(list_versions(db_path)) == 1


def test_ui_4_an_extra_map_label_only_warns(db_path, published_rulebook):
    svg = DEMO_SVG.replace("</svg>", '<text x="1" y="1">Mystery box</text></svg>')
    form = {**demo_form(), **upload(svg.encode())}
    form["arch_components"] = form["arch_components"][:3]  # Partner link only in the map
    form["arch_gateway"] = []  # its gateway rule named that component

    result = save_from_form(db_path, "charter", form, 1, ADMIN, NOTE)

    assert result.kind == RESULT_SAVED
    assert "In the map but not in the rules: Partner link, Mystery box" in result.warnings


def test_no_warning_without_rules_or_without_a_map(db_path, published_rulebook):
    only_map = upload(DEMO_SVG.encode())
    assert save_from_form(db_path, "charter", only_map, 1, ADMIN, NOTE).warnings == []
    # the map from v2 is kept and names all four components, so the match is clean
    assert save_from_form(db_path, "charter", demo_form(), 2, ADMIN, NOTE).warnings == []


def test_r5_rule_changes_are_listed_in_the_version_summary(db_path, published_rulebook):
    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, NOTE)
    form = demo_form()
    form["arch_calls"] = form["arch_calls"][:2]  # one allowed call deleted
    form["arch_layers"][0]["owns"] = "Screens only"
    save_from_form(db_path, "charter", form, 2, ADMIN, "Tightened the rules")
    versions = sorted(list_versions(db_path), key=lambda v: v.version_number)
    old, new = versions[1].rulebook, versions[2].rulebook

    lines = summary_lines(diff_rulebooks(old, new))

    assert len(lines) == 1 and lines[0].startswith("Project charter: ")
    assert "removed" in lines[0] and "1 changed" in lines[0]
    assert "L1 to L3" in lines[0] and "Screens" in lines[0]


def test_the_charter_page_shows_the_rules_tables_in_edit_mode(db_path, published_rulebook):
    save_from_form(db_path, "charter", demo_form(), 1, ADMIN, NOTE)
    version = get_active_version(db_path)

    text = str(charter_view(version, editable=True))

    for heading in ("Architecture rules", "Layers", "Components", "Allowed calls", "Gateway rules"):
        assert heading in text
    assert "arch_gateway" in text and "Partner link" in text
    assert "Not set. An Admin can add layers" in str(charter_view(_without_rules(version)))


def _without_rules(version):
    from pydantic_classes.da_rulebook_models import ArchRules

    charter = version.rulebook.charter.model_copy(update={"arch_rules": ArchRules()})
    return version.model_copy(
        update={"rulebook": version.rulebook.model_copy(update={"charter": charter})}
    )
