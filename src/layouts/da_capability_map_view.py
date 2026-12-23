"""The capability map page (Upgrade G, G4a/c/d/f). The ONLY file that imports dash_cytoscape.

AS400 picture: a "work with program references" screen drawn as bubbles. The data comes from
agents/da_capability_map.py as plain nodes and edges; this file only draws them. If cytoscape
fails at work, replace this one file (and its tests) with a Plotly drawing.
Read only: no Admin buttons. Colors come from the brand constants, never library defaults.
"""

import math
from collections.abc import Sequence

import dash_cytoscape as cyto
import dash_mantine_components as dmc
from dash import dcc, html

from agents.da_agent_links_store import agent_text, links_of, module_path
from agents.da_capability_map import (
    HUB_MIN,
    ROLE_FOCUS,
    ROLE_HUB,
    ROLE_LIGHTER,
    ROLE_NOBODY,
    ROLE_NORMAL,
    ROLE_OUTSIDE,
    UNASSIGNED,
    MapView,
    capabilities_view,
    capability_view,
    hover_facts,
    module_view,
    readable_view,
    search,
)
from styles import da_styles
from styles.da_admin_styles import capability_colour

BASE_PX = 36  # the smallest bubble
MAX_SIZE_RATIO = 3

MAP_PATH = "/dev-assistant/capability-map"
MAP_SHELL_ID = "da-map-shell"
MAP_GRAPH_ID = "da-map-graph"
MAP_STATE_ID = "da-map-state"
MAP_BG_ID = "da-map-background"  # a click on empty space writes a time stamp here (G6 C4)
# The hook below needs an output of its own: using MAP_BG_ID would close a loop (elements, hook,
# background, state, elements) and Dash refuses circular callbacks.
MAP_HOOK_ID = "da-map-hook"
# Runs when the picture is drawn; hooks the cytoscape core once. A tap whose target is the core
# itself (not a bubble or link) is a click on empty space.
BACKGROUND_TAP_JS = """function(elements) {
  const el = document.getElementById('da-map-graph');
  const cy = el && el._cyreg && el._cyreg.cy;
  if (cy && !cy._daBg) {
    cy._daBg = true;
    cy.on('tap', (e) => { if (e.target === cy)
      window.dash_clientside.set_props('da-map-background', {data: Date.now()}); });
  }
  return window.dash_clientside.no_update;
}"""
MAP_BACK_ID = "da-map-back"
MAP_CRUMB_ID = "da-map-crumb"
MAP_NOTE_ID = "da-map-note"
MAP_DETAILS_ID = "da-map-details"
MAP_SEARCH_ID = "da-map-search"
MAP_FILTER_ID = "da-map-filter"
MAP_HITS_ID = "da-map-hits"
MAP_LINK_TEXT = "Open capability map"
MAP_OPEN_ID = "da-map-open"
MAP_CLEAR_ID = "da-map-clear"
MAP_UNASSIGNED_ID = "da-map-unassigned"
MAP_MIN_CALLS_ID = "da-map-min-calls"
MAP_TOP_ID = "da-map-top"
MAP_SHOW_UNASSIGNED_ID = "da-map-show-unassigned"
MAP_CHIPS_ID = "da-map-chips"
MAP_PANEL_ID = "da-map-panel"
# Hidden but still as wide as the page: cytoscape lays the bubbles out at the size it sees when the
# elements arrive, and a display:none box is 0 wide (the picture came out off centre, unfitted).
HIDDEN = {"visibility": "hidden", "height": 0, "overflow": "hidden"}
MAP_VIEW_ID = "da-map-view"
MAP_PICTURE_ID = "da-map-picture"
MAP_TABLE_ID = "da-map-table"
MAP_SORT_ID = "da-map-sort"
VIEW_MAP, VIEW_LINKS = "Map", "Links"
SHOW_UNASSIGNED = "Show unassigned programs"  # G6 map control words
TOP_LINKS_LABEL = "Top 3 links per capability"
MIN_CALLS_LABEL = "Show links with at least N calls"
OPEN_LABEL = "Open"
CLEAR_FOCUS = "Clear focus"
SORT_MOST, SORT_FEWEST = "Most calls first", "Fewest calls first"
LINK_HEADS = ["From", "To", "Calls", "Programs", "Also"]
START_STATE = {"cap": "", "module": "", "focus": "", "tap": ["", 0]}
FOUNDATION = "Shared foundation"
DOUBLE_TAP_MS = 500  # two taps this close on one bubble count as a double click
# the Review queue (Admin address of Fix G5 N5; cannot import its constant here)
ADMIN_LINK = "/admin?tab=catalog&view=queue"
CHIP_TYPE = "da-map-chip"

