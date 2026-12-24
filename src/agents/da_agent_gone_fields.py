"""Warns when a build takes away a field that another agent still reads (Fix G31, Part 5). Plain
code, no AI, and never a reason to fail a round.

AS400 picture: before a field leaves a record format, look which programs still read it.
"""

from agents.da_agent_links import read_links
from agents.da_agent_links_store import agent_text, source_path
from agents.da_agent_state import agent_entries
from agents.da_approach_checks import matches_any
from pydantic_classes.da_rulebook_models import Policy


def gone_field_warnings(
    files: dict[str, str],
    agent_files: dict[str, str],
    start_texts: dict[str, str],
    planned_paths: list[str],
    policy: Policy,
    saved: dict,
) -> list[tuple[str, str]]:
    """(path, warning) for every lost field that is still read (W2) or may be lost (W3).

    `files` is this round, `agent_files` the workspace and the earlier rounds, `start_texts` the
    texts at the start of the run and `saved` the links beside the index. Every planned file is
    compared, not only those of this round: the screens show the warnings of the last round."""
    start = {source_path(p): t for p, t in start_texts.items()}
    created = {source_path(p) for p in planned_paths} - start.keys()
    workspace = {source_path(p): t for p, t in agent_files.items()}
    now = workspace | {source_path(p): t for p, t in files.items()}
    old_code = _agent_code({p: t for p, t in workspace.items() if p not in created} | start, policy)
    new_code = _agent_code(now, policy)
    if old_code == new_code:
        return []

    entries = _entries(now, policy, saved)
    known = {path: file["agents"] for path, file in saved["files"].items()}
    before = read_links(old_code, entries, policy, known)
    after = read_links(new_code, entries, policy, known)
    # a file outside the workspace cannot be read fresh, so its saved links count
    links = after["links"] + [x for x in saved["links"] if source_path(x["file"]) not in new_code]
    still_written = {pair for file in after["files"].values() for pair in _written(file)}
    found: dict[tuple[str, str], str] = {}  # (agent, field) -> the first file that wrote it
    for path, file in before["files"].items():
        for pair in _written(file):
            if pair not in still_written:
                found.setdefault(pair, path)

    warnings: list[tuple[str, str]] = []
    for (agent, field), path in sorted(found.items()):
        readers = [x for x in links if (x["writer"], x["field"]) == (agent, field)]
        if readers and _may_still_write(agent, before, after):
            warnings.append((path, f"Could not check whether {agent} still writes `{field}`."))
            continue
        warnings += [
            (path, f"`{field}` is gone from {agent}, but {agent_text(after, x['reader'])} still "
                   f"reads it ({x['file']}, line {x['line']}).")
            for x in readers
        ]  # fmt: skip
    return warnings


def _agent_code(texts: dict[str, str], policy: Policy) -> dict[str, str]:
    patterns = [*policy.agent_workflow_files, *policy.agent_step_files]
    return {p: t for p, t in texts.items() if matches_any(p.lower(), patterns)}


def _entries(texts: dict[str, str], policy: Policy, saved: dict) -> dict[str, dict]:
    """The agent list of now, then the agents of the last rebuild that are not in it: an agent
    that was renamed, or a list that cannot be read here."""
    listed = agent_entries(texts.get(source_path(policy.agent_list_file), ""), policy)
    return listed | {
        name: {policy.agent_module_field: agent["module"],
               policy.agent_enabled_field: agent["enabled"]}
        for name, agent in saved["agents"].items() if name not in listed
    }  # fmt: skip


def _written(file: dict) -> set[tuple[str, str]]:
    return {(agent, field) for agent, fields in file["writes"].items() for field in fields}


def _may_still_write(agent: str, before: dict, after: dict) -> bool:
    """W3: a file of this agent now writes in a way that is not clear. `before` helps when the new
    workflow no longer tells whose step file it is."""
    return any(
        not file["clear"] and (
            agent in file["agents"] or agent in file["writes"]
            or agent in before["files"].get(path, {}).get("agents", []))
        for path, file in after["files"].items()
    )  # fmt: skip
