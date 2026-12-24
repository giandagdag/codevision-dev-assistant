"""Wires the capability map page (Upgrade G, G4c/d). Read only: nothing here writes anything."""

import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, ctx, no_update

from agents.da_admin_index import index_dir
from agents.da_admin_tag_store import read_tags
from agents.da_agent_links_store import LINKS_NAME, shown_links
from agents.da_capability_map import add_agent_links, focus_panel, links_table, modules_in
from agents.da_code_graph import load_graph
from agents.da_code_impact_graph import with_catalog_tags
from agents.da_placed_by import placed_by, placed_counts, placed_text
from callbacks.screen_callbacks.da_developer_assistant_page_callbacks import get_settings
from db_table_functions.da_db import DatabaseBusyError
from db_table_functions.db_tbl_da_rulebook import RulebookError, get_active_version
from layouts.da_capability_map_view import (
    ADMIN_LINK,
    BACKGROUND_TAP_JS,
    CHIP_TYPE,
    CRUMB_STEP_TYPE,
    HIDDEN,
    MAP_AGENTS_BOX_ID,
    MAP_AGENTS_ID,
    MAP_BACK_ID,
    MAP_BG_ID,
    MAP_CHIPS_ID,
    MAP_CLEAR_ID,
    MAP_CRUMB_ID,
    MAP_DETAILS_ID,
    MAP_FILTER_ID,
    MAP_GRAPH_ID,
    MAP_HITS_ID,
    MAP_HOOK_ID,
    MAP_HOVER_ID,
    MAP_JUMP_ID,
    MAP_LEGEND_ID,
    MAP_MIN_CALLS_ID,
    MAP_NOTE_ID,
    MAP_OPEN_ID,
    MAP_PANEL_ID,
    MAP_PATH,
    MAP_PICTURE_ID,
    MAP_SEARCH_ID,
    MAP_SHELL_ID,
    MAP_SHOW_UNASSIGNED_ID,
    MAP_SORT_ID,
    MAP_STATE_ID,
    MAP_STATUS_ID,
    MAP_TABLE_ID,
    MAP_TOP_BUTTON_ID,
    MAP_TOP_ID,
    MAP_TWO_STEPS_ID,
    MAP_UNASSIGNED_ID,
    MAP_VIEW_ID,
    SORT_FEWEST,
    START_STATE,
    VIEW_LINKS,
    also_map,
    chip_text,
    clear_focus,
    crumb_steps,
    crumb_view,
    filter_options,
    go_back,
    hover_agent_lines,
    hover_lines,
    legend_view,
    links_table_view,
    module_names,
    open_focus,
    panel_lines,
    pick_view,
    render_map,
    search_hits,
    status_line,
    tap_state,
    unassigned_text,
    walk_to,
)
from layouts.da_developer_assistant_page import LOCATION_ID

HIT_TYPE = "da-map-hit"


def next_state(
    trigger, state: dict, tapped: dict | None, picked: str | None, stamp: float = 0
) -> dict:
    """One place that decides the new state, so it can be tested without a browser."""
    state = state or START_STATE
    if trigger == MAP_BACK_ID:
        return go_back(state)
    if trigger == MAP_TOP_BUTTON_ID:
        return dict(START_STATE)
    if trigger == CRUMB_STEP_TYPE:  # picked is the index of the clicked step
        steps = crumb_steps(state)
        return (steps[picked][1] if picked < len(steps) else None) or state
    if trigger == MAP_OPEN_ID:
        return open_focus(state)
    if trigger in (MAP_CLEAR_ID, MAP_BG_ID):  # the button, or a click on empty space
        return clear_focus(state)
    if trigger == MAP_GRAPH_ID:
        return tap_state(state, tapped, stamp)
    if trigger == CHIP_TYPE:
        return {**state, "focus": picked, "tap": ["", 0]}
    if picked:
        return walk_to(state, picked)
    return state


def active_policy():
    """The active rulebook's settings, or None when there is none yet or it cannot be read."""
    try:
        version = get_active_version(get_settings().db_path)
    except (RulebookError, DatabaseBusyError):
        return None
    return version.rulebook.policy if version else None


def catalog_capabilities() -> list:
    """The active rulebook's capabilities (the Admin catalog's source). None yet: no patterns."""
    policy = active_policy()
    return policy.capabilities if policy else []


def agent_data() -> tuple[dict | None, str]:
    """G31: (the agent links to show, the "card changed" sentence). (None, "") without them."""
    folder = index_dir()
    if not (folder / LINKS_NAME).exists():  # the usual case before a rebuild: no database read
        return None, ""
    return shown_links(folder, active_policy())


