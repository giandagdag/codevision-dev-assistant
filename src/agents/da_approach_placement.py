"""Upgrade I B1/B5: "Where this goes" for each planned file. Pure functions, no AI call here.

The rules always come from the rulebook version the request is pinned to, never the active one.
With no rules every function here does nothing, so a build with no rules behaves as before (UI-9).
"""

from agents.da_admin_modules import modules_by_capability
from agents.da_approach_checks import normalise_path
from agents.da_arch_map import rules_text
from agents.da_arch_scan import place_module, scan_key
from pydantic_classes.da_approach_models import ApproachReply, ApproachVersion, PlannedFile
from pydantic_classes.da_rulebook_models import ArchRules, Policy

NO_RULES_LINE = "Where this goes: no architecture rules yet"
BEFORE_UPGRADE_LINE = "Where this goes: not agreed (request made before Upgrade I)"
AGREED_LINE = "Where this goes: choose a component for each file below"
NOT_SET = "Not set"


def placement_prompt_lines(rules: ArchRules) -> str:
    """The R4 rules text plus the component names and one instruction. "" with no rules, so the
    prompt stays byte for byte as before."""
    if not rules.components:
        return ""
    names = ", ".join(component.name for component in rules.components)
    return (
        "\n\n## Architecture rules\n\n"
        f"{rules_text(rules)}\n"
        f"Components: {names}\n"
        'For every file in "files" add "component" (exactly one of the component names above) '
        'and "component_reason" (one short line why).\n'
    )


def clean_components(reply: ApproachReply, rules: ArchRules) -> ApproachReply:
    """Blank a component name the rules do not have. Never trust the AI. With no rules every
    component and reason is blanked."""
    known = {component.name for component in rules.components}
    files = [
        item
        if item.component in known
        else item.model_copy(update={"component": "", "component_reason": ""})
        for item in reply.files
    ]
    return reply.model_copy(update={"files": files})


def chosen_component(
    item: PlannedFile,
    placements: dict[str, str],
    rules: ArchRules,
    by_capability: dict[str, list[str]] | None = None,
    new_program: bool = True,
) -> str:
    """The developer's choice, else (enhance, A1) where the module lives, else the planner's."""
    if placements.get(item.path):
        return placements[item.path]
    if not new_program and item.action == "modify":
        # rules and capability lists use the source folder form (agents/x.py), not src/agents/x.py
        placed = place_module(scan_key(normalise_path(item.path)), rules, by_capability)
        if placed:
            return placed.name
    return item.component


def resolved_placements(
    approach: ApproachVersion,
    state_placements: dict[str, str],
    rules: ArchRules,
    policy: Policy,
    new_program: bool,
) -> dict[str, str]:
    """Path (as the plan saved it, already normalised) -> component name for every planned file.
    Empty with no rules. The one place that applies `chosen_component` (screen and build use it)."""
    if not rules.components:
        return {}
    paths = [normalise_path(item.path) for item in approach.plan.files]
    by_capability = modules_by_capability(policy.capabilities, [scan_key(p) for p in paths])
    return {
        normalise_path(item.path): chosen_component(
            item, state_placements, rules, by_capability, new_program
        )
        for item in approach.plan.files
    }


def where_line(pinned_rules: ArchRules, active_rules: ArchRules) -> str:
    """The B5 line above the file table. A pinned version with rules but a blank AI pick is not
    "before Upgrade I": each file then shows "Not set"."""
    if not pinned_rules.components:
        return BEFORE_UPGRADE_LINE if active_rules.components else NO_RULES_LINE
    return AGREED_LINE