# G11 W1: the legend under the map (levels 2 and 3): role, colour, words
MAP_LEGEND_ID = "da-map-legend"
MAP_STATUS_ID = "da-map-status"  # G11 W6: the status line under the map
ROLE_LEGEND = [
    (ROLE_FOCUS, da_styles.ROLE_FOCUS, "Focus: the program you are on"),
    (ROLE_HUB, da_styles.ROLE_HUB, f"Hub: used by {HUB_MIN} or more programs"),
    (ROLE_NOBODY, da_styles.ROLE_NOBODY, "Used by nobody: an entry point or unused code"),
    (ROLE_NORMAL, da_styles.ROLE_NORMAL, "Normal"),
    (ROLE_OUTSIDE, da_styles.ROLE_OUTSIDE, "Outside: another capability"),
]
ROLE_COLOURS = {role: colour for role, colour, _words in ROLE_LEGEND}
MAP_TWO_STEPS_ID = "da-map-two-steps"  # G11 W7
MAP_TOP_BUTTON_ID = "da-map-top-button"  # G11 W4 ("da-map-top" is a switch)
CRUMB_STEP_TYPE = "da-map-crumb-step"
CRUMB_MAX = 6
MAP_JUMP_ID = "da-map-jump"  # G11 W5
JUMP_LABEL = "Jump to module"
JUMP_LIMIT = 50
MAP_HOVER_ID = "da-map-hover"  # G11 W3
HOVER_MODULE_CLICK = "Click to open"
HOVER_CAPABILITY_CLICK = "Click to focus, double click to open"
TOP_LABEL = "Top"
TWO_STEPS_LABEL = "Show who is affected 2 steps away"
MAP_AGENTS_ID = "da-map-agents"  # G31 V2: the switch, in a box that hides without agent data (V6)
MAP_AGENTS_BOX_ID = "da-map-agents-box"
AGENTS_LABEL = "Show agent links"
AGENT_LEGEND = "Agent link: reads the results of the agent the arrow points to"
AGENT_LINK_PX = 3

FONT = da_styles.FONT
LABEL_WIDTH = 90  # pixels; labels wrap here
# G6 C5: concentric puts the most-linked bubble in the middle and gives the same picture every
# time (cose moved bubbles around on each draw). Labels count in the spacing.
LAYOUT = {"name": "concentric", "nodeDimensionsIncludeLabels": True, "minNodeSpacing": 60,
          "animate": False}  # fmt: skip
STYLESHEET = [
    {"selector": "node", "style": {
        "label": "data(label)", "background-color": "data(color)", "color": da_styles.INK,
        "font-family": FONT, "font-size": 12, "width": "data(px)", "height": "data(px)",
        # Wrap at spaces only (G6-11), the label sits below the bubble on a white background.
        "text-wrap": "wrap", "text-max-width": LABEL_WIDTH, "text-valign": "bottom",
        "text-margin-y": 6, "text-background-color": "white", "text-background-opacity": 1,
        "text-background-padding": 2,
    }},
    {"selector": ".function",
     "style": {"background-color": da_styles.NAVY, "shape": "round-rectangle"}},
    {"selector": ".faded", "style": {"opacity": 0.35, "background-color": da_styles.MUTED}},
    {"selector": ".focus", "style": {"border-width": 4, "border-color": da_styles.NAVY}},
    {"selector": "edge", "style": {
        "line-color": da_styles.MUTED, "width": "data(px)", "curve-style": "bezier",
        "target-arrow-color": da_styles.MUTED,
    }},
    # G6 C4: arrows only on the links of the focused capability
    {"selector": ".focused", "style": {"target-arrow-shape": "triangle"}},
    {"selector": ".also", "style": {"line-style": "dashed"}},
    # G31 V2: an agent reads another agent's results; the arrow points to the agent that wrote them
    {"selector": ".agent", "style": {
        "line-style": "dotted", "line-color": da_styles.AGENT_LINK,
        "target-arrow-color": da_styles.AGENT_LINK, "target-arrow-shape": "triangle",
    }},
]  # fmt: skip


