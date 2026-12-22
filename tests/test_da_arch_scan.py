"""Upgrade I step 6: placement and the break scan (A1). Demo Harbour Loans rules only."""

from agents.da_arch_demo import DEMO_RULES
from agents.da_arch_scan import place_module, scan_breaks
from pydantic_classes.da_rulebook_models import ArchComponent, ArchRules

FILES = {
    "screens/loan_screen.py": "from services.loan_service import quote\n",
    "services/loan_service.py": "from data.loan_store import load\nimport requests\n",
    "data/loan_store.py": "def load():\n    return []\n",
    "links/partner_link.py": "import requests\nURL = 'https://partner.example/api'\n",
    "misc/tool.py": "import data.loan_store\n",
}


def test_placement_by_pattern_by_capability_and_unplaced():
    assert place_module("services/x.py", DEMO_RULES).name == "Loan service"
    assert place_module("other/x.py", DEMO_RULES) is None
    by_capability = {"Loans": ["other/x.py"]}
    rules = ArchRules(components=[ArchComponent(name="Box", layer_id="L1", capabilities=["Loans"])])
    assert place_module("other/x.py", rules, by_capability).name == "Box"
    assert place_module("other/y.py", rules, by_capability) is None


def test_first_component_in_table_order_wins():
    rules = ArchRules(
        components=[
            ArchComponent(name="First", layer_id="L1", path_patterns=["a/*"]),
            ArchComponent(name="Second", layer_id="L1", path_patterns=["a/*"]),
        ]
    )
    assert place_module("a/x.py", rules).name == "First"


def test_an_allowed_call_is_no_break_and_a_forbidden_one_has_its_line():
    files = {**FILES, "screens/loan_screen.py": "x = 1\nfrom data.loan_store import load\n"}

    result = scan_breaks(files, DEMO_RULES)

    layer = [b for b in result.breaks if b.rule.endswith("is not an allowed call")]
    assert [(b.file, b.line, b.from_component, b.to_component) for b in layer] == [
        ("screens/loan_screen.py", 2, "Loan screen", "Loan store")
    ]
    assert (layer[0].from_layer, layer[0].to_layer) == ("L0", "L2")


def test_the_demo_files_break_only_the_gateway_and_the_unplaced_call_is_counted():
    result = scan_breaks(FILES, DEMO_RULES)

    # the service imports requests (only Partner link may); the unplaced tool's call is skipped
    assert [(b.file, b.line, b.to_component) for b in result.breaks] == [
        ("services/loan_service.py", 2, "requests")
    ]
    assert result.breaks[0].from_component == "Loan service"
    assert (result.placed, result.not_placed, result.unplaced_pairs) == (4, 1, 1)


def test_a_gateway_written_as_a_url_prefix_finds_the_string():
    files = {"services/loan_service.py": "go('https://partner.example/api/x')\n"}
    rules = DEMO_RULES.model_copy(
        update={"gateway_rules": [DEMO_RULES.gateway_rules[0].model_copy(
            update={"external": "https://partner.example"}
        )]}
    )

    result = scan_breaks(files, rules)

    assert [(b.file, b.line) for b in result.breaks] == [("services/loan_service.py", 1)]


def test_a_file_that_does_not_parse_is_skipped_and_counted():
    result = scan_breaks({"services/bad.py": "def (:\n"}, DEMO_RULES)

    assert result.skipped_files == 1 and result.breaks == []


def test_no_rules_gives_an_empty_result():
    result = scan_breaks(FILES, ArchRules())

    assert result.breaks == [] and result.placed == 0
