"""Upgrade I A1: place modules on components and list calls that break the layer rules. No AI.

Plain code on the rules the Admin saved in the charter. AS400 picture: a cross-reference of which
program calls which, checked against a table of allowed calls. The code is only READ.
"""

import ast
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

from agents.da_code_graph import file_module
from agents.da_rule_impact import modules_importing
from pydantic_classes.da_rulebook_models import ArchComponent, ArchRules

URL_MARKS = ("://", "www.")


@dataclass(frozen=True)
class Break:
    file: str
    line: int
    from_component: str
    to_component: str  # for a gateway break: the outside system that was called
    from_layer: str
    to_layer: str  # empty for a gateway break
    rule: str  # the rule in plain words


@dataclass
class ScanResult:
    breaks: list[Break] = field(default_factory=list)
    placed: int = 0
    not_placed: int = 0
    unplaced_pairs: int = 0  # calls skipped because one side has no component
    skipped_files: int = 0  # files that do not parse


def place_module(
    path: str, rules: ArchRules, by_capability: dict[str, list[str]] | None = None
) -> ArchComponent | None:
    """The component a module belongs to: path pattern first (first component in table order
    wins), then a catalog capability the component lists, else None ("Not placed")."""
    lowered = path.lower()
    for component in rules.components:
        if any(fnmatchcase(lowered, pattern.lower()) for pattern in component.path_patterns):
            return component
    for component in rules.components:
        if any(path in (by_capability or {}).get(name, []) for name in component.capabilities):
            return component
    return None


def scan_breaks(
    files: dict[str, str],
    rules: ArchRules,
    by_capability: dict[str, list[str]] | None = None,
    chosen: dict[str, str] | None = None,
) -> ScanResult:
    """`files` is path -> source text. Lists each call between components that the allowed calls
    do not cover, and each use of an outside system by a component that is not its gateway.
    `chosen` (path -> component name) wins over the path pattern: the build knows where the
    developer or the planner put a file."""
    result = ScanResult()
    if not rules.components:
        return result
    by_name = {component.name: component for component in rules.components}
    placed = {
        path: by_name.get((chosen or {}).get(path, "")) or place_module(path, rules, by_capability)
        for path in files
    }
    result.placed = sum(1 for c in placed.values() if c)
    result.not_placed = len(files) - result.placed
    allowed = {(call.from_layer, call.to_layer) for call in rules.allowed_calls}
    names = {file_module(path): path for path in files}
    for path, text in files.items():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            result.skipped_files += 1
            continue
        _layer_breaks(path, tree, placed, names, allowed, result)
    _gateway_breaks(files, rules, placed, result)
    result.breaks.sort(key=lambda b: (b.file, b.line, b.to_component))
    return result


def scan_key(path: str) -> str:
    """A planned path (src/agents/x.py) in the form the source folder scan uses (agents/x.py)."""
    return path.removeprefix("src/")


def architecture_warnings(
    files: dict[str, str],
    chosen: dict[str, str],
    rules: ArchRules,
    only: set[str],
    by_capability: dict[str, list[str]] | None = None,
) -> list[tuple[str, str, str]]:
    """B3: (code, scan key of the file, plain words) for each break made by the files in `only`.
    All keys (`files`, `chosen`, `only`) are in the source folder form (see `scan_key`). W1 is a
    call to a layer this layer may not call, W2 a use of an outside system outside its gateway."""
    found = []
    for item in scan_breaks(files, rules, by_capability, chosen).breaks:
        if item.file not in only:
            continue
        if item.to_layer:
            words = f"line {item.line} calls {item.to_component}, but {item.rule}."
            found.append(("W1", item.file, words))
        else:
            words = f"line {item.line} uses {item.to_component} directly. {item.rule}."
            found.append(("W2", item.file, words))
    return found


def _targets(tree: ast.AST):
    """(line, dotted module names it may mean). shortcut: relative imports are not followed;
    upgrade when the real code uses them."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, [alias.name]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, [f"{node.module}.{a.name}" for a in node.names] + [node.module]


def _resolve(candidates: list[str], names: dict[str, str]) -> str | None:
    """The indexed file a candidate name points at (the longest dotted prefix that exists)."""
    for name in candidates:
        parts = name.split(".")
        for end in range(len(parts), 0, -1):
            found = names.get(".".join(parts[:end]))
            if found:
                return found
    return None


def _layer_breaks(path, tree, placed, names, allowed, result: ScanResult) -> None:
    source = placed[path]
    seen = set()
    for line, candidates in _targets(tree):
        target = _resolve(candidates, names)
        if target is None or target == path or (line, target) in seen:
            continue
        seen.add((line, target))
        goal = placed[target]
        if source is None or goal is None:
            result.unplaced_pairs += 1
        elif source.layer_id != goal.layer_id and (source.layer_id, goal.layer_id) not in allowed:
            rule = f"{source.layer_id} to {goal.layer_id} is not an allowed call"
            result.breaks.append(
                Break(path, line, source.name, goal.name, source.layer_id, goal.layer_id, rule)
            )


def _gateway_breaks(files, rules: ArchRules, placed, result: ScanResult) -> None:
    for gate in rules.gateway_rules:
        rule = f"Calls to {gate.external} only through {gate.component}"
        for path, line in _users_of(files, gate.external):
            who = placed[path]
            if who is not None and who.name.casefold() == gate.component.casefold():
                continue
            layer = who.layer_id if who else ""
            result.breaks.append(
                Break(path, line, who.name if who else "Not placed", gate.external, layer, "", rule)
            )


def _users_of(files: dict[str, str], external: str) -> list[tuple[str, int]]:
    """(file, line) of each use: an import of the package, or a string starting with the URL."""
    if not any(mark in external for mark in URL_MARKS):
        return [(m["module"], n) for m in modules_importing(files, external) for n in m["lines"]]
    found = []
    for path, text in files.items():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue  # already counted as skipped by the layer scan
        lines = {
            n.lineno
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and n.value.lower().startswith(external.lower())
        }
        found += [(path, line) for line in sorted(lines)]
    return found