def map_link(new_tab: bool = True) -> dmc.Anchor:
    """The 'Open capability map' link used on the Admin catalog and on Discover."""
    return dmc.Anchor(MAP_LINK_TEXT, href=MAP_PATH, target="_blank" if new_tab else "_self",
                      size="sm")  # fmt: skip


def _elements(view: MapView) -> list[dict]:
    """Plain nodes and edges to cytoscape elements."""
    out = []
    smallest = min((n["size"] for n in view.nodes if n["size"] > 0), default=1)
    for node in [*view.nodes, *view.agent_nodes]:
        role = node.get("role", "")
        classes = " ".join(c for c in (node["kind"], "faded" if node["faded"] else "",
                                       "focus" if role == ROLE_FOCUS else "") if c)  # fmt: skip
        # bubble size by program count (or links), never more than 3 times the smallest bubble
        px = round(BASE_PX * min(max(node["size"], smallest) / smallest, MAX_SIZE_RATIO))
        # levels 2 and 3 colour by role; level 1 (no role) keeps the capability colour
        colour = (da_styles.ROLE_LIGHTER if role == ROLE_LIGHTER  # not in the legend (W7 switch)
                  else ROLE_COLOURS.get(role) or capability_colour(node["label"]))  # fmt: skip
        data = {"id": node["id"], "label": node["label"], "kind": node["kind"], "px": px,
                "color": colour}  # fmt: skip
        out.append({"data": data, "classes": classes})
    for i, edge in enumerate(view.edges):
        # width 1 to 6 px by the log of the calls: one hot link cannot drown the rest
        data = {"id": f"e{i}", "source": edge["source"], "target": edge["target"],
                "px": min(6, 1 + int(math.log2(max(edge["weight"], 1))))}  # fmt: skip
        # levels 2 and 3 have no "focused" key: their calls keep their arrows
        classes = " ".join(c for c in ("focused" if edge.get("focused", True) else "",
                                       "also" if edge.get("also") else "") if c)  # fmt: skip
        out.append({"data": data, "classes": classes})
    # the id holds both ends: cytoscape cannot move the ends of a line it already draws, so a number
    # that comes back at another level would lose the line
    out += [{"data": {"id": f"agent:{edge['source']}>{edge['target']}", **edge,
                      "px": AGENT_LINK_PX}, "classes": "agent"}
            for edge in view.agent_edges]  # fmt: skip
    return out


def pick_view(
    graph: dict | None, tags: dict, state: dict, highlight: str = "",
    capabilities: list | None = None, opts: dict | None = None, two_steps: bool = False,
) -> MapView:  # fmt: skip
    """Which level the state asks for: capabilities, one capability, one module. At the top level
    `opts` (G6: show_unassigned, min_calls, top_only) asks for the readable map."""
    if state.get("module"):
        view = module_view(graph, tags, state["module"], highlight, two_steps)
    elif state.get("cap"):
        view = capability_view(graph, tags, state["cap"], highlight)
    elif opts is not None:
        view = _readable(graph, tags, state, highlight, capabilities or [], opts)
    else:
        view = capabilities_view(graph, tags, highlight)
    return _short_labels(view, graph, state.get("module", ""))


