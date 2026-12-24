"""Rule impact report: risk and estimate per module (Upgrade H, Part 3). Plain code, no AI.

Every risk comes with its reason in words. Logic is never LOW, because CodeVision has no automated
tests. The hours are a rough guide and the report says so.
"""

import math

from agents.da_agent_links_store import links_of
from agents.da_approach_checks import matches_any, normalise_path
from agents.da_code_graph import file_module
from agents.da_code_impact_graph import impact_of, who_uses
from agents.da_rule_impact import (
    HOW_EXACT,
    HUB_MIN,
    LOGIC_MIN_PER_HIT,
    LOOKS_MIN_PER_HIT,
    MIN_PER_MODULE,
)
from agents.da_rule_impact_ai import COULD_NOT_CHECK, HOW_AI
from pydantic_classes.da_rulebook_models import Rulebook

LOOKS, LOGIC = "looks", "logic"
LOW, MEDIUM, HIGH = "LOW", "MEDIUM", "HIGH"


def kind_of_change(rule_kind: str) -> str:
    """R1: UI conventions and brand constants are looks; judgement rules and libraries are logic."""
    return LOOKS if rule_kind == "ui_convention" else LOGIC


def zone_of(rulebook: Rulebook, path: str) -> str:
    """The first flag-for-review zone the module path falls in, or "". Never-generate zones have
    no path patterns, so only the flag-for-review zones can be matched here."""
    lower = normalise_path(path).lower()
    for zone in rulebook.policy.flag_review_zones:
        if matches_any(lower, zone.path_patterns):
            return zone.name
    return ""


def users_of(graph: dict | None, path: str) -> tuple[int, int]:
    """R2: modules that use this module directly, and the 2-level total."""
    if graph is None:
        return 0, 0
    module = file_module(path)
    return len(who_uses(graph, module)), len(impact_of(graph, module))


def _count_word(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def risk_for(change_kind: str, users: int, zone: str = "", agents: int = 0) -> tuple[str, str]:
    """R3: (LOW / MEDIUM / HIGH, reason in words). `agents` (G31 V5) read the module's results
    directly, so they count as users; the reason names them only when there are any."""
    word = "Logic" if change_kind == LOGIC else "Looks"
    reason = f"{word} change, used by {_count_word(users, 'module')}"
    if agents:
        reason += f" and {_count_word(agents, 'agent')}"
    widely = users + agents >= HUB_MIN
    if zone:
        return HIGH, f"{reason}; in the flag-for-review zone {zone}"
    if change_kind == LOGIC:
        return (HIGH if widely else MEDIUM), reason
    return (MEDIUM if widely else LOW), reason


def hours_for(minutes: int) -> float:
    """R4: minutes as hours, rounded up to the next half hour."""
    return math.ceil(minutes / 30) / 2


def minutes_for(change_kind: str, hits: int) -> int:
    per_hit = LOGIC_MIN_PER_HIT if change_kind == LOGIC else LOOKS_MIN_PER_HIT
    return hits * per_hit + MIN_PER_MODULE


def module_rows(
    report: dict, ai_results: list[dict], graph: dict | None, rulebook: Rulebook,
    agent_links: dict | None = None,
) -> list[dict]:  # fmt: skip
    """One row per (module, rule or item) from the exact scans and the AI check.

    Row: module, item, hits, lines, how, kind, users, users_2_levels, risk, reason, hours. With
    agent links (G31 V5) also agent_readers: how many agents read the module's results.
    A "Could not check" row has no risk and no hours: nothing is known about it."""
    kinds = {r.rule_id: kind_of_change(r.kind) for r in rulebook.rules}
    raw: list[tuple[str, str, str, dict]] = []  # (item, how, change kind, module entry)
    for scan in report["rule_scans"]:
        raw += [(scan["rule_id"], HOW_EXACT, kinds.get(scan["rule_id"], LOGIC), m)
                for m in scan["modules"]]
    for scan in report["constant_scans"]:
        raw += [(scan["name"], HOW_EXACT, LOOKS, m) for m in scan["typed_in"]]
    for scan in report["library_scans"]:
        raw += [(scan["name"], HOW_EXACT, LOGIC, m) for m in scan["modules"]]
    for result in ai_results:
        kind = kinds.get(result["rule_id"], LOGIC)
        raw += [(result["rule_id"], HOW_AI, kind, m) for m in result["modules"]]
        raw += [
            (result["rule_id"], COULD_NOT_CHECK, kind, {"module": p, "hits": 0, "lines": []})
            for p in result["could_not_check"]
        ]
    return [_row(item, how, kind, entry, graph, rulebook, agent_links)
            for item, how, kind, entry in raw]  # fmt: skip


def _row(
    item: str, how: str, kind: str, entry: dict, graph: dict | None, rulebook: Rulebook,
    agent_links: dict | None,
) -> dict:  # fmt: skip
    path = entry["module"]
    hits = entry.get("hits", len(entry["lines"]))  # an AI answer has line numbers, no count
    direct, total = users_of(graph, path)
    row = {
        "module": path, "item": item, "how": how, "kind": kind, "lines": entry["lines"],
        "hits": hits, "users": direct, "users_2_levels": total,
        "risk": "", "reason": "", "hours": 0.0,
    }
    agents = 0
    if agent_links and agent_links["agents"]:
        agents = len({link["reader"] for link in links_of(agent_links, path)[2]})
        row["agent_readers"] = agents
    if how != COULD_NOT_CHECK:
        row["risk"], row["reason"] = risk_for(kind, direct, zone_of(rulebook, path), agents)
        row["hours"] = hours_for(minutes_for(kind, hits))
    return row


def estimate(rows: list[dict]) -> dict:
    """R4: totals for the report. Lines to touch = hits; one AI build round per module."""
    checked = [r for r in rows if r["how"] != COULD_NOT_CHECK]
    minutes = sum(minutes_for(r["kind"], r["hits"]) for r in checked)
    return {
        "modules": len({r["module"] for r in checked}),
        "lines": sum(r["hits"] for r in checked),
        "hours": hours_for(minutes),
        "ai_rounds": len({r["module"] for r in checked}),
        "high": sum(1 for r in rows if r["risk"] == HIGH),
    }
