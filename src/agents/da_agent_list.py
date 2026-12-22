"""G30 Y3, Y4, Y7, Y8, Y9: the agent list entries that a round adds or changes (A13).

Kept apart from `da_agent_yaml` because it needs `da_agent_state` (agent names), which imports that
file. Without PyYAML the list cannot be read: nothing is checked here (Y2 already warns).
"""

import ast

from agents import da_agent_yaml
from agents.da_agent_state import agent_entries, agents_using_step, dotted_module
from agents.da_agent_yaml import YamlLoadError, YamlMissing
from agents.da_approach_checks import matches_any, normalise_path
from pydantic_classes.da_rulebook_models import Policy


def _needs(entry: dict, policy: Policy) -> list[str]:
    value = entry.get(policy.agent_prereq_field)
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value] if isinstance(value, list) else []


def _classes(text: str) -> set[str] | None:
    try:
        tree = ast.parse(text)
    except SyntaxError:  # A1 reports it
        return None
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}


def _reads_of(tree: ast.AST, names: set[str]) -> set[str]:
    """Agent names a step file reads: `x["step_results"]["NAME"]` or `.get("NAME"`."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            found.add(str(node.slice.value))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr == "get" and node.args
              and isinstance(node.args[0], ast.Constant)):
            found.add(str(node.args[0].value))
    return found & names


def _section_problem(list_text: str, policy: Policy) -> list[str]:
    try:
        data = da_agent_yaml.load_yaml_text(list_text)
    except (YamlMissing, YamlLoadError):
        return []
    section = data.get(policy.agent_list_section) if isinstance(data, dict) else None
    if isinstance(section, dict):
        return []
    return [f"The agent list needs one top-level section `{policy.agent_list_section}` "
            "whose keys are the agent names."]


def agent_list_checks(
    files: dict[str, str], extra: dict[str, str], start_texts: dict[str, str], policy: Policy
) -> tuple[list[str], list[str]]:
    """(problems, warnings) as plain texts for the agent list file, when this round changes it.

    `files` is the round, `extra` the workspace and earlier rounds, `start_texts` the text at the
    start of the run (Y9: an entry equal to its start version is never flagged)."""
    by_path = {normalise_path(p): t for p, t in (extra | files).items()}
    in_round = {normalise_path(p): t for p, t in files.items()}
    list_path = normalise_path(policy.agent_list_file)
    flows = [p for p in in_round if matches_any(p.lower(), policy.agent_workflow_files)]
    if list_path not in in_round or not (flows or any(
            matches_any(p.lower(), policy.agent_workflow_files) for p in by_path)):
        return [], []
    text = in_round[list_path]
    problems = _section_problem(text, policy)
    entries = agent_entries(text, policy)
    if problems or not entries:
        return problems, []
    start = {normalise_path(p): t for p, t in start_texts.items()}
    old = agent_entries(start.get(list_path, ""), policy)
    changed = {n for n, e in entries.items() if e != old.get(n)}
    warnings: list[str] = []
    for flow in flows:  # Y3: the workflow in this round has an entry
        if not any(e.get(policy.agent_module_field) == dotted_module(flow)
                   for e in entries.values()):
            problems.append(f"The agent list has no entry whose {policy.agent_module_field} "
                            f"is {dotted_module(flow)}.")
    for name in sorted(changed):
        entry = entries[name]
        problems += [f"{name} is missing the field {field}."
                     for field in policy.agent_required_fields if field not in entry]
        problems += _class_problem(name, entry, by_path, policy)
    problems += _prereq_problems(entries, changed, policy)
    warnings += _disabled_warnings(entries, old, changed, policy)
    problems += _read_problems(in_round | by_path, in_round, entries, changed, policy)
    return problems, warnings


def _class_problem(name: str, entry: dict, by_path: dict[str, str], policy: Policy) -> list[str]:
    """Y7: the Class field names a class that the Module file defines."""
    module, cls = entry.get(policy.agent_module_field), entry.get(policy.agent_class_field)
    if not isinstance(module, str) or not isinstance(cls, str):
        return []
    path = "src/" + module.replace(".", "/") + ".py"
    classes = _classes(by_path[path]) if path in by_path else None
    if classes is None or cls in classes:  # file not available or broken: nothing to say
        return []
    return [f"The agent list says class {cls} for {name}, but {path} has no class {cls}."]


def _prereq_problems(entries: dict[str, dict], changed: set[str], policy: Policy) -> list[str]:
    """Y8: every prerequisite of a changed entry is an agent in the list."""
    return [f"{name} needs {other}, which is not in the agent list."
            for name in sorted(changed) for other in _needs(entries[name], policy)
            if other not in entries]


def _disabled_warnings(
    entries: dict[str, dict], old: dict[str, dict], changed: set[str], policy: Policy
) -> list[str]:
    """Y8: an enabled agent needs a switched-off one. Either side may be what the round changed."""
    off = policy.agent_enabled_field
    notes: list[str] = []
    for name, entry in sorted(entries.items()):
        if entry.get(off) is False:
            continue
        for other in _needs(entry, policy):
            if other in entries and entries[other].get(off) is False and (
                    name in changed or other in changed or other not in old):
                notes.append(f"{name} needs {other}, which is switched off.")
    return notes


def _read_problems(
    texts: dict[str, str], in_round: dict[str, str], entries: dict[str, dict],
    changed: set[str], policy: Policy
) -> list[str]:
    """Y4: a step file in the round reads another agent's results, so the entry must list it."""
    problems: list[str] = []
    for path, text in in_round.items():
        if not matches_any(path.lower(), policy.agent_step_files):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        agents = agents_using_step(path, texts, entries, policy)
        if len(agents) != 1:
            continue
        (agent,) = agents
        if agent not in changed:
            continue
        listed = _needs(entries[agent], policy)
        problems += [
            f"{agent} reads {other} results, so list {other} under {policy.agent_prereq_field}."
            for other in sorted(_reads_of(tree, set(entries)) - {agent})
            if other not in listed
        ]
    return problems