def also_map(graph: dict | None, capabilities: list) -> dict[str, list[str]]:
    """Module name -> the other capabilities it is also in (main one left out)."""
    from agents.da_admin_meaning import capabilities_of  # late: heavy module

    also = {}
    for path, entry in (graph or {}).get("files", {}).items():
        extra = capabilities_of(path, capabilities)[1]
        if extra:
            also[entry["module"]] = extra
    return also


def _readable(graph, tags, state, highlight, capabilities, opts) -> MapView:
    foundations = frozenset(c.name for c in capabilities if c.kind == FOUNDATION)
    also = also_map(graph, capabilities)
    view = readable_view(graph, tags, foundations, also, focus=state.get("focus", ""), **opts)
    if highlight:
        for node in view.nodes:
            node["faded"] = node["id"] != highlight
    return view


def _short_labels(view: MapView, graph: dict | None, module: str) -> MapView:
    """P39: a module bubble shows the file name without folders and `.py` (the last part of the
    dotted module name); the full path is added to the details that a click opens."""
    for node in view.nodes:
        if node["kind"] == "module":
            node["label"] = node["id"].rsplit(".", 1)[-1]
    paths = {e["module"]: path for path, e in (graph or {}).get("files", {}).items()}
    if view.details and module in paths:
        view.details["path"] = paths[module]
    return view


def with_trail(state: dict, trail: list) -> dict:
    """The trail key exists only when it holds steps, so old states and old tests read the same."""
    rest = {k: v for k, v in state.items() if k != "trail"}
    return {**rest, "trail": trail} if trail else rest


def walk_to(state: dict, module: str) -> dict:
    """G11 W4/W5: open a module at level 3; the module we leave goes onto the trail."""
    trail = list(state.get("trail") or [])
    if state.get("module") and state["module"] != module:
        trail.append({"cap": state.get("cap", ""), "module": state["module"]})
    return with_trail({**state, "module": module}, trail)


def crumb_steps(state: dict) -> list[tuple[str, dict | None]]:
    """(label, state the step jumps to); the current step has None. At most CRUMB_MAX steps
    are shown, older ones become one '...'."""
    trail = state.get("trail") or []
    cap = state.get("cap", "")
    steps: list[tuple[str, dict | None]] = [("All capabilities", dict(START_STATE))]
    if cap:
        steps.append((cap, {**START_STATE, "cap": cap}))
    for i, step in enumerate(trail):
        target = {**START_STATE, "cap": step["cap"], "module": step["module"]}
        steps.append((step["module"], with_trail(target, trail[:i])))
    if state.get("module"):
        steps.append((state["module"], None))
    if len(steps) > CRUMB_MAX:
        return [("...", None), *steps[-CRUMB_MAX:]]
    return steps


def crumb_text(state: dict) -> str:
    return " > ".join(label for label, _ in crumb_steps(state))


def crumb_view(state: dict) -> list:
    """The breadcrumb as links; a link jumps to that step and cuts the trail there."""
    parts: list = []
    for i, (label, target) in enumerate(crumb_steps(state)):
        if i:
            parts.append(" > ")
        if target is None:
            parts.append(label)
        else:
            parts.append(html.A(label, id={"type": CRUMB_STEP_TYPE, "index": i}, href="#",
                                n_clicks=0, style={"color": "inherit"}))
    return parts


def go_back(state: dict) -> dict:
    trail = list(state.get("trail") or [])
    if trail:
        last = trail.pop()
        return with_trail({**state, "cap": last["cap"], "module": last["module"]}, trail)
    if state.get("module"):
        return {**state, "module": ""}
    return dict(START_STATE)


def panel_lines(name: str, panel: dict, placed: str = "") -> list[str]:
    """G6 C4 side panel text for the focused capability. `placed` is the H3 line."""
    if not name:
        return []
    lines = [name, *([placed] if placed else [])]
    for side, word in (("out", "Calls"), ("in", "Called by")):
        rows = [
            f"{r['capability']}: {r['calls']} calls ({r['programs']} programs)" for r in panel[side]
        ]
        lines.append(f"{word}: " + ("; ".join(rows) or "none"))
    top = ", ".join(f"{p['module']} ({p['calls']})" for p in panel["top_programs"])
    lines.append("Top programs: " + (top or "none"))
    return lines


