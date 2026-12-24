"""The Agents view of the Capability catalog (Fix G38, Part 2): one row per agent of the agent list.

Read only (B5): nothing here changes an agent, a file or a capability. A click on a row opens it in
the browser, so it needs no server call. AS400 picture: a work-with list with an "expand" option.
"""

import dash_mantine_components as dmc
from dash import html

from agents.da_admin_index import index_dir
from agents.da_agent_items import AgentFile, AgentRow, agent_rows, agents_state, search_rows
from layouts.da_admin_card import admin_card
from layouts.da_admin_queue_ids import AGENT_LIST_ID, AGENT_SEARCH_ID
from pydantic_classes.da_rulebook_models import Policy
from styles import da_admin_styles as admin_styles
from styles import da_styles

SEARCH_PLACEHOLDER = "Search an agent by name or description"
NO_MATCH = "No agent matches."
NO_WORKFLOW = "Workflow file not found"
NO_DESCRIPTION = "No description in the agent list."
UNASSIGNED = "Unassigned"


def agents_pane(policy: Policy, paths: list[str], search: str | None = "") -> list:
    """What the view holds: one line when there is no list yet (B6), else the search box and the
    rows. `search` keeps the typed text when the view is drawn again."""
    line, data = agents_state(index_dir(), policy)
    if data is None:
        return [dmc.Text(line, size="sm")]
    rows = agent_rows(data, policy.capabilities, paths)
    box = dmc.TextInput(
        id=AGENT_SEARCH_ID, placeholder=SEARCH_PLACEHOLDER, value=search or "", size="xs", w=380,
        debounce=300, mb="xs",
    )
    listed = html.Div(agents_list(rows, search), id=AGENT_LIST_ID)
    above = [dmc.Text(line, size="sm", mb="xs")] if line else []  # the card changed (B6)
    return [admin_card("Agents", html.Div([*above, box, listed]), "🤖", count=len(rows))]


def agents_found(policy: Policy, paths: list[str], search: str | None):
    """Only the rows, for the search box: the box itself is not drawn again while he types."""
    line, data = agents_state(index_dir(), policy)
    if data is None:  # the list went away while the view was open
        return dmc.Text(line, size="sm")
    return agents_list(agent_rows(data, policy.capabilities, paths), search)


def agents_list(rows: list[AgentRow], search: str | None = ""):
    found = search_rows(rows, search or "")
    if not found:
        return dmc.Text(NO_MATCH, style=da_styles.EMPTY_TEXT)
    return dmc.Accordion([_row(row) for row in found], multiple=True, chevronPosition="left")


def _row(row: AgentRow):
    return dmc.AccordionItem(
        [dmc.AccordionControl(_head(row)), dmc.AccordionPanel(_body(row))], value=row.item.name
    )


def _head(row: AgentRow):
    """The line that always shows (B2)."""
    on = row.item.enabled
    count = len(row.item.files)
    status = dmc.Badge(
        "On" if on else "Switched off", variant="light", tt="none",
        style=admin_styles.pill_style("green" if on else "amber"),
    )
    cells = [
        dmc.Text(row.item.name, fw=600, size="sm"),
        html.Div(status),
        dmc.Text(f"{count} file" + ("" if count == 1 else "s"), size="sm"),
        dmc.Text(f"Reads: {', '.join(row.reads) or 'none'}", size="sm"),
        dmc.Text(f"Read by: {', '.join(row.read_by) or 'none'}", size="sm"),
    ]
    # B4: a warning stands in the row itself, so it is seen without opening the row
    warnings = [dmc.Text(f"⚠ {text}", size="xs", c=admin_styles.AMBER, mt=4)
                for text in row.warnings]  # fmt: skip
    return html.Div([html.Div(cells, style=admin_styles.AGENT_ROW), *warnings])


def _body(row: AgentRow):
    """The opened row (B3)."""
    workflow = _file(row.workflow) if row.workflow else dmc.Text(NO_WORKFLOW, size="sm")
    return dmc.Stack(
        [
            dmc.Text(row.item.description or NO_DESCRIPTION, size="sm"),
            _part("Workflow file", [workflow]),
            _part("Step files", [_file(file) for file in row.steps]),
            _part("Links", [dmc.Text(line, size="xs", style=admin_styles.AGENT_LINE)
                            for line in row.links]),
            *[dmc.Text(text, size="xs", c=da_styles.MUTED) for text in row.notes],
        ],
        gap="xs",
    )  # fmt: skip


def _part(title: str, lines: list):
    return html.Div([
        dmc.Text(title, size="sm", fw=600), *(lines or [dmc.Text("none", size="sm")]),
    ])  # fmt: skip


def _file(file: AgentFile):
    fields = ", ".join(file.fields) or "none"
    writes = fields if file.clear else f"{fields} (not every write is clear)"
    return dmc.Group(
        [
            dmc.Code(file.path, style=admin_styles.REVIEW_PATH),
            dmc.Badge(file.capability or UNASSIGNED, variant="light", tt="none",
                      style=admin_styles.pill_style("blue" if file.capability else "amber")),
            dmc.Text(f"Writes: {writes}", size="xs", c=da_styles.MUTED),
        ],
        gap="xs", mt=4,
    )  # fmt: skip
