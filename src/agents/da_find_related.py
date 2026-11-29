"""Find related programs (Fix G11 F2 to F4): from the programs already placed in one capability,
walk the module links and list the programs that look like they belong too. Plain code, no AI.

AS400 picture: a "where used" list. You start from a few programs you know and follow the calls
(both ways) to the programs around them, but you stop at the wall of another application area.
"""

import re
from pathlib import PurePosixPath

from agents.da_capability_map import _module_links
from agents.da_code_impact_graph import _capabilities

FIND_STEPS = 3  # how far from a seed program the walk goes
FIND_MAX = 30  # cards per run (used when the cards are made)
MIN_WORD = 3
STOP_WORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "all", "are", "not", "per", "its", "into",
    "of", "to", "in", "on", "by", "or", "an", "program", "programs", "module", "modules", "code",
    "data", "system", "service", "services", "common", "shared", "other", "general",
})  # fmt: skip
NO_SEEDS = "Assign one or two programs to this capability first, then Find related."


def words_of(name: str, description: str) -> list[str]:
    """The capability's name and description as lower case words: letters only, 3+ letters, no
    stop words, no repeats, first seen first."""
    found = re.findall(r"[a-z]+", f"{name} {description}".lower())
    return list(dict.fromkeys(w for w in found if len(w) >= MIN_WORD and w not in STOP_WORDS))


def _matches(words: list[str], path: str, entry: dict, summary: str) -> tuple[list[str], list[str]]:
    """(matched words, where they were found: file name, function names, summary)."""
    places = {
        "file name": PurePosixPath(path).stem.lower(),
        "function names": " ".join(entry.get("defs", {})).lower(),
        "summary": summary.lower(),
    }
    hit = [w for w in words if any(w in text for text in places.values())]
    where = [p for p, text in places.items() if any(w in text for w in words)]
    return hit, where


def _neighbours(graph: dict) -> dict[str, set[str]]:
    """module -> the modules it uses or that use it."""
    near: dict[str, set[str]] = {}
    for a, b in _module_links(graph):
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    return near


def find_related(graph: dict | None, tags: dict, capability: str, capabilities: list) -> dict:
    """`tags` are the tags with the catalog's patterns (`with_catalog_tags`), `capabilities` the
    catalog. Returns {"line": text when nothing can run, "seeds": [paths], "candidates": [...],
    "skipped": [paths with an open suggestion for another capability]}; each candidate is
    {"path", "module", "steps", "seed", "seed_links", "words", "where"}. Nothing is saved."""
    out: dict = {"line": "", "seeds": [], "candidates": [], "skipped": []}
    if not graph or not graph.get("files"):
        out["line"] = NO_SEEDS
        return out
    files = graph["files"]
    module_path = {e["module"]: p for p, e in files.items()}
    placed = _capabilities(graph, tags)  # module -> capability, approved only
    seeds = sorted(m for m, c in placed.items() if c == capability)
    out["seeds"] = [module_path[m] for m in seeds]
    if not seeds:
        out["line"] = NO_SEEDS
        return out
    wanted = next((c for c in capabilities if c.name == capability), None)
    words = words_of(capability, getattr(wanted, "description", ""))
    near = _neighbours(graph)
    # breadth first from every seed at once: the first visit is the fewest steps
    reached = {m: (0, m) for m in seeds}  # module -> (steps, nearest seed)
    frontier = list(seeds)
    for steps in range(1, FIND_STEPS + 1):
        step_next = []
        for module in frontier:
            for other in sorted(near.get(module, ())):
                if other in reached or other in placed:  # placed elsewhere (or a foundation): wall
                    continue
                reached[other] = (steps, reached[module][1])
                step_next.append(other)
        frontier = step_next
    seed_set = set(seeds)
    for module, (steps, seed) in reached.items():
        if steps == 0:
            continue
        path = module_path[module]
        entry = tags.get(path) if isinstance(tags.get(path), dict) else {}
        if entry.get("state") == "proposed" and entry.get("proposed_capability") not in (
            capability, ""
        ):
            out["skipped"].append(path)  # F7: an open suggestion for another capability
            continue
        hit, where = _matches(words, path, files[path], str(entry.get("summary", "")))
        out["candidates"].append({
            "path": path, "module": module, "steps": steps, "seed": module_path[seed],
            "seed_links": len(near.get(module, set()) & seed_set), "words": hit, "where": where,
        })
    out["candidates"].sort(
        key=lambda c: (c["steps"], -c["seed_links"], -len(c["words"]), c["path"]))  # fmt: skip
    out["skipped"].sort()
    return out