def links_table_view(rows: list[dict]) -> dmc.Table:
    """G6 C6: from, to, calls, programs; a row that is only an also-in membership says "also"."""
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh(h) for h in LINK_HEADS]))
    body = dmc.TableTbody([
        dmc.TableTr([dmc.TableTd(r["from"]), dmc.TableTd(r["to"]), dmc.TableTd(r["calls"]),
                     dmc.TableTd(r["programs"]), dmc.TableTd("also" if r["also"] else "")])
        for r in rows
    ])  # fmt: skip
    return dmc.Table([head, body], striped=True, withTableBorder=True)


def chip_text(chip: dict) -> str:
    return f"{chip['name']}, used by {chip['used_by']} capabilities"


def after_tap(state: dict, node: dict | None) -> dict:
    """A click on a bubble goes one level down; functions do nothing."""
    if not node:
        return state
    if node.get("kind") == "capability":
        return {"cap": node["id"], "module": ""}
    if node.get("kind") == "module":
        return walk_to(state, node["id"])
    return state


def tap_state(state: dict, node: dict | None, stamp: float = 0) -> dict:
    """G6 C4. At the top level one tap focuses a bubble; a second tap on the same bubble within
    DOUBLE_TAP_MS moves in (the Open button is the sure way). Deeper levels keep today's tap."""
    if not node or state.get("cap") or state.get("module"):
        return after_tap(state, node)
    if node.get("kind") != "capability":
        return state
    last_id, last_stamp = state.get("tap") or ["", 0]
    if node["id"] == last_id and 0 < stamp - last_stamp <= DOUBLE_TAP_MS:
        return {**START_STATE, "cap": node["id"]}
    return {**state, "focus": node["id"], "tap": [node["id"], stamp]}


def open_focus(state: dict) -> dict:
    return {**START_STATE, "cap": state["focus"]} if state.get("focus") else state


def clear_focus(state: dict) -> dict:
    return {**state, "focus": "", "tap": ["", 0]}


def unassigned_text(count: int) -> str:
    return f"{count} programs unassigned" if count else ""


def search_hits(graph: dict | None, text: str) -> list[str]:
    return search(graph, text)[:20]


def module_names(graph: dict | None) -> list[str]:
    """Every module name, for the Jump to module box."""
    return sorted({e["module"] for e in (graph or {}).get("files", {}).values()})


def filter_options(graph: dict | None, tags: dict) -> list[str]:
    """Capability names for the filter, 'Unassigned' always last."""
    nodes = capabilities_view(graph, tags).nodes
    names = {n["id"] for n in nodes} - {UNASSIGNED}
    return [*sorted(names), UNASSIGNED] if nodes else []


def details_lines(view: MapView) -> list[str]:
    """The module click: functions, callers, callees, capability, unresolved calls."""
    d = view.details
    if not d:
        return []
    return [
        *([f"File: {d['path']}"] if d.get("path") else []),
        f"Capability: {d['capability']}",
        *([f"Placed by: {d['placed']}"] if d.get("placed") else []),
        "Functions: " + (", ".join(d["functions"]) or "none"),
        "Called by: " + (", ".join(d["callers"]) or "none"),
        "Calls: " + (", ".join(d["callees"]) or "none"),
        f"Calls we could not resolve: {d['unresolved']}",
    ]


