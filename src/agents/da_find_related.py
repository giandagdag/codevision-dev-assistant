"""Find related programs (Fix G11 F2 to F4): from the programs already placed in one capability,
walk the module links and list the programs that look like they belong too. Plain code, no AI.

AS400 picture: a "where used" list. You start from a few programs you know and follow the calls
(both ways) to the programs around them, but you stop at the wall of another application area.
"""

import json
import re
from datetime import datetime
from pathlib import Path, PurePosixPath

from agents.da_admin_index import index_dir
from agents.da_capability_map import _module_links
from agents.da_code_impact_graph import _capabilities
from agents.da_safe_replace import replace_file

FIND_STEPS = 3  # how far from a seed program the walk goes
FIND_MAX = 30  # cards per run (used when the cards are made)
MIN_WORD = 3
STOP_WORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "all", "are", "not", "per", "its", "into",
    "of", "to", "in", "on", "by", "or", "an", "program", "programs", "module", "modules", "code",
    "data", "system", "service", "services", "common", "shared", "other", "general",
})  # fmt: skip
NO_INDEX = "Build the code index first (Admin, Index tab), then Find related."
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


REJECTS_NAME = "da_find_rejects.json"


def read_find_rejects(directory: Path | None = None) -> dict[str, list[str]]:
    """F8: path -> the capabilities Admin said no to for it. Missing or damaged = none."""
    try:
        raw = json.loads(((directory or index_dir()) / REJECTS_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def remember_find_reject(path: str, capability: str, directory: Path | None = None) -> None:
    folder = directory or index_dir()
    folder.mkdir(parents=True, exist_ok=True)
    rejects = read_find_rejects(folder)
    if capability not in rejects.get(path, []):
        rejects[path] = [*rejects.get(path, []), capability]
    side = folder / (REJECTS_NAME + ".new")
    side.write_text(json.dumps(rejects, indent=1), encoding="utf-8")
    replace_file(side, folder / REJECTS_NAME)


def find_related(
    graph: dict | None, tags: dict, capability: str, capabilities: list,
    rejects: dict | None = None,
) -> dict:
    """`tags` are the tags with the catalog's patterns (`with_catalog_tags`), `capabilities` the
    catalog. Returns {"line": text when nothing can run, "seeds": [paths], "candidates": [...],
    "skipped": [paths with an open suggestion for another capability]}; each candidate is
    {"path", "module", "steps", "seed", "seed_links", "words", "where"}. Nothing is saved."""
    out: dict = {"line": "", "seeds": [], "candidates": [], "skipped": [], "elsewhere": {}}
    if not graph or not graph.get("files"):
        out["line"] = NO_INDEX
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
    links = _module_links(graph)
    # breadth first from every seed at once: the first visit is the fewest steps
    reached = {m: (0, m) for m in seeds}  # module -> (steps, nearest seed)
    frontier = list(seeds)
    walls: dict[str, str] = {}  # I8: linked programs we stopped at, module -> its capability
    for steps in range(1, FIND_STEPS + 1):
        step_next = []
        for module in frontier:
            for other in sorted(near.get(module, ())):
                if other in reached:
                    continue
                if other in placed:  # placed elsewhere (or a foundation): wall
                    walls[other] = placed[other]
                    continue
                reached[other] = (steps, reached[module][1])
                step_next.append(other)
        frontier = step_next
    for name in walls.values():
        out["elsewhere"][name] = out["elsewhere"].get(name, 0) + 1
    seed_set = set(seeds)
    for module, (steps, seed) in reached.items():
        if steps == 0:
            continue
        path = module_path[module]
        if capability in (rejects or {}).get(path, []):
            continue  # F8: Admin said no to this pair
        entry = tags.get(path) if isinstance(tags.get(path), dict) else {}
        if entry.get("state") == "proposed" and entry.get("proposed_capability") not in (
            capability, ""
        ):
            out["skipped"].append(path)  # F7: an open suggestion for another capability
            continue
        hit, where = _matches(words, path, files[path], str(entry.get("summary", "")))
        calls = (seed, module) in links  # F6: who calls whom, only provable for one step
        called = (module, seed) in links
        out["candidates"].append({
            "path": path, "module": module, "steps": steps, "seed": module_path[seed],
            "seed_links": len(near.get(module, set()) & seed_set), "words": hit, "where": where,
            "direction": "" if steps != 1 else "both" if calls and called else
            "seed calls it" if calls else "it calls seed",
        })
    out["candidates"].sort(
        key=lambda c: (c["steps"], -c["seed_links"], -len(c["words"]), c["path"]))  # fmt: skip
    out["skipped"].sort()
    return out


# --- cards (F5 to F7, F10): the candidates become review-queue cards, never saved by themselves ---

SOURCE = "find"
FIND_EVENT = "find_related_run"


def confidence(candidate: dict) -> str:
    """F5: high = 1 step and a word; medium = 1 step, or 2 steps and a word; low = the rest."""
    steps, word = candidate["steps"], bool(candidate["words"])
    if steps == 1:
        return "high" if word else "medium"
    return "medium" if steps == 2 and word else "low"


def why(candidate: dict) -> str:
    """F6: the plain-code reason shown under "Why?". Paths run from `src/` down."""
    seed = PurePosixPath(candidate["seed"]).stem
    steps = candidate["steps"]
    text = f"{steps} step{'s' if steps != 1 else ''} from {seed}"
    text += {
        "seed calls it": f" ({seed} calls it)", "it calls seed": f" (it calls {seed})",
        "both": f" ({seed} and it call each other)",
    }.get(candidate.get("direction", ""), "") + "."
    if candidate["words"]:
        text += f" Words: {', '.join(candidate['words'])} ({', '.join(candidate['where'])})."
    return text


EVIDENCE_NAMES = 3  # how many linked programs the evidence line names


def evidence_lines(
    graph: dict | None, tags: dict, cards: list, capabilities: list
) -> dict[str, str]:
    """F9: path -> "Linked to 3 Markdown programs: a, b, c. Words: markdown (function names)."
    for AI tag cards, plain code from the module links and words. `tags` carry the catalog's
    patterns. Cards of a module the graph does not know get no line."""
    if not graph or not graph.get("files"):
        return {}
    files = graph["files"]
    near = _neighbours(graph)
    placed = _capabilities(graph, tags)
    by_module = {e["module"]: p for p, e in files.items()}
    out: dict[str, str] = {}
    for card in cards:
        if card.path not in files or not card.capability:
            continue
        mine = sorted(
            by_module[m] for m in near.get(files[card.path]["module"], ())
            if placed.get(m) == card.capability)
        wanted = next((c for c in capabilities if c.name == card.capability), None)
        entry = tags.get(card.path) if isinstance(tags.get(card.path), dict) else {}
        hit, where = _matches(
            words_of(card.capability, getattr(wanted, "description", "")), card.path,
            files[card.path], str(entry.get("summary", "")))
        parts = []
        if mine:
            more = ", ..." if len(mine) > EVIDENCE_NAMES else ""
            names = ", ".join(mine[:EVIDENCE_NAMES]) + more
            parts.append(f"Linked to {len(mine)} {card.capability} program"
                         f"{'s' if len(mine) != 1 else ''}: {names}.")
        if hit:
            parts.append(f"Words: {', '.join(hit)} ({', '.join(where)}).")
        none = f"No links to {card.capability} programs, no matching words."
        out[card.path] = " ".join(parts) or none
    return out


def result_line(capability: str, cards: int, skipped: int) -> str:
    """F7: the line shown after a run."""
    line = f"Find related for {capability}: {cards} suggestion{'s' if cards != 1 else ''}"
    if skipped:
        line += (f", {skipped} program{'s' if skipped != 1 else ''} skipped "
                 "(they already have an open suggestion)")
    return line + "."


def nothing_found_line(capability: str, elsewhere: dict[str, int]) -> str:
    """I8: why a run made 0 cards, with the counts of linked programs that are already placed."""
    if not elsewhere:
        return f"No unplaced programs are linked to {capability} within {FIND_STEPS} steps."
    total = sum(elsewhere.values())
    names = ", ".join(f"{n} {c}" for n, c in sorted(elsewhere.items(), key=lambda i: (-i[1], i[0])))
    return (
        f"Find related for {capability}: 0 suggestions. {total} program{'s' if total != 1 else ''} "
        f"{'are' if total != 1 else 'is'} linked within {FIND_STEPS} steps, but "
        f"{'all are' if total != 1 else 'it is'} already in a capability ({names}). "
        "Only unplaced programs can be suggested."
    )


def write_find_cards(
    graph: dict | None, capability: str, capabilities: list, who: str = "", directory=None,
) -> dict:
    """Run Find related and save the cards in the tag file. Returns find_related's result plus
    "cards" (how many) and "line" (the F7 text). An open Find card of ours for this capability is
    refreshed, an old one that no longer fits is dropped (its AI tag put back); nothing else of
    Admin's or the AI's is touched."""
    from agents.da_admin_audit import add_admin_event
    from agents.da_admin_tag_store import read_store, save_store
    from agents.da_code_impact_graph import with_catalog_tags

    store = read_store(directory)
    tags = store["modules"]
    seen = with_catalog_tags(graph, tags, capabilities) if graph else tags
    result = find_related(graph, seen, capability, capabilities, read_find_rejects(directory))
    result["cards"] = 0
    if result["line"]:  # no seeds: nothing runs, nothing is audited
        return result
    for path, entry in list(tags.items()):  # our open cards for this capability are redone
        if (isinstance(entry, dict) and entry.get("source") == SOURCE
                and entry.get("state") == "proposed"
                and entry.get("proposed_capability") == capability):
            before = entry.get("ai")
            if isinstance(before, dict):
                tags[path] = before
            else:
                del tags[path]
    chosen = result["candidates"][:FIND_MAX]
    when = datetime.now().isoformat(timespec="seconds")  # I10: "Newest first" puts these on top
    for c in chosen:
        ai = tags.get(c["path"])
        tags[c["path"]] = {
            **(ai or {"summary": ""}), "proposed_capability": capability,
            "confidence": confidence(c), "reason": why(c), "state": "proposed", "source": SOURCE,
            "steps": c["steps"], "seed": c["seed"], "words": c["words"], "tagged_at": when,
            **({"ai": ai} if ai else {}),
        }
    save_store(store, directory)
    result["cards"] = len(chosen)
    result["line"] = result_line(capability, len(chosen), len(result["skipped"]))
    if not chosen and not result["skipped"]:
        result["line"] = nothing_found_line(capability, result["elsewhere"])
    add_admin_event(  # F10: counts only, no code and no summaries
        FIND_EVENT, who,
        f"{capability}: {len(result['seeds'])} seeds, {len(chosen)} cards, "
        f"{len(result['skipped'])} skipped", directory)
    return result
