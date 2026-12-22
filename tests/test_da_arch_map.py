"""Upgrade I step 2: map checks (M1), label compare (R3), rules text (R4), old charters load."""

import pytest

from agents.da_admin_diff import flatten_rulebook
from agents.da_arch_demo import DEMO_RULES, DEMO_SVG
from agents.da_arch_map import (
    HAS_DOCTYPE,
    NOT_SVG_NAME,
    NOT_SVG_ROOT,
    NOT_UTF8,
    NOT_XML,
    TOO_BIG,
    check_svg,
    compare_labels,
    find_arch_problems,
    map_labels,
    rules_text,
    token_estimate,
)
from pydantic_classes.da_rulebook_models import ArchAllowedCall, ArchRules, Charter

GOOD = DEMO_SVG.encode("utf-8")


def test_a_good_map_passes():
    assert check_svg(GOOD) == ""


@pytest.mark.parametrize(
    ("raw", "name", "message"),
    [
        (b'<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>', "a.svg", HAS_DOCTYPE),
        (GOOD, "a.png", NOT_SVG_NAME),
        (b"x" * (5 * 1024 * 1024 + 1), "a.svg", TOO_BIG),
        (b"\xff\xfe<svg/>", "a.svg", NOT_UTF8),
        (b"<svg><oops></svg>", "a.svg", NOT_XML),
        (b"<html/>", "a.svg", NOT_SVG_ROOT),
    ],
    ids=["doctype", "wrong_name", "six_mb", "not_utf8", "bad_xml", "not_svg_root"],
)
def test_each_refusal_has_its_plain_message(raw, name, message):
    assert check_svg(raw, name) == message


def test_utf16_text_cannot_hide_a_doctype_from_the_byte_check():
    raw = '<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>'.encode("utf-16-le")
    assert check_svg(raw, "a.svg") == NOT_UTF8


def test_size_and_doctype_are_checked_before_any_parsing():
    # Not valid XML, but the DOCTYPE message wins: the file is never parsed.
    assert check_svg(b"<!DOCTYPE x [<!ENTITY a 'b'>]><svg", "a.svg") == HAS_DOCTYPE


def test_the_label_compare_lists_both_sides():
    extra = DEMO_SVG.replace("</svg>", '<text x="1" y="1">Mystery box</text></svg>')
    unused = DEMO_RULES.components[0].model_copy(update={"name": "Unused"})
    rules = DEMO_RULES.model_copy(update={"components": [*DEMO_RULES.components, unused]})

    in_map_only, in_rules_only = compare_labels(extra, rules)

    assert in_map_only == ["Mystery box"]
    assert in_rules_only == ["Unused"]
    assert map_labels(DEMO_SVG) == ["Loan screen", "Loan service", "Loan store", "Partner link"]


def test_the_rules_text_is_short_and_has_every_allowed_call():
    text = rules_text(DEMO_RULES)

    assert token_estimate(text) < 600
    for call in DEMO_RULES.allowed_calls:
        assert f"{call.from_layer} to {call.to_layer}" in text
    assert "Calls to requests only through Partner link" in text
    assert "<svg" not in text


def test_the_demo_rules_have_no_problems_and_bad_ones_are_named():
    assert find_arch_problems(DEMO_RULES) == []
    bad = ArchRules(
        layers=DEMO_RULES.layers,
        allowed_calls=[ArchAllowedCall(from_layer="L1", to_layer="L9")],
    )
    assert find_arch_problems(bad) == ["Allowed call L1 to L9: no layer L9."]


def test_an_old_charter_without_the_new_fields_loads_and_diff_uses_a_fingerprint(
    published_rulebook,
):
    data = published_rulebook.rulebook.charter.model_dump()
    for name in ("arch_map", "arch_map_by", "arch_map_at", "arch_rules"):
        data.pop(name)
    charter = Charter.model_validate(data)
    assert charter.arch_map == "" and charter.arch_rules == ArchRules()

    rulebook = published_rulebook.rulebook.model_copy(
        update={"charter": charter.model_copy(update={"arch_map": DEMO_SVG})}
    )
    shown = flatten_rulebook(rulebook)["charter.arch_map"]
    assert shown.startswith("Architecture map (") and "<svg" not in shown
