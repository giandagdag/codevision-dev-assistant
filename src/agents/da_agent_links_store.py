"""Keeps the agent links beside the index (Fix G31, Part 3). Plain code, no AI.

They have a file of their own and never go into `da_code_graph.json`: Find related programs, the
clusters and the capability suggestions read that one and must not change (spec S1, Q2).
"""

import hashlib
import json
from pathlib import Path

from agents import da_agent_yaml
from agents.da_agent_links import read_links
from agents.da_agent_state import agent_entries
from agents.da_agent_yaml import YamlLoadError, YamlMissing
from agents.da_approach_checks import normalise_path
from agents.da_code_graph import file_module
from agents.da_safe_replace import replace_file
from da_logging import get_logger
from pydantic_classes.da_rulebook_models import Policy

logger = get_logger(__name__)

LINKS_NAME = "da_agent_links.json"
STANDARD_OFF = "the Agent standard is off"
LIST_NOT_FOUND = "the agent list was not found"
NO_PYYAML = "PyYAML is not installed on the server"
LIST_BROKEN = "the agent list is not valid YAML"
LIST_EMPTY = "the agent list has no agents"
NOT_SAVED = "the agent links file could not be saved"
CARD_CHANGED = (
    "The Agent standard card changed. Rebuild the index to refresh agent links."  # S4
)


def source_path(path: str) -> str:
    """S6: one name for a file, whatever folder was indexed. The settings start with `src/`; the
    index paths do only when the folder above `src` was indexed."""
    clean = normalise_path(path)
    return clean if clean.startswith("src/") else f"src/{clean}"


def card_fingerprint(policy: Policy) -> str:
    """S4: changes when any setting of the Agent standard card changes."""
    card = {k: v for k, v in policy.model_dump(mode="json").items() if k.startswith("agent_")}
    return hashlib.sha256(json.dumps(card, sort_keys=True).encode("utf-8")).hexdigest()


def make_links(texts: dict[str, str], policy: Policy) -> dict:
    """The links as saved, or none with the reason (S3). Never raises: the rebuild goes on.

    `texts` holds the agent list, the workflow and the step files by their `source_path`."""
    try:
        reason = _why_not(texts, policy)
        if reason:
            return no_links(policy, reason)
        list_file = source_path(policy.agent_list_file)
        entries = agent_entries(texts[list_file], policy)
        if not entries:
            return no_links(policy, LIST_EMPTY)
        code = {path: text for path, text in texts.items() if path != list_file}
        found = read_links(code, entries, policy)
    except Exception as error:  # S3: a problem here never fails the rebuild
        logger.warning("Agent links failed: %s", type(error).__name__)
        return no_links(policy, f"they could not be read ({type(error).__name__})")
    return {"version": 2, "fingerprint": card_fingerprint(policy), "line": _line(found), **found}


def _why_not(texts: dict[str, str], policy: Policy) -> str:
    if not policy.agent_standard_on:
        return STANDARD_OFF
    text = texts.get(source_path(policy.agent_list_file))
    if text is None:
        return LIST_NOT_FOUND
    try:
        da_agent_yaml.load_yaml_text(text)  # by module, so a test can replace it
    except YamlMissing:
        return NO_PYYAML
    except YamlLoadError:
        return LIST_BROKEN
    return ""


def no_links(policy: Policy, reason: str) -> dict:
    return {
        "version": 2, "fingerprint": card_fingerprint(policy), "line": none_line(reason),
        "agents": {}, "files": {}, "links": [], "not_clear": 0, "differences": [],
    }  # fmt: skip


def none_line(reason: str) -> str:
    return f"Agent links: none, {reason}"


def _line(found: dict) -> str:
    links = found["links"]
    agents = {x[side] for x in links for side in ("reader", "writer")}
    return (f"Agent links: {_count(len(links), 'link')} between {_count(len(agents), 'agent')}, "
            f"{found['not_clear']} not clear")


def _count(number: int, word: str) -> str:
    return f"{number} {word}" + ("" if number == 1 else "s")


