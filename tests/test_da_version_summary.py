"""G12 V1: the version summary has one line per area, up to 8, then "and N more"."""

from agents.da_admin_diff import RulebookDiff
from agents.da_version_summary import summary_lines


def test_three_areas_give_three_lines():  # G12-7
    diff = RulebookDiff(
        added={"rules[CV-PY-099].why": "x"},
        removed={"charter.purpose": "old"},
        changed={"policy.build_max_rounds": (3, 4)},
    )

    lines = summary_lines(diff)

    assert len(lines) == 3
    assert any(line.startswith("Coding standards: 1 added") for line in lines)
    assert not any(line.startswith(("+", "-", "−")) for line in lines)


def test_lines_over_the_cap_end_with_and_n_more(monkeypatch):
    # Only six areas exist, so lower the cap to reach the cut.
    monkeypatch.setattr("agents.da_version_summary.MAX_SUMMARY_LINES", 1)
    diff = RulebookDiff(changed={"charter.purpose": ("a", "b"), "policy.build_max_rounds": (3, 4)})

    lines = summary_lines(diff)

    assert len(lines) == 2 and lines[-1] == "and 1 more"


def test_empty_diff_gives_no_lines():
    assert summary_lines(RulebookDiff()) == []
