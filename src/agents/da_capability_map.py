"""Plain nodes and edges for the capability map (Upgrade G, G4b/d/e/g). No AI, no drawing library.

AS400 picture: the data behind a "work with program references" screen. This file only says WHAT to
draw (nodes and edges as plain dicts). The one layout file that draws it is
layouts/da_capability_map_view.py, so swapping the drawing library changes that file only.
Module names only (agents.limits), never a folder path.
"""

from dataclasses import dataclass, field

from agents.da_agent_links_store import links_of, module_path, writer_module
from agents.da_code_graph import IMPORTS, file_module
from agents.da_code_impact_graph import _capabilities, _target_module

MAX_NODES = 300
UNASSIGNED = "Unassigned"
EMPTY_TEXT = "Run a Full rebuild to draw the map"


@dataclass
class MapView:
    nodes: list[dict] = field(default_factory=list)  # id, label, kind, size, faded, capability
    edges: list[dict] = field(default_factory=list)  # source, target, weight
    note: str = ""  # "Showing 300 of N, narrow with search", or the empty-graph text
    details: dict = field(default_factory=dict)  # module view: functions, callers, callees...
    unassigned: int = 0  # G6: programs hidden in Unassigned (header count)
    chips: list[dict] = field(default_factory=list)  # G6: Shared foundations, name + used_by
    total_links: int = 0  # G11 W6: level 1, every link between capabilities before the cuts
    # G31 V2: agent lines and the bubbles only they need. Kept apart from `nodes` and `edges`, so no
    # size, role, count or cut can change (V4).
    agent_edges: list[dict] = field(default_factory=list)  # source (reader), target (writer)
    agent_nodes: list[dict] = field(default_factory=list)


def _module_capabilities(graph: dict, tags: dict) -> dict[str, str]:
    caps = _capabilities(graph, tags)
    return {e["module"]: caps.get(e["module"], UNASSIGNED) for e in graph["files"].values()}


def _module_links(graph: dict) -> dict[tuple[str, str], int]:
    """(from module, to module) -> number of provable links. Self links are left out."""
    modules = {e["module"] for e in graph["files"].values()}
    links: dict[tuple[str, str], int] = {}
    for entry in graph["files"].values():
        for kind, _source, target in entry.get("edges", []):
            owner = target if kind == IMPORTS else _target_module(target, modules)
            if owner in modules and owner != entry["module"]:
                key = (entry["module"], owner)
                links[key] = links.get(key, 0) + 1
    return links


HUB_MIN = 5  # G11 W1: used by this many modules or more is a Hub
ROLE_FOCUS, ROLE_HUB, ROLE_NOBODY, ROLE_NORMAL, ROLE_OUTSIDE, ROLE_LIGHTER = (
    "focus", "hub", "nobody", "normal", "outside", "lighter")  # fmt: skip


def _used_by_counts(links: dict[tuple[str, str], int]) -> dict[str, int]:
    """module -> how many different modules use it."""
    users: dict[str, set[str]] = {}
    for a, b in links:
        users.setdefault(b, set()).add(a)
    return {m: len(u) for m, u in users.items()}


def _role(used_by: int) -> str:
    """Hub, Used by nobody (an entry point or unused code, never called "dead") or Normal."""
    return ROLE_HUB if used_by >= HUB_MIN else ROLE_NOBODY if used_by == 0 else ROLE_NORMAL


def _size_by_links(nodes: list[dict], edges: list[dict]) -> None:
    """G11 W2: a bubble grows with the links that touch it in this view (the page caps it at 3x)."""
    touching: dict[str, int] = {}
    for edge in edges:
        for end in (edge["source"], edge["target"]):
            touching[end] = touching.get(end, 0) + 1
    for node in nodes:
        if node["kind"] != "function":
            node["size"] = max(touching.get(node["id"], 0), 1)


def _empty(graph: dict | None) -> bool:
    return not graph or not graph.get("files")


def _cap_nodes(graph: dict, caps: dict[str, str]) -> dict[str, dict]:
    nodes: dict[str, dict] = {}
    for capability in caps.values():
        node = nodes.setdefault(capability, _node(capability, capability, "capability", 0))
        node["size"] += 1
    return nodes


def _node(node_id: str, label: str, kind: str, size: int, faded: bool = False) -> dict:
    return {"id": node_id, "label": label, "kind": kind, "size": size, "faded": faded}