def module_placed(graph: dict | None, module: str) -> str:
    """G11 H2: "AI tag, confirmed by Admin, 27 Nov" for a module name; "" when it is unknown."""
    path = next((p for p, e in (graph or {}).get("files", {}).items() if e["module"] == module), "")
    if not path:
        return ""
    return placed_text(placed_by(path, catalog_capabilities(), read_tags()))


def focus_placed(graph: dict | None, tags: dict, capability: str) -> str:
    """G11 H3: the level 1 focus panel line "Placed: 4 by folder pattern, 3 AI tag"."""
    if not capability:
        return ""
    files = {e["module"]: p for p, e in (graph or {}).get("files", {}).items()}
    paths = [files[m] for m in modules_in(graph, tags, capability) if m in files]
    return placed_counts(paths, catalog_capabilities(), read_tags())


def hit_buttons(graph: dict | None, text: str) -> list:
    return [
        dmc.Button(m, id={"type": HIT_TYPE, "name": m}, variant="subtle", size="xs")
        for m in search_hits(graph, text)
    ]


def register_da_capability_map_callbacks(app) -> None:
    @app.callback(
        Output(MAP_STATE_ID, "data"),
        # emptied here, in the same callback that reads it: a second callback would make a cycle
        Output(MAP_JUMP_ID, "value"),
        Input(MAP_BACK_ID, "n_clicks"),
        Input(MAP_TOP_BUTTON_ID, "n_clicks"),
        Input(MAP_JUMP_ID, "value"),
        Input({"type": CRUMB_STEP_TYPE, "index": ALL}, "n_clicks"),
        Input(MAP_OPEN_ID, "n_clicks"),
        Input(MAP_CLEAR_ID, "n_clicks"),
        Input(MAP_GRAPH_ID, "tapNode"),  # has a time stamp, so a second tap on a node still fires
        Input({"type": HIT_TYPE, "name": ALL}, "n_clicks"),
        Input({"type": CHIP_TYPE, "name": ALL}, "n_clicks"),
        Input(MAP_BG_ID, "data"),
        State(MAP_STATE_ID, "data"),
        prevent_initial_call=True,
    )
    def move(_back, _top, jump, _crumbs, _open, _clear, tap, _hits, _chips, _bg, state):
        tapped = (tap or {}).get("data")
        stamp = (tap or {}).get("timeStamp") or 0
        trigger = ctx.triggered_id
        picked = None
        if trigger == MAP_JUMP_ID:
            if not jump:  # the box was just emptied after a jump
                return no_update, no_update
            picked = jump
        if isinstance(trigger, dict):
            picked = trigger["index"] if trigger["type"] == CRUMB_STEP_TYPE else trigger["name"]
            clicks = {CRUMB_STEP_TYPE: _crumbs, CHIP_TYPE: _chips}.get(trigger["type"], _hits)
            if not any(clicks):
                return state, no_update  # the list was redrawn: not a real click
        known = (MAP_BACK_ID, MAP_TOP_BUTTON_ID, MAP_JUMP_ID, MAP_OPEN_ID, MAP_CLEAR_ID,
                 MAP_GRAPH_ID, MAP_BG_ID)
        kind = trigger if trigger in known else (trigger or {}).get("type", HIT_TYPE)
        return next_state(kind, state, tapped, picked, stamp), None

    @app.callback(
        Output(MAP_JUMP_ID, "data"),
        Input(LOCATION_ID, "pathname"),
        Input(MAP_STATE_ID, "data"),
    )
    def fill_jump(pathname, _state):
        """The module list (it follows the index, so it is refilled when the state changes)."""
        if pathname != MAP_PATH:
            return []
        return module_names(load_graph(index_dir()))

    @app.callback(
        Output(MAP_HOVER_ID, "children"),
        Output(MAP_HOVER_ID, "data-scope"),
        Input(MAP_GRAPH_ID, "mouseoverNodeData"),
        Input(MAP_STATE_ID, "data"),
        Input(LOCATION_ID, "pathname"),
        State(MAP_HOVER_ID, "data-scope"),
    )
    def show_hover(node, state, pathname, old_scope):
        """The card keeps the last bubble the mouse touched; it clears only when the level
        (capability or module) changes, not on a focus tap (G11-3)."""
        scope = f"{(state or {}).get('cap', '')}|{(state or {}).get('module', '')}"
        if pathname != MAP_PATH:
            return [], scope
        if ctx.triggered_id != MAP_GRAPH_ID:
            return ([], scope) if scope != old_scope else (no_update, scope)
        graph = load_graph(index_dir())
        tags = with_catalog_tags(graph, read_tags(), catalog_capabilities()) if graph else {}
        placed, agent = "", []
        if node and node.get("kind") == "module":
            placed = module_placed(graph, node["id"])
            agent = hover_agent_lines(agent_data()[0], node["id"])
        lines = hover_lines(graph, tags, node, placed, agent)
        return [dmc.Text(line, size="xs") for line in lines], scope

    # G6 C4: hook the picture once it is drawn, so a click on empty space clears the focus
    app.clientside_callback(
        BACKGROUND_TAP_JS,
        Output(MAP_HOOK_ID, "data"),
        Input(MAP_GRAPH_ID, "elements"),
    )

    @app.callback(
        Output(MAP_SHELL_ID, "style"),
        Output(MAP_GRAPH_ID, "elements"),
        Output(MAP_CRUMB_ID, "children"),
        Output(MAP_NOTE_ID, "children"),
        Output(MAP_DETAILS_ID, "children"),
        Output(MAP_HITS_ID, "children"),
        Output(MAP_FILTER_ID, "data"),
        Output(MAP_UNASSIGNED_ID, "children"),
        Output(MAP_CHIPS_ID, "children"),
        Output(MAP_PANEL_ID, "children"),
        Output(MAP_PICTURE_ID, "style"),
        Output(MAP_TABLE_ID, "style"),
        Output(MAP_TABLE_ID, "children"),
        Output(MAP_LEGEND_ID, "children"),
        Output(MAP_STATUS_ID, "children"),
        Output(MAP_AGENTS_BOX_ID, "style"),
        Input(MAP_VIEW_ID, "value"),
        Input(MAP_SORT_ID, "value"),
        Input(LOCATION_ID, "pathname"),
        Input(MAP_STATE_ID, "data"),
        Input(MAP_SEARCH_ID, "value"),
        Input(MAP_FILTER_ID, "value"),
        Input(MAP_SHOW_UNASSIGNED_ID, "checked"),
        Input(MAP_TOP_ID, "checked"),
        Input(MAP_MIN_CALLS_ID, "value"),
        Input(MAP_TWO_STEPS_ID, "checked"),
        Input(MAP_AGENTS_ID, "checked"),
    )
    def show_map(mode, sort, pathname, state, text, chosen, show_unassigned, top_only, min_calls,
                 two_steps, show_agents):
        gone = {"display": "none"}
        if pathname != MAP_PATH:
            return HIDDEN, [], "", "", [], [], [], [], [], [], {}, gone, [], [], "", gone
        graph = load_graph(index_dir())
        capabilities = catalog_capabilities()
        tags = with_catalog_tags(graph, read_tags(), capabilities) if graph else {}
        if mode == VIEW_LINKS:
            rows = links_table(graph, tags, also_map(graph, capabilities), chosen or "",
                               sort == SORT_FEWEST)
            return ({}, [], "", "", [], [], filter_options(graph, tags), [], [], [],
                    gone, {"padding": "16px"}, links_table_view(rows), [], "", gone)  # fmt: skip
        state = state or START_STATE
        opts = {"show_unassigned": bool(show_unassigned), "top_only": bool(top_only),
                "min_calls": int(min_calls or 1)}  # fmt: skip
        view = pick_view(graph, tags, state, chosen or "", capabilities, opts, bool(two_steps))
        if state.get("module") and view.details:
            view.details["placed"] = module_placed(graph, state["module"])
        agents, changed = agent_data()  # G31: they go in last, so nothing else counts them
        add_agent_links(view, graph, tags, agents, state, bool(show_agents), chosen or "")
        view.note = " ".join(x for x in (view.note, changed) if x)
        elements, _crumb, note, lines = render_map(view, state)
        crumb = crumb_view(state)
        details = [dmc.Text(line, size="sm") for line in lines]
        focus = state.get("focus", "")
        panel = panel_lines(focus, focus_panel(graph, tags, focus),
                            focus_placed(graph, tags, focus))  # fmt: skip
        head = unassigned_text(view.unassigned)
        header = [dmc.Anchor(head, href=ADMIN_LINK, size="sm")] if head else []
        # a click on a chip focuses that foundation, which shows its links (G6 C3)
        chips = [
            dmc.Button(chip_text(c), id={"type": CHIP_TYPE, "name": c["name"]}, variant="light",
                       size="compact-xs", mr="xs")
            for c in view.chips
        ]  # fmt: skip
        return ({}, elements, crumb, note, details, hit_buttons(graph, text or ""),
                filter_options(graph, tags), header, chips,
                [dmc.Text(line, size="sm") for line in panel],
                {}, gone, [], legend_view(state, bool(view.agent_edges)),
                status_line(view, state), {} if agents and agents["links"] else gone)  # fmt: skip
