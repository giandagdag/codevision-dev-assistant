from agents.da_rule_impact import HUB_MIN
from agents.da_rule_impact_ai import COULD_NOT_CHECK
from agents.da_rule_impact_risk import (
    HIGH,
    LOGIC,
    LOOKS,
    LOW,
    MEDIUM,
    estimate,
    hours_for,
    kind_of_change,
    module_rows,
    risk_for,
    users_of,
)
from pydantic_classes.da_rulebook_models import FlagReviewZone


def graph_with_users(target: str, count: int) -> dict:
    """A made-up graph: `count` modules import `target`."""
    files = {f"{target}.py": {"module": target, "edges": []}}
    for n in range(count):
        files[f"u{n}.py"] = {"module": f"u{n}", "edges": [["imports", f"u{n}", target]]}
    return {"files": files}


def test_h12_logic_with_six_users_is_high_with_its_reason():
    assert risk_for(LOGIC, 6) == (HIGH, "Logic change, used by 6 modules")
    assert risk_for(LOOKS, 1) == (LOW, "Looks change, used by 1 module")


def test_logic_is_never_low_and_looks_with_hubs_is_medium():
    assert risk_for(LOGIC, 0)[0] == MEDIUM
    assert risk_for(LOOKS, HUB_MIN)[0] == MEDIUM
    assert risk_for(LOOKS, HUB_MIN - 1)[0] == LOW


def test_h13_a_flag_review_zone_is_high_whatever_the_change():
    risk, reason = risk_for(LOOKS, 0, zone="Payments")

    assert risk == HIGH and "Payments" in reason


def test_kinds_follow_the_rule_kind():
    assert kind_of_change("ui_convention") == LOOKS
    assert kind_of_change("judgement") == LOGIC


def test_hours_round_up_to_half_hours():
    assert [hours_for(m) for m in (1, 30, 31, 90, 91)] == [0.5, 0.5, 1.0, 1.5, 2.0]


def test_users_come_from_the_graph_and_no_graph_means_zero():
    graph = graph_with_users("core", 3)

    assert users_of(graph, "core.py") == (3, 3)
    assert users_of(None, "core.py") == (0, 0)


def test_module_rows_join_scans_risk_and_estimate(seed_rulebook):
    rulebook = seed_rulebook.model_copy(
        update={
            "policy": seed_rulebook.policy.model_copy(
                update={
                    "flag_review_zones": [
                        FlagReviewZone(name="Ledger", description="d", path_patterns=["z/*"])
                    ]
                }
            )
        }
    )
    ui = next(r.rule_id for r in rulebook.rules if r.kind == "ui_convention")
    report = {
        "rule_scans": [{"rule_id": ui, "how": "Exact", "modules": [
            {"module": "core.py", "hits": 2, "lines": [1, 2]},
            {"module": "z/pay.py", "hits": 1, "lines": [4]},
        ]}],
        "constant_scans": [], "library_scans": [],
    }
    ai = [{"rule_id": ui, "modules": [{"module": "b.py", "breaks": "yes", "lines": [3]}],
           "could_not_check": ["c.py"]}]  # fmt: skip

    made = module_rows(report, ai, graph_with_users("core", 6), rulebook)
    rows = {(r["module"], r["how"]): r for r in made}

    assert rows[("core.py", "Exact")]["risk"] == MEDIUM  # looks, 6 users
    assert rows[("z/pay.py", "Exact")]["risk"] == HIGH  # zone
    assert rows[("b.py", "AI estimate")]["risk"] == LOW
    unknown = rows[("c.py", COULD_NOT_CHECK)]
    assert unknown["risk"] == "" and unknown["hours"] == 0.0
    totals = estimate(list(rows.values()))
    assert totals["modules"] == 3 and totals["lines"] == 4 and totals["high"] == 1
    assert totals["hours"] == hours_for(3 * 15 + 4 * 5)
