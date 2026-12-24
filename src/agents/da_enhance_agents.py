"""The agent card of Enhance (Fix G38, Part 3): which agents his text or the found files point to,
and which of their files he may tick.

Plain code, no AI. The agents come from the agent links beside the index, and only when the
request's own rulebook has the Agent standard on (C9). With no agent data everything here gives
"nothing" and Enhance works as before. AS400 picture: you ask for one member and also see the
application it is in.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from agents.da_admin_index import index_dir
from agents.da_agent_items import AgentItem, agent_items
from agents.da_agent_links_store import shown_links, source_path
from agents.da_code_index import PIECES_NAME
from agents.da_code_splitter import MODULE_SYMBOL
from agents.da_enhance_checks import with_catalog
from agents.da_search_index import IndexFormatError, load_index_file, looks_secret
from pydantic_classes.da_enhance_models import Candidate
from pydantic_classes.da_rulebook_models import Policy

MAX_CARDS = 2  # C1


@dataclass(frozen=True)
class AgentCard:
    name: str
    enabled: bool
    description: str
    files: list[Candidate]  # the files he can tick, workflow file first; may be empty


def _agents(policy: Policy) -> dict[str, AgentItem]:
    return agent_items(shown_links(index_dir(), policy)[0]) or {}


def safe_index_files(directory: Path) -> dict[str, list[str]]:
    """Every code file of the index he may see, with its functions, classes and methods. The same
    three rules as `drop_unsafe_hits`: never a deprecated, restricted or secret-looking file. {}
    when the piece list is missing or damaged."""
    try:
        pieces = load_index_file(directory / PIECES_NAME).pieces
    except IndexFormatError:
        return {}
    unsafe = {p.path for p in pieces if p.deprecated or p.restricted or looks_secret(p.path)}
    files: dict[str, list[str]] = {}
    for piece in pieces:
        if piece.kind != "code" or piece.path in unsafe:
            continue
        symbols = files.setdefault(piece.path, [])
        if piece.symbol and piece.symbol != MODULE_SYMBOL and piece.symbol not in symbols:
            symbols.append(piece.symbol)
    return files


def named_agents(text: str, names: list[str]) -> list[str]:
    """The agents his text names, in the order of the text. Capitals, spaces and underscores do not
    matter (C1). A name counts as a whole word, and inside a longer name only the longer one counts:
    "rate check" is RATE_CHECK and not also RATE."""
    found: list[tuple[int, int, str]] = []
    for name in names:
        letters = [re.escape(letter) for letter in re.sub(r"[\s_]+", "", name)]
        if letters:
            pattern = r"(?<![^\W_])" + r"[\s_]*".join(letters) + r"(?![^\W_])"
            found += [(*m.span(), name) for m in re.finditer(pattern, text, re.IGNORECASE)]
    whole = [
        (start, end, name)
        for start, end, name in found
        if not any(s <= start and end <= e and e - s > end - start for s, e, _ in found)
    ]
    return list(dict.fromkeys(name for _start, _end, name in sorted(whole)))


def with_agent_files(
    text: str, candidates: list[Candidate], policy: Policy
) -> tuple[list[Candidate], list[str]]:
    """(the found files plus the files of the agent cards, the names of the cards). Unchanged, with
    no names, when no agent is meant or there is no agent data."""
    items = _agents(policy)
    named = named_agents(text, list(items))
    names = _card_names(items, named, candidates)
    in_index = {source_path(p): p for p in safe_index_files(index_dir())} if names else {}
    if not in_index:
        return candidates, []
    found = {source_path(c.path): c for c in candidates}
    for path in (path for name in names for path in items[name].files):
        if path in in_index and path not in found:
            card_file = Candidate(path=in_index[path], how_found="agent")
            found[path] = with_catalog(card_file, policy.capabilities)
    if not any(c.best_match for c in candidates):  # C3: only the agent's name matched
        workflows = [items[name].workflow for name in names if name in named]
        best = next((path for path in workflows if path in found), None)
        if best:
            found[best] = found[best].model_copy(update={"best_match": True})
    return sorted(found.values(), key=lambda c: not c.best_match), names


def _card_names(
    items: dict[str, AgentItem], named: list[str], candidates: list[Candidate]
) -> list[str]:
    """Best match first: an agent of the best found file (one he names goes before the others), the
    agents he names, then the agents of the other found files."""
    owners = [
        (c.best_match, [n for n, item in items.items() if source_path(c.path) in item.files])
        for c in candidates
    ]
    of_best = next((names for best, names in owners if best), [])
    first = [name for name in named if name in of_best] or of_best
    others = [name for _best, names in owners for name in names]
    return list(dict.fromkeys([*first[:1], *named, *others]))[:MAX_CARDS]


def agent_cards(names: list[str], candidates: list[Candidate], policy: Policy) -> list[AgentCard]:
    """The cards of a saved search, for the page. An agent or a file that the index no longer knows
    stands in no card: its candidate then shows in the normal list."""
    if not names:
        return []
    items, found = _agents(policy), {source_path(c.path): c for c in candidates}
    return [
        AgentCard(name, items[name].enabled, items[name].description,
                  [found[path] for path in items[name].files if path in found])
        for name in names if name in items
    ]  # fmt: skip