def hover_lines(
    graph: dict | None, tags: dict, node: dict | None, placed: str = "", agent: Sequence[str] = ()
) -> list[str]:
    """G11 W3: the lines of the hover card for the bubble under the mouse. `placed` (H2) is the
    ready "how placed" text of a module, `agent` (G31 V2) its ready agent lines."""
    kind, name = (node or {}).get("kind", ""), (node or {}).get("id", "")
    if kind == "function":
        label = (node or {}).get("label", name)
        return [f"{label} (function)", f"In module: {name.rsplit('.', 1)[0]}"]
    facts = hover_facts(graph, tags, kind, name)
    if not facts:
        return []
    if kind == "module":
        return [name, f"File: {facts['path']}", f"Capability: {facts['capability']}",
                f"Used by {facts['used_by']} modules, uses {facts['uses']}",
                f"Functions: {facts['functions']}, unresolved calls: {facts['unresolved']}",
                *([f"Placed by: {placed}"] if placed else []),
                *agent, HOVER_MODULE_CLICK]  # fmt: skip
    return [name, f"{facts['programs']} programs",
            f"Links in: {facts['links_in']}, links out: {facts['links_out']}",
            HOVER_CAPABILITY_CLICK]  # fmt: skip


def hover_agent_lines(data: dict | None, module: str) -> list[str]:
    """G31 V2: "Agent", "Read by" and "Reads" of a module; [] when it belongs to no agent."""
    if data is None:
        return []
    agents, reads, read_by = links_of(data, module_path(data, module))
    if not agents:
        return []

    def words(links: list[dict], side: str) -> str:
        found = {f"{agent_text(data, x[side])}, "
                 + (f"field {x['field']}" if x["field"] else "field not clear") for x in links}
        return "; ".join(sorted(found)) or "none"

    return ["Agent: " + ", ".join(agent_text(data, name) for name in agents),
            f"Read by: {words(read_by, 'reader')}", f"Reads: {words(reads, 'writer')}"]  # fmt: skip


def status_line(view: MapView, state: dict) -> str:
    """G11 W6: one plain line of numbers under the map, per level."""
    if not view.nodes:
        return ""
    if state.get("module"):
        d = view.details
        name = state["module"].rsplit(".", 1)[-1]
        return (f"{name}: uses {len(d['callees'])} modules, used by {len(d['callers'])}, "
                f"{len(d['functions'])} functions, {len(view.nodes)} shown"
                + (f", {d['affected_2']} modules affected within 2 steps"
                   if d.get("affected_2") else ""))  # fmt: skip
    if state.get("cap"):
        kinds = {n["id"]: n["kind"] for n in view.nodes}
        inside = sum(kinds[e["source"]] == kinds[e["target"]] == "module" for e in view.edges)
        programs = sum(kind == "module" for kind in kinds.values())
        return (f"{state['cap']}: {programs} programs, {inside} links inside, "
                f"{len(view.edges) - inside} links out")  # fmt: skip
    return (f"{len(view.nodes) + len(view.chips)} capabilities, "
            f"{len(view.edges)} of {view.total_links} links shown")  # fmt: skip


def legend_view(state: dict, agent_lines: bool = False) -> list:
    """G11 W1: one line of coloured dots and role words, only where bubbles are coloured by role
    (level 2 and level 3). `agent_lines` (G31 V2) adds the dotted line, at every level."""
    marks = [("● ", colour, words) for _role, colour, words in ROLE_LEGEND]
    if not (state.get("cap") or state.get("module")):
        marks = []
    if agent_lines:
        marks.append(("┈┈ ", da_styles.AGENT_LINK, AGENT_LEGEND))
    return [
        html.Span([html.Span(mark, style={"color": colour}), words],
                  style={"marginRight": "16px"})
        for mark, colour, words in marks
    ]  # fmt: skip


def render_map(view: MapView, state: dict) -> tuple[list[dict], str, str, list]:
    """(elements, crumb text, note, detail lines) for the page."""
    return _elements(view), crumb_text(state), view.note, details_lines(view)


