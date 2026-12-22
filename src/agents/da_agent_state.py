"""G30 Part 2: who is the agent (W1) and what may its step file write to the shared state (A12).

The agent name comes from the agent list, never from a folder: one folder can hold several agents.
Plain `ast` code. Reading the agent list needs PyYAML through `load_yaml_text`; without it the
agent is "not found" and the state writes are not checked (a warning, never a fail).
"""

import ast
from pathlib import Path

from agents import da_agent_yaml
from agents.da_agent_yaml import YamlLoadError, YamlMissing
from agents.da_approach_checks import matches_any, normalise_path
from pydantic_classes.da_rulebook_models import Policy

NOT_FOUND = "Agent not found in the agent list, so state writes were not checked."


def dotted_module(path: str) -> str:
    """`src/harbour_flows/rate/flow_rate.py` -> `harbour_flows.rate.flow_rate`."""
    clean = normalise_path(path)
    clean = clean.removeprefix("src/").removesuffix(".py")
    return clean.replace("/", ".")


def agent_entries(list_text: str, policy: Policy) -> dict[str, dict]:
    """The agent list entries by name. Empty when the file cannot be read."""
    try:
        data = da_agent_yaml.load_yaml_text(list_text)  # by module, so a test can replace it
    except (YamlMissing, YamlLoadError):
        return {}
    section = data.get(policy.agent_list_section) if isinstance(data, dict) else None
    if not isinstance(section, dict):
        return {}
    return {str(name): entry for name, entry in section.items() if isinstance(entry, dict)}


def agent_for_module(dotted: str, entries: dict[str, dict], policy: Policy) -> str:
    """The agent whose Module field equals this dotted path ("" if none)."""
    for name, entry in entries.items():
        if entry.get(policy.agent_module_field) == dotted:
            return name
    return ""


def read_agent_files(reference: Path, policy: Policy) -> dict[str, str]:
    """The agent list and the workflow and step files of a CodeVision folder, by relative path."""
    found: dict[str, str] = {}
    for pattern in [policy.agent_list_file, *policy.agent_workflow_files, *policy.agent_step_files]:
        try:
            matches = list(reference.glob(pattern))
        except (ValueError, NotImplementedError):  # an empty or absolute setting
            continue
        for file in matches:
            if file.is_file():
                found[file.relative_to(reference).as_posix()] = file.read_text(
                    encoding="utf-8", errors="replace"
                )
    return found


def agent_lines(paths: list[str], texts: dict[str, str], policy: Policy) -> list[str]:
    """W1 on the Approach screen: "path: Agent: NAME (from the agent list)" per workflow and step
    file in the plan. A file whose agent is not clear gets no line."""
    entries = agent_entries(texts.get(policy.agent_list_file, ""), policy)
    lines: list[str] = []
    for path in paths:
        low = normalise_path(path).lower()
        if matches_any(low, policy.agent_workflow_files):
            names = {agent_for_module(dotted_module(path), entries, policy)} - {""}
        elif matches_any(low, policy.agent_step_files):
            names = agents_using_step(path, texts, entries, policy)
        else:
            continue
        if len(names) == 1:
            (name,) = names
            lines.append(f"{normalise_path(path)}: Agent: {name} (from the agent list)")
    return lines


def _imported_modules(tree: ast.AST) -> set[str]:
    """Every dotted name a file imports, with `from a.b import c` giving both `a.b` and `a.b.c`."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def agents_using_step(
    step_path: str, texts: dict[str, str], entries: dict[str, dict], policy: Policy
) -> set[str]:
    """The agents of the workflow files in `texts` that import this step file."""
    step = dotted_module(step_path)
    agents: set[str] = set()
    for path, text in texts.items():
        if not matches_any(normalise_path(path).lower(), policy.agent_workflow_files):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        if step in _imported_modules(tree):
            agent = agent_for_module(dotted_module(path), entries, policy)
            if agent:
                agents.add(agent)
    return agents


def _literal_keys(node: ast.AST) -> list[tuple[str, int]]:
    """The text-literal keys of a dict literal (other keys are not checked: W4)."""
    if not isinstance(node, ast.Dict):
        return []
    return [(k.value, k.lineno) for k in node.keys
            if isinstance(k, ast.Constant) and isinstance(k.value, str)]


def state_write_problems(tree: ast.AST, agent: str, policy: Policy) -> list[str]:
    """A12 W2 and W3: what the step file returns."""
    problems: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Return) and isinstance(node.value, ast.Dict)):
            continue
        for key, line in _literal_keys(node.value):
            if key in policy.agent_reserved_keys and agent != policy.agent_synthesizer:
                problems.append(
                    f"Line {line}: Only {policy.agent_synthesizer} may write `{key}`."
                )
        for key, value in zip(node.value.keys, node.value.values, strict=True):
            if isinstance(key, ast.Constant) and key.value in policy.agent_result_keys:
                for inner, line in _literal_keys(value):
                    if inner != agent:
                        problems.append(
                            f"Line {line}: Results go under your own agent name, {agent}."
                        )
    return problems


def other_agent_reads(tree: ast.AST, agent: str, policy: Policy) -> list[str]:
    """W5: `x["step_results"]["OTHER"]` reads another agent's results with a subscript."""
    warnings: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load)):
            continue
        inner = node.value
        if not (isinstance(inner, ast.Subscript) and isinstance(inner.slice, ast.Constant)):
            continue
        other = node.slice
        if inner.slice.value in policy.agent_result_keys and isinstance(other, ast.Constant):
            if other.value != agent:
                warnings.append(
                    f'Line {node.lineno}: Use .get("{other.value}", {{}}) so a missing agent '
                    "does not crash this one."
                )
    return warnings


def state_checks(
    files: dict[str, str], extra: dict[str, str], policy: Policy
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(problems, warnings) as (path, text) for every step file in `files`.

    `extra` holds the files of the workspace and of earlier rounds that are not in this round: the
    agent list and the workflow files that import the step file."""
    texts = extra | files
    problems: list[tuple[str, str]] = []
    warnings: list[tuple[str, str]] = []
    entries = agent_entries(texts.get(policy.agent_list_file, ""), policy)
    for path, text in files.items():
        if not matches_any(normalise_path(path).lower(), policy.agent_step_files):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:  # A1 reports it
            continue
        agents = agents_using_step(path, texts, entries, policy)
        if len(agents) != 1:
            warnings.append((path, NOT_FOUND))
            continue
        (agent,) = agents
        problems += [(path, m) for m in state_write_problems(tree, agent, policy)]
        warnings += [(path, m) for m in other_agent_reads(tree, agent, policy)]
    return problems, warnings
