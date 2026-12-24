"""An agent as one item: what the agent list says about it, with its files (Fix G38, Part 1).

Plain code, no AI. Everything comes from the agent links file beside the index (Fix G31). An agent
is only a group on top of its files: each file keeps its own capability (Q4). AS400 picture: the
application is a list of members, and one member can be on two lists.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from agents.da_agent_links import NOT_LISTED
from agents.da_agent_links_store import agent_text, reader_line, shown_links, source_path
from agents.da_enhance_checks import lookup_capability
from pydantic_classes.da_rulebook_models import Policy

NO_DESCRIPTION = "No description in the agent list."
# B6: what the Agents view says when there is no list to show
FILL_CARD = "Fill in the Agent standard card, then rebuild the index."
REBUILD_FIRST = "Rebuild the index to see your agents."
# B4: the code and the agent list disagree. The first is a warning, the second only a note.
READ_NOT_LISTED = "Reads {other}, but the agent list does not name it."
LISTED_NOT_READ = (
    "The list names {other}, but no read was found. It may only set the running order."
)


@dataclass(frozen=True)
class AgentItem:
    name: str
    enabled: bool
    description: str
    needs: list[str] = field(default_factory=list)  # the prerequisites the agent list names
    workflow: str = ""  # "" = the workflow file was not found (A3)
    steps: list[str] = field(default_factory=list)

    @property
    def files(self) -> list[str]:
        """Workflow file first. Paths start with `src/` (da_agent_links_store.source_path)."""
        return [self.workflow, *self.steps] if self.workflow else self.steps


def agent_items(data: dict | None) -> dict[str, AgentItem] | None:
    """Every agent of the list by name, on or off, in name order. None when there is no links file
    or it was made by Fix G31: that one has no descriptions yet and needs a rebuild."""
    if data is None or not all({"description", "needs"} <= x.keys()
                               for x in data["agents"].values()):  # fmt: skip
        return None
    return {name: _item(name, data) for name in sorted(data["agents"])}


def _item(name: str, data: dict) -> AgentItem:
    saved = data["agents"][name]
    mine = [path for path, file in data["files"].items() if name in file["agents"]]
    return AgentItem(
        name, saved["enabled"], saved["description"], saved["needs"],
        workflow=next((p for p in mine if data["files"][p]["workflow"]), ""),
        steps=[p for p in mine if not data["files"][p]["workflow"]],
    )


# --- the Agents view of the Capability catalog (Part 2) ---------------------------------------


@dataclass(frozen=True)
class AgentFile:
    path: str  # as it stands in the index
    capability: str  # "" = Unassigned
    fields: list[str]
    clear: bool  # False = not every field it writes could be read


@dataclass(frozen=True)
class AgentRow:
    item: AgentItem
    workflow: AgentFile | None
    steps: list[AgentFile]
    reads: list[str]  # other agents, with "(Switched off)" when they are
    read_by: list[str]
    links: list[str]  # one sentence each, with field, file and line
    warnings: list[str]
    notes: list[str]


def agents_state(directory: Path, policy: Policy) -> tuple[str, dict | None]:
    """(the line of B6 or "", the agent data or None when the line is all there is to show)."""
    if not policy.agent_standard_on:
        return FILL_CARD, None
    data, changed = shown_links(directory, policy)
    items = agent_items(data)
    if items:
        return changed, data
    if items is None or changed:  # a reason that belongs to an older card says nothing now
        return REBUILD_FIRST, None
    return data.get("line", REBUILD_FIRST), None


def count_agents(directory: Path, policy: Policy) -> int:
    """The N of "Agents (N)": every agent of the list, on and off. 0 when there is no list."""
    data = agents_state(directory, policy)[1]
    return len(data["agents"]) if data else 0


def agent_rows(data: dict, capabilities: list, paths: list[str]) -> list[AgentRow]:
    """One row per agent, by name (B2, B3). `paths` is every path of the index: the catalog patterns
    are matched on those, as everywhere else. Nothing is saved."""
    in_index = {source_path(path): path for path in paths}

    def file_of(path: str, agent: str) -> AgentFile:
        shown, saved = in_index.get(path, path), data["files"][path]
        found = lookup_capability(shown, capabilities)
        fields = [name if writer == agent else f"{name} ({writer})"  # a shared file: say whose
                  for writer, names in saved["writes"].items() for name in names]  # fmt: skip
        return AgentFile(shown, found.name if found else "", fields, saved["clear"])

    rows = []
    for name, item in (agent_items(data) or {}).items():
        differences = [x for x in data.get("differences", []) if x["agent"] == name]
        reads = [x for x in data["links"] if x["reader"] == name]
        read_by = [x for x in data["links"] if x["writer"] == name]
        rows.append(AgentRow(
            item,
            file_of(item.workflow, name) if item.workflow else None,
            [file_of(path, name) for path in item.steps],
            _names(data, reads, "writer"), _names(data, read_by, "reader"),
            [_link_text(data, link) for link in [*reads, *read_by]],
            [READ_NOT_LISTED.format(other=x["other"]) for x in differences
             if x["kind"] == NOT_LISTED],
            [LISTED_NOT_READ.format(other=x["other"]) for x in differences
             if x["kind"] != NOT_LISTED],
        ))  # fmt: skip
    return rows


def _names(data: dict, links: list[dict], side: str) -> list[str]:
    return [agent_text(data, name) for name in sorted({x[side] for x in links})]


def _link_text(data: dict, link: dict) -> str:
    text = reader_line(data, link)
    # that sentence leaves the place out when the field is not clear; here it always shows (B3)
    return text if link["field"] else f"{text} ({link['file']}, line {link['line']})"


def search_rows(rows: list[AgentRow], search: str) -> list[AgentRow]:
    """The rows whose name or description holds the text. Capitals, spaces and underscores do not
    matter."""
    wanted = _plain(search)
    return [r for r in rows if wanted in _plain(r.item.name) or wanted in _plain(
        r.item.description)]


def _plain(text: str) -> str:
    return re.sub(r"[\s_]+", "", text).lower()