def map_shell() -> html.Div:
    """Drawn once at start-up, hidden until the URL is the map path."""
    graph = cyto.Cytoscape(
        id=MAP_GRAPH_ID, elements=[], stylesheet=STYLESHEET, layout=LAYOUT,
        style={"width": "100%", "height": "560px", "background": da_styles.CANVAS},
        userZoomingEnabled=True, userPanningEnabled=True,
    )  # fmt: skip
    bar = dmc.Group(
        [dmc.Button("Back", id=MAP_BACK_ID, variant="light", size="xs"),
         dmc.Button(TOP_LABEL, id=MAP_TOP_BUTTON_ID, variant="light", size="xs"),
         dmc.Text(id=MAP_CRUMB_ID, size="sm", c=da_styles.MUTED),
         dmc.TextInput(id=MAP_SEARCH_ID, placeholder="Search module or function name",
                       debounce=True, size="xs", w=280),
         dmc.Select(id=MAP_JUMP_ID, placeholder=JUMP_LABEL, data=[], searchable=True,
                    limit=JUMP_LIMIT, size="xs", w=220),
         dmc.Select(id=MAP_FILTER_ID, placeholder="Capability filter", data=[], clearable=True,
                    size="xs", w=220)],
        p="md",
    )  # fmt: skip
    focus_bar = dmc.Group(
        [dmc.Switch(id=MAP_SHOW_UNASSIGNED_ID, label=SHOW_UNASSIGNED, checked=False),
         dmc.Switch(id=MAP_TOP_ID, label=TOP_LINKS_LABEL, checked=True),
         dmc.Switch(id=MAP_TWO_STEPS_ID, label=TWO_STEPS_LABEL, checked=False),
         html.Div(dmc.Switch(id=MAP_AGENTS_ID, label=AGENTS_LABEL, checked=False),
                  id=MAP_AGENTS_BOX_ID, style={"display": "none"}),
         dmc.Text(MIN_CALLS_LABEL, size="sm"),
         dmc.Slider(id=MAP_MIN_CALLS_ID, min=1, max=20, step=1, value=3, w=200),
         dmc.Button(OPEN_LABEL, id=MAP_OPEN_ID, variant="light", size="xs"),
         dmc.Button(CLEAR_FOCUS, id=MAP_CLEAR_ID, variant="subtle", size="xs")],
        px="md",
    )  # fmt: skip
    switch = dmc.Group(
        [dmc.SegmentedControl(id=MAP_VIEW_ID, data=[VIEW_MAP, VIEW_LINKS], value=VIEW_MAP,
                              size="xs"),
         dmc.Select(id=MAP_SORT_ID, data=[SORT_MOST, SORT_FEWEST], value=SORT_MOST,
                    allowDeselect=False, size="xs", w=180)],
        px="md",
    )  # fmt: skip
    picture = html.Div(
        [focus_bar, html.Div(id=MAP_UNASSIGNED_ID, style={"padding": "0 16px"}),
         html.Div(id=MAP_HITS_ID, style={"padding": "0 16px"}),
         dmc.Text(id=MAP_NOTE_ID, size="sm", c=da_styles.MUTED, px="md"),
         html.Div([graph, html.Div(id=MAP_HOVER_ID, style=da_styles.MAP_HOVER_BOX)],
                  style={"position": "relative"}),
         dmc.Text(id=MAP_STATUS_ID, size="sm", c=da_styles.MUTED, px="md"),
         html.Div(id=MAP_LEGEND_ID, style={"padding": "4px 16px", "fontSize": "13px"}),
         html.Div(id=MAP_CHIPS_ID, style={"padding": "8px 16px"}),
         html.Div(id=MAP_PANEL_ID, style={"padding": "0 16px"}),
         html.Div(id=MAP_DETAILS_ID, style={"padding": "16px"})],
        id=MAP_PICTURE_ID,
    )  # fmt: skip
    return html.Div(
        [bar, switch, picture,
         html.Div(id=MAP_TABLE_ID, style={"display": "none", "padding": "16px"}),
         dcc.Store(id=MAP_STATE_ID, data=START_STATE), dcc.Store(id=MAP_BG_ID),
         dcc.Store(id=MAP_HOOK_ID)],
        id=MAP_SHELL_ID, style=HIDDEN,
    )  # fmt: skip