def save_links(data: dict | None, directory: Path) -> str:
    """Replace the saved links and give the job panel line. None (no rulebook, the command line
    build) or a failed write removes the old file: old links never stand next to a new index."""
    target = directory / LINKS_NAME
    if data is None:
        _remove(target)
        return ""
    side = directory / (LINKS_NAME + ".new")
    try:
        side.write_text(json.dumps(data, indent=1), encoding="utf-8")
        replace_file(side, target)
    except OSError as error:
        logger.warning("Agent links were not saved: %s", type(error).__name__)
        _remove(side)
        _remove(target)
        return none_line(NOT_SAVED)
    return data["line"]


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:  # the index is saved already, so this must not fail the rebuild
        logger.warning("An old agent links file could not be removed.")


def load_links(directory: Path) -> dict | None:
    """The saved links, or None when the file is missing or damaged (S5: all works as before)."""
    try:
        data = json.loads((directory / LINKS_NAME).read_text(encoding="utf-8"))
        good = (isinstance(data["fingerprint"], str)
                and all({"module", "enabled"} <= x.keys() for x in data["agents"].values())
                and all({"agents", "workflow", "clear", "writes"} <= x.keys()
                        for x in data["files"].values())
                and all({"reader", "file", "line", "writer", "field", "writer_file"} <= x.keys()
                        for x in data["links"]))  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return data if good else None


# --- what the screens show (Part 4) -----------------------------------------------------------


def shown_links(directory: Path, policy: Policy | None) -> tuple[dict | None, str]:
    """(the links, the S4 sentence or ""). (None, "") when there is nothing to show: no rulebook,
    the standard is off, or no links file. `policy` is the active one: the index is built with it.
    After a change of the card the links of the last rebuild still show, with the sentence."""
    if policy is None or not policy.agent_standard_on:
        return None, ""
    data = load_links(directory)
    if data is None:
        return None, ""
    return data, "" if data["fingerprint"] == card_fingerprint(policy) else CARD_CHANGED


def links_of(data: dict, path: str) -> tuple[list[str], list[dict], list[dict]]:
    """(the agents of a program, the links it reads, the links that read its results).

    A workflow has every link of its agent, both ways. A step file has its own reads, and the
    readers of a field it writes, or when the field or its writes are not clear (then it may be
    this file)."""
    path = source_path(path)
    file = data["files"].get(path)
    if file is None:
        return [], [], []
    reads = [x for x in data["links"]
             if x["file"] == path or (file["workflow"] and x["reader"] in file["agents"])]
    read_by = [x for x in data["links"] if _may_write(file, x)]
    return file["agents"], reads, read_by


def module_path(data: dict, module: str) -> str:
    """The saved path of a module name of the map; "" when it is no agent file."""
    return next((path for path in data["files"] if file_module(path) == module), "")


def writer_module(data: dict, link: dict) -> str:
    """The module that writes the field, or the workflow of the writing agent when no single file
    is known (L5)."""
    if link["writer_file"]:
        return file_module(link["writer_file"])
    return data["agents"].get(link["writer"], {}).get("module", "")


def _may_write(file: dict, link: dict) -> bool:
    writer = link["writer"]
    if link["field"] and link["field"] in file["writes"].get(writer, []):
        return True
    if writer not in file["agents"]:
        return False
    return file["workflow"] or not link["field"] or not file["clear"]


def agent_text(data: dict, agent: str) -> str:
    """The agent name, with "Switched off" when the agent list says so (Q5)."""
    on = data["agents"].get(agent, {}).get("enabled", True)
    return agent if on else f"{agent} (Switched off)"


def reader_line(data: dict, link: dict) -> str:
    """V1: one line of "Agents that read this program's results"."""
    reader, writer = agent_text(data, link["reader"]), agent_text(data, link["writer"])
    if not link["field"]:
        return f"{reader} reads {writer}, field not clear"
    return f"{reader} reads `{link['field']}` from {writer} ({link['file']}, line {link['line']})"
