"""An agent as one item: what the agent list says about it, with its files (Fix G38, Part 1).

Plain code, no AI. Everything comes from the agent links file beside the index (Fix G31). An agent
is only a group on top of its files: each file keeps its own capability (Q4). AS400 picture: the
application is a list of members, and one member can be on two lists.
"""

from dataclasses import dataclass, field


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