def _cap(nodes: list[dict], edges: list[dict], links: dict[str, int]) -> MapView:
    """Keep the MAX_NODES nodes with most links; drop edges that lose an end."""
    total = len(nodes)
    if total > MAX_NODES:
        nodes = sorted(nodes, key=lambda n: (-links.get(n["id"], 0), n["id"]))[:MAX_NODES]
        kept = {n["id"] for n in nodes}
        edges = [e for e in edges if e["source"] in kept and e["target"] in kept]
        return MapView(nodes, edges, f"Showing {MAX_NODES} of {total}, narrow with search")
    return MapView(nodes, edges)


def _degree(edges: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for edge in edges:
        for end in (edge["source"], edge["target"]):
            out[end] = out.get(end, 0) + edge["weight"]
    return out


def capabilities_view(graph: dict | None, tags: dict, highlight: str = "") -> MapView:
    """Level 1: a bubble per capability (size = modules), lines = links between capabilities.
    `highlight` is the capability filter: the other bubbles stay but fade."""
    if _empty(graph):
        return MapView(note=EMPTY_TEXT)
    caps = _module_capabilities(graph, tags)
    nodes = _cap_nodes(graph, caps)
    weights: dict[tuple[str, str], int] = {}
    for (a, b), count in _module_links(graph).items():
        pair = tuple(sorted((caps[a], caps[b])))
        if pair[0] != pair[1]:
            weights[pair] = weights.get(pair, 0) + count
    edges = [{"source": a, "target": b, "weight": w} for (a, b), w in sorted(weights.items())]
    if highlight:
        for node in nodes.values():
            node["faded"] = node["id"] != highlight
    return _cap(sorted(nodes.values(), key=lambda n: n["id"]), edges, _degree(edges))


DEFAULT_MIN_CALLS = 3  # G6 C2: slider "Show links with at least N calls" (1 to 20)
TOP_LINKS = 3  # G6 C2: "Top 3 links per capability"


def _top_links(edges: list[dict]) -> list[dict]:
    """Strongest first; an edge is drawn only while both ends have fewer than TOP_LINKS drawn."""
    drawn: dict[str, int] = {}
    kept = []
    for edge in sorted(edges, key=lambda e: (-e["weight"], e["source"], e["target"])):
        ends = (edge["source"], edge["target"])
        if all(drawn.get(end, 0) < TOP_LINKS for end in ends):
            kept.append(edge)
            for end in ends:
                drawn[end] = drawn.get(end, 0) + 1
    return sorted(kept, key=lambda e: (e["source"], e["target"]))


def readable_view(
    graph: dict | None,
    tags: dict,
    foundations: frozenset[str] = frozenset(),
    also: dict[str, list[str]] | None = None,
    show_unassigned: bool = False,
    min_calls: int = DEFAULT_MIN_CALLS,
    top_only: bool = True,
    focus: str = "",
) -> MapView:
    """G6 C1/C2/C3: the level-1 map made readable. Unassigned is hidden (its count goes to
    `view.unassigned`), links under `min_calls` and beyond the top 3 per capability are hidden,
    Shared foundations leave the picture and become `view.chips` ("Config, used by 9
    capabilities"). Around the `focus` capability every link shows. `also` maps a module name to
    the other capabilities it is in; each becomes one dashed edge (`also: True`)."""
    view = capabilities_view(graph, tags)
    if _empty(graph):
        return view
    full = view.edges
    view.total_links = len(full)
    view.unassigned = next((n["size"] for n in view.nodes if n["id"] == UNASSIGNED), 0)
    only_unassigned = {n["id"] for n in view.nodes} == {UNASSIGNED}  # nothing else to draw
    hide_it = not (show_unassigned or only_unassigned)
    hidden = set(foundations) | ({UNASSIGNED} if hide_it else set())
    # hidden ends are dropped first, so a foundation or Unassigned never uses up a "top 3" slot
    strong = [e for e in full if e["weight"] >= min_calls
              and not {e["source"], e["target"]} & (hidden - {focus})]  # fmt: skip
    edges = _top_links(strong) if top_only else strong
    if focus:
        around = [e for e in full if focus in (e["source"], e["target"])]
        edges = [e for e in edges if e not in around] + around
        hidden -= {focus}
    caps = _module_capabilities(graph, tags)
    for module, others in (also or {}).items():
        for other in others:
            main = caps.get(module, UNASSIGNED)
            a, b = sorted((main, other))
            # one dashed link per pair (many modules share a pair), none to a hidden end
            if main != other and not {a, b} & hidden and not any(
                e.get("also") and (e["source"], e["target"]) == (a, b) for e in edges
            ):
                # G6-b: a dashed link obeys the top-3 cut too, except around the focused capability
                full_up = any(sum(x in (e["source"], e["target"]) for e in edges) >= TOP_LINKS
                              for x in (a, b))  # fmt: skip
                if top_only and full_up and focus not in (a, b):
                    continue
                edges.append({"source": a, "target": b, "weight": 1, "also": True})
    view.chips = [
        {"name": name, "used_by": len({x for e in full for x in (e["source"], e["target"])
                                        if name in (e["source"], e["target"]) and x != name})}
        for name in sorted(foundations & {n["id"] for n in view.nodes} - {focus})
    ]  # fmt: skip
    view.nodes = [n for n in view.nodes if n["id"] not in hidden]
    kept = {n["id"] for n in view.nodes}
    view.edges = [e for e in edges if e["source"] in kept and e["target"] in kept]
    for edge in view.edges:  # G6 C4: arrows only on the links of the focused capability
        edge["focused"] = bool(focus) and focus in (edge["source"], edge["target"])
    if focus:  # the focus and its direct neighbours stay bright
        ends = [(e["source"], e["target"]) for e in view.edges if e["focused"]]
        bright = {focus} | {x for pair in ends for x in pair}
        for node in view.nodes:
            node["faded"] = node["id"] not in bright
    return view


def focus_panel(graph: dict | None, tags: dict, capability: str) -> dict:
    """G6 C4 side panel: links out and in (other capability, calls, programs) and the top 5 programs
    that make the calls. Plain data; the page words it."""
    panel = {"out": [], "in": [], "top_programs": []}
    if _empty(graph):
        return panel
    caps = _module_capabilities(graph, tags)
    sides: dict[str, dict[str, dict]] = {"out": {}, "in": {}}
    by_program: dict[str, int] = {}
    for (a, b), count in _module_links(graph).items():
        if (caps[a] == capability) == (caps[b] == capability):
            continue
        side, other, caller = ("out", caps[b], a) if caps[a] == capability else ("in", caps[a], a)
        row = sides[side].setdefault(other, {"capability": other, "calls": 0, "programs": set()})
        row["calls"] += count
        row["programs"].add(caller)
        by_program[caller] = by_program.get(caller, 0) + count
    for side, rows in sides.items():
        panel[side] = sorted(
            ({**r, "programs": len(r["programs"])} for r in rows.values()),
            key=lambda r: (-r["calls"], r["capability"]),
        )
    top = sorted(by_program.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    panel["top_programs"] = [{"module": m, "calls": c} for m, c in top]
    return panel


def links_table(
    graph: dict | None, tags: dict, also: dict[str, list[str]] | None = None,
    capability: str = "", fewest_first: bool = False,
) -> list[dict]:  # fmt: skip
    """G6 C6: one row per capability pair "from calls to": calls, programs (distinct callers).
    Strongest first (or weakest first). `capability` keeps rows with that name at either end.
    A module's also-in capability gets a row marked `also` (no call count, it is a membership)."""
    if _empty(graph):
        return []
    caps = _module_capabilities(graph, tags)
    rows: dict[tuple[str, str], dict] = {}
    for (a, b), count in _module_links(graph).items():
        if caps[a] == caps[b]:
            continue
        row = rows.setdefault((caps[a], caps[b]), {"from": caps[a], "to": caps[b], "calls": 0,
                                                   "programs": set(), "also": False})  # fmt: skip
        row["calls"] += count
        row["programs"].add(a)
    for module, others in (also or {}).items():
        for other in others:
            main = caps.get(module, UNASSIGNED)
            if main != other:
                rows.setdefault((main, other), {"from": main, "to": other, "calls": 0,
                                                "programs": set(), "also": True})  # fmt: skip
                rows[(main, other)]["programs"].add(module)
    out = [{**r, "programs": len(r["programs"])} for r in rows.values()]
    if capability:
        out = [r for r in out if capability in (r["from"], r["to"])]
    sign = 1 if fewest_first else -1
    return sorted(out, key=lambda r: (sign * r["calls"], r["from"], r["to"]))


def capability_view(
    graph: dict | None, tags: dict, capability: str, highlight: str = ""
) -> MapView:
    """Level 2: the modules of one capability and their links; other capabilities that they link
    to show as faded bubbles. `highlight` (the filter): only that capability's nodes stay solid."""
    if _empty(graph):
        return MapView(note=EMPTY_TEXT)
    caps = _module_capabilities(graph, tags)
    inside = sorted(m for m, c in caps.items() if c == capability)
    nodes = {m: _node(m, m, "module", 1) for m in inside}
    module_links = _module_links(graph)
    used_by = _used_by_counts(module_links)
    for m in inside:
        nodes[m]["role"] = _role(used_by.get(m, 0))
    weights: dict[tuple[str, str], int] = {}
    for (a, b), count in module_links.items():
        if a not in nodes and b not in nodes:
            continue
        ends = []
        for m in (a, b):
            if m in nodes:
                ends.append(m)
            else:
                other = _node(caps[m], caps[m], "capability", 0, faded=True)
                other["role"] = ROLE_OUTSIDE
                nodes.setdefault(caps[m], other)
                ends.append(caps[m])
        weights[(ends[0], ends[1])] = weights.get((ends[0], ends[1]), 0) + count
    edges = [{"source": a, "target": b, "weight": w} for (a, b), w in sorted(weights.items())]
    _size_by_links(list(nodes.values()), edges)
    if highlight:
        for node in nodes.values():
            owner = node["id"] if node["kind"] == "capability" else capability
            node["faded"] = owner != highlight
    return _cap(list(nodes.values()), edges, _degree(edges))


def module_view(
    graph: dict | None, tags: dict, module: str, highlight: str = "", two_steps: bool = False
) -> MapView:  # fmt: skip
    """Level 3: one module's functions, who calls it, who it calls, capability, unresolved calls.
    `highlight` (the filter): only nodes of that capability stay solid. `two_steps` (G11 W7) adds
    the users of the callers as faded nodes with dashed links."""
    if _empty(graph):
        return MapView(note=EMPTY_TEXT)
    caps = _module_capabilities(graph, tags)
    links = _module_links(graph)
    entry = next((e for e in graph["files"].values() if e["module"] == module), None)
    if entry is None:
        return MapView(note=f"{module} is not in the map")
    callers = sorted(a for (a, b) in links if b == module)
    callees = sorted(b for (a, b) in links if a == module)
    used_by = _used_by_counts(links)
    nodes = [_node(module, module, "module", 1)]
    nodes[0]["role"] = ROLE_FOCUS
    nodes += [_node(f"{module}.{n}", n, "function", 1) for n in sorted(entry.get("defs", {}))]
    for m in sorted({*callers, *callees}):
        outside = caps[m] != caps[module]  # only a module of another capability fades (G11 W1)
        node = _node(m, m, "module", 1, faded=outside)
        node["role"] = ROLE_OUTSIDE if outside else _role(used_by.get(m, 0))
        nodes.append(node)
    edges = [{"source": a, "target": module, "weight": links[(a, module)]} for a in callers]
    edges += [{"source": module, "target": b, "weight": links[(module, b)]} for b in callees]
    _size_by_links(nodes, edges)
    far = _add_second_step(nodes, edges, links, module, callers, callees) if two_steps else []
    if highlight:
        for node in nodes:
            owner = caps.get(node["id"], caps[module]) if node["kind"] == "module" else caps[module]
            node["faded"] = owner != highlight
    view = _cap(nodes, edges, _degree(edges))
    view.details = {
        "capability": caps[module],
        "functions": sorted(entry.get("defs", {})),
        "callers": callers,
        "callees": callees,
        "unresolved": entry.get("unresolved", 0),
    }
    if two_steps:
        view.details["affected_2"] = len(far)
    return view


def _add_second_step(nodes, edges, links, module, callers, callees) -> list[str]:
    """G11 W7: modules that use a caller, shown lighter; the link to the caller is dashed."""
    far = sorted({a for (a, b) in links if b in callers} - {module, *callers, *callees})
    for m in far:
        node = _node(m, m, "module", 1, faded=True)
        node["role"] = ROLE_LIGHTER
        nodes.append(node)
    edges += [{"source": a, "target": b, "weight": w, "also": True}
              for (a, b), w in sorted(links.items()) if a in far and b in callers]  # fmt: skip
    return far


def add_agent_links(
    view: MapView, graph: dict | None, tags: dict, data: dict | None, state: dict,
    switch_on: bool, highlight: str = "",
) -> None:  # fmt: skip
    """G31 V2 to V4: puts the agent lines of this level into the view, from reader to writer. An
    opened module shows its own lines without the switch. At the top level a line needs both
    bubbles; below it a missing other end is added as a small bubble."""
    if data is None or not view.nodes:
        return
    caps = _module_capabilities(graph, tags)
    shown = {n["id"] for n in view.nodes}
    module, capability = state.get("module", ""), state.get("cap", "")
    pairs = _agent_pairs(data) if switch_on else set()
    if module:
        pairs = {p for p in pairs if shown.issuperset(p)} | _module_agent_pairs(data, module)
    pairs = {(a, b) for a, b in pairs if a in caps and b in caps}
    if capability and not module:
        pairs = {(a, b) for a, b in pairs if capability in (caps[a], caps[b])}

    def bubble(name: str) -> str:
        return name if module or caps[name] == capability else caps[name]

    lines = sorted({(bubble(a), bubble(b)) for a, b in pairs} - {(x, x) for x in shown})
    for ends in lines:
        # a missing module of this capability was cut from a picture that is too full (MAX_NODES)
        missing = [x for x in ends if x not in shown]
        if missing and not module and (not capability or any(x in caps for x in missing)):
            continue
        for name in missing:
            shown.add(name)
            view.agent_nodes.append(_agent_node(name, graph, caps, module, highlight))
        view.agent_edges.append({"source": ends[0], "target": ends[1]})


def _agent_pairs(data: dict) -> set[tuple[str, str]]:
    """(reading module, writing module) for every saved link."""
    pairs = {(file_module(x["file"]), writer_module(data, x)) for x in data["links"]}
    return {(a, b) for a, b in pairs if a != b}


def _module_agent_pairs(data: dict, module: str) -> set[tuple[str, str]]:
    _agents, reads, read_by = links_of(data, module_path(data, module))
    pairs = {(module, writer_module(data, x)) for x in reads}
    pairs |= {(file_module(x["file"]), module) for x in read_by}
    return {(a, b) for a, b in pairs if a != b}


def _agent_node(name: str, graph: dict, caps: dict, module: str, highlight: str) -> dict:
    """The other end of an agent line. Size 0: it is drawn as small as the smallest bubble."""
    kind = "module" if module else "capability"
    owner = caps.get(name, name)
    outside = not module or owner != caps[module]
    node = _node(name, name.rsplit(".", 1)[-1] if module else name, kind, 0,
                 faded=owner != highlight if highlight else outside)  # fmt: skip
    used_by = _used_by_counts(_module_links(graph)).get(name, 0)
    node["role"] = ROLE_OUTSIDE if outside else _role(used_by)
    return node


def search(graph: dict | None, text: str) -> list[str]:
    """Modules whose name, or one of whose function names, contains `text` (not case sensitive)."""
    needle = text.strip().lower()
    if _empty(graph) or not needle:
        return []
    found = [
        e["module"]
        for e in graph["files"].values()
        if any(needle in name.lower() for name in [e["module"], *e.get("defs", {})])
    ]
    return sorted(found)


def hover_facts(graph: dict | None, tags: dict, kind: str, name: str) -> dict:
    """G11 W3: the numbers behind the hover card, plain dicts. Empty when the item is unknown.
    A module also gets its path from `src/` down (the graph keeps no server path)."""
    if _empty(graph):
        return {}
    links = _module_links(graph)
    if kind == "module":
        path, entry = next(((p, e) for p, e in graph["files"].items() if e["module"] == name),
                           (None, None))
        if entry is None:
            return {}
        return {"path": path, "capability": _module_capabilities(graph, tags)[name],
                "used_by": sum(b == name for _a, b in links),
                "uses": sum(a == name for a, _b in links),
                "functions": len(entry.get("defs", {})), "unresolved": entry.get("unresolved", 0)}
    if kind == "capability":
        caps = _module_capabilities(graph, tags)
        return {"programs": sum(c == name for c in caps.values()),
                "links_in": sum(caps[b] == name != caps[a] for a, b in links),
                "links_out": sum(caps[a] == name != caps[b] for a, b in links)}
    return {}


def modules_in(graph: dict | None, tags: dict, capability: str) -> list[str]:
    """The capability filter: module names of one capability (Unassigned included)."""
    if _empty(graph):
        return []
    return sorted(m for m, c in _module_capabilities(graph, tags).items() if c == capability)
