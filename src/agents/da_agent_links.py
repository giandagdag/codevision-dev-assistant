"""Which agents read each other's results (Fix G31, Part 2). Plain `ast` code, no AI, no files.

AS400 picture: a where-used list for the fields of a shared data area. An agent writes its fields
with `return {"<result key>": {"<AGENT>": {"<field>": ...}}}`. Another agent reads one with
`state["<result key>"]["<AGENT>"]["<field>"]`. Only shapes that are certain become a link. What
is not certain is counted as "not clear" and never guessed (spec L4).
"""

import ast
from collections import Counter
from dataclasses import dataclass

from agents.da_agent_list import _needs
from agents.da_agent_state import _imported_modules, agent_for_module, dotted_module
from agents.da_approach_checks import matches_any
from pydantic_classes.da_rulebook_models import Policy

NOT_LISTED, NOT_READ = "not listed", "not read"  # L7 (a) a warning, (b) only a note
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_CHANGERS = ("update", "setdefault", "pop", "popitem", "clear")


@dataclass(frozen=True)
class Read:
    agent: str
    field: str  # "" = the agent is clear, the field is not
    line: int


def _result_keys(policy: Policy) -> set[str]:
    return set(policy.agent_result_keys) - set(policy.agent_reserved_keys)  # L6


def _text(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


# --- one function at a time -------------------------------------------------------------------


@dataclass
class _Scope:
    """A function (or the file's own level) with the nodes that belong to it, not those of a
    function inside it."""

    node: ast.AST
    nodes: list[ast.AST]
    parents: dict[ast.AST, ast.AST]
    once: dict[str, ast.expr]  # local names that are set exactly once, with their value


def _scopes(tree: ast.Module) -> list[_Scope]:
    return [_scope(n) for n in ast.walk(tree) if n is tree or isinstance(n, _FUNCTIONS)]


def _scope(top: ast.AST) -> _Scope:
    nodes: list[ast.AST] = []
    parents: dict[ast.AST, ast.AST] = {}
    waiting = [top]
    while waiting:
        parent = waiting.pop()
        for child in ast.iter_child_nodes(parent):
            nodes.append(child)
            parents[child] = parent
            if not isinstance(child, _FUNCTIONS):
                waiting.append(child)
    return _Scope(top, nodes, parents, _set_once(nodes))


def _set_once(nodes: list[ast.AST]) -> dict[str, ast.expr]:
    times = Counter(n.id for n in nodes
                    if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load))
    times.update(n.arg for n in nodes if isinstance(n, ast.arg))  # a parameter is set by the call
    for node in nodes:
        if isinstance(node, ast.Global | ast.Nonlocal):  # set somewhere else too
            times.update(node.names * 2)
    values: dict[str, ast.expr] = {}
    for node in nodes:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target = node.target
        else:
            continue
        if isinstance(target, ast.Name) and times[target.id] == 1:
            values[target.id] = node.value
    return values


def _is_get(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get" and bool(node.args))


def _chain(node: ast.expr) -> tuple[ast.expr, list[ast.expr]]:
    """`state["a"].get("b")` gives (state, ["a", "b"]): where it starts, and the keys in order."""
    keys: list[ast.expr] = []
    while True:
        if isinstance(node, ast.Subscript):
            keys.insert(0, node.slice)
            node = node.value
        elif _is_get(node):
            keys.insert(0, node.args[0])
            node = node.func.value
        else:
            return node, keys


def _goes_on(node: ast.AST, scope: _Scope) -> bool:
    """True when the next `[...]` or `.get(...)` is applied to this node."""
    parent = scope.parents.get(node)
    if isinstance(parent, ast.Subscript):
        return parent.value is node
    return (isinstance(parent, ast.Attribute) and _is_get(scope.parents.get(parent))
            and scope.parents[parent].func is parent)


# --- reads (L3, L4) ---------------------------------------------------------------------------


def file_reads(tree: ast.Module, names: set[str], policy: Policy) -> tuple[list[Read], int]:
    """(reads of any agent in `names`, how many reads go through an agent name that is not a
    plain text). One read per agent and field, at its first line."""
    found: set[Read] = set()
    unclear = 0
    for scope in _scopes(tree):
        reads, count = _scope_reads(scope, names, _result_keys(policy))
        found |= reads
        unclear += count
    first: dict[tuple[str, str], Read] = {}
    for read in sorted(found, key=lambda r: r.line):
        first.setdefault((read.agent, read.field), read)
    return list(first.values()), unclear


def _scope_reads(scope: _Scope, names: set[str], keys: set[str]) -> tuple[set[Read], int]:
    held = _held_results(scope, keys)
    values = {id(scope.once[name]) for name in held}
    found: set[Read] = set()
    used: set[str] = set()  # held names that already gave a read
    unclear = 0
    for node in scope.nodes:
        is_name = isinstance(node, ast.Name) and node.id in held
        if not (is_name or isinstance(node, ast.Subscript) or _is_get(node)):
            continue
        if not isinstance(getattr(node, "ctx", None), ast.Load | None) or id(node) in values:
            continue  # a write, or the line that sets the held name (its uses tell the field)
        if _goes_on(node, scope):
            continue
        path = _after_result_key(node, held, keys)
        if not path:
            unclear += path == [] and _reads_all(node, scope)
            continue
        agent = _text(path[0])
        if agent is None:
            unclear += not isinstance(path[0], ast.Constant)
            continue
        if agent not in names or (is_name and _is_test(node, scope)):
            continue
        root = _chain(node)[0]
        used.add(root.id if isinstance(root, ast.Name) else "")
        found.add(Read(agent, (_text(path[1]) or "") if len(path) > 1 else "", node.lineno))
    for name, path in held.items():  # one agent's results are held, but no read of them was seen
        if path and name not in used and _text(path[0]) in names:
            found.add(Read(_text(path[0]), "", scope.once[name].lineno))
    return found, unclear


def _held_results(scope: _Scope, keys: set[str]) -> dict[str, list[ast.expr]]:
    """Local names set once to a result key ([]) or to one agent's results ([agent])."""
    held = {}
    for name, value in scope.once.items():
        path = _after_result_key(value, {}, keys)
        if path == [] or (path and len(path) == 1 and _text(path[0]) is not None):
            held[name] = path
    return held


def _after_result_key(
    node: ast.expr, held: dict[str, list[ast.expr]], keys: set[str]
) -> list[ast.expr] | None:
    """The keys after the result key: agent, then field. None when no result key is in it."""
    root, steps = _chain(node)
    if isinstance(root, ast.Name) and root.id in held:
        return held[root.id] + steps
    for number, step in enumerate(steps):
        if _text(step) in keys:
            return steps[number + 1:]
    return None


def _reads_all(node: ast.expr, scope: _Scope) -> bool:
    """`.items()` or `.values()` on a result key reads agents without naming them."""
    parent = scope.parents.get(node)
    return isinstance(parent, ast.Attribute) and parent.attr in ("items", "values")


def _is_test(node: ast.AST, scope: _Scope) -> bool:
    """`if looked_up:`, `looked_up is None`, `not looked_up`: no field is read there."""
    parent = scope.parents.get(node)
    if isinstance(parent, ast.If | ast.While | ast.IfExp | ast.Assert):
        return parent.test is node
    if isinstance(parent, ast.BoolOp):
        return _is_test(parent, scope)
    return isinstance(parent, ast.Compare) or (
        isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not))


# --- writes (L2) ------------------------------------------------------------------------------


def file_writes(
    tree: ast.Module, policy: Policy, strict: bool
) -> tuple[dict[str, set[str]], bool]:
    """(agent -> the fields it writes, True when every write in the file is clear).

    `strict` is for step files: there a `return` that is not a plain dictionary may hide a write,
    except in a helper (a function the same file calls). In a workflow only a write that names a
    result key counts."""
    keys = _result_keys(policy)
    helpers = _called_in_file(tree)
    fields: dict[str, set[str]] = {}
    clear = True
    known: set[int] = set()  # dictionaries that were read as a return
    for scope in _scopes(tree):
        if isinstance(scope.node, _FUNCTIONS):
            tight = strict and scope.node.name not in helpers
            for node in scope.nodes:
                if isinstance(node, ast.Return):
                    known.add(id(node.value))
                    clear &= _return_is_clear(node.value, scope, keys, fields, tight)
    for scope in _scopes(tree):
        clear &= not any(_other_write(n, scope, keys, known) for n in scope.nodes)
    return fields, clear


def _called_in_file(tree: ast.Module) -> set[str]:
    calls = [n.func for n in ast.walk(tree) if isinstance(n, ast.Call)]
    return {f.id for f in calls if isinstance(f, ast.Name)} | {
        f.attr for f in calls if isinstance(f, ast.Attribute)
        and isinstance(f.value, ast.Name) and f.value.id == "self"}


def _return_is_clear(
    value: ast.expr | None, scope: _Scope, keys: set[str], fields: dict[str, set[str]], tight: bool
) -> bool:
    if value is None or isinstance(value, ast.Constant):
        return True
    if not isinstance(value, ast.Dict):
        return not tight
    texts = [_text(key) for key in value.keys]
    holds_results = any(text in keys for text in texts)
    if None in texts and (tight or holds_results):  # `**other` or a key that is not a plain text
        return False
    clear = True
    for text, inner in zip(texts, value.values, strict=True):
        if text in keys:
            clear &= _agents_are_clear(inner, scope, fields)
    return clear


def _agents_are_clear(node: ast.expr, scope: _Scope, fields: dict[str, set[str]]) -> bool:
    if not isinstance(node, ast.Dict):
        return False
    clear = True
    for key, value in zip(node.keys, node.values, strict=True):
        agent = _text(key)
        if isinstance(value, ast.Name) and _only_read(value.id, scope):
            value = scope.once[value.id]
        names = [_text(k) for k in value.keys] if isinstance(value, ast.Dict) else [None]
        if agent is None or None in names:
            clear = False
            continue
        fields.setdefault(agent, set()).update(names)
    return clear


def _only_read(name: str, scope: _Scope) -> bool:
    """The local name is set once and after that only returned as a value or read by key, so its
    fields are the ones it was set to."""
    if name not in scope.once:
        return False
    for node in ast.walk(scope.node):  # also inside a function in this function
        if not (isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)):
            continue
        parent = scope.parents.get(node)
        read_by_key = _goes_on(node, scope) and isinstance(
            getattr(parent, "ctx", None), ast.Load | None)
        if not (isinstance(parent, ast.Dict) or read_by_key):
            return False
    return True


def _other_write(node: ast.AST, scope: _Scope, keys: set[str], known: set[int]) -> bool:
    """A result key that is written in another way than the one shape of L2."""
    if isinstance(node, ast.Dict):
        return id(node) not in known and any(
            _text(key) in keys and not (isinstance(value, ast.Dict) and not value.keys)
            for key, value in zip(node.keys, node.values, strict=True))
    if isinstance(node, ast.keyword):  # dict(step_results=...)
        return node.arg in keys
    if isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
        return _is_result(node, scope, keys)
    if isinstance(node, ast.AugAssign):  # out |= {...} changes the dictionary itself
        return isinstance(node.op, ast.BitOr) and _is_result(node.target, scope, keys)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        return node.func.attr in _CHANGERS and (  # state.setdefault("step_results", {})
            any(_text(value) in keys for value in node.args[:1])
            or _is_result(node.func.value, scope, keys))
    return False


def _is_result(
    node: ast.expr, scope: _Scope, keys: set[str], seen: set[str] | None = None
) -> bool:
    """The dictionary that is changed is, or may be, (a part of) a result key, or holds one. Only
    its own chain and every value it can come from count (`a or {}`, `a if b else c`, each value of
    a local name). A result that was only read to fill it does not. `seen` is one set for the whole
    search, so each name is followed once."""
    seen = set() if seen is None else seen
    node, steps = _chain(node)
    if any(_text(step) in keys for step in steps):
        return True
    if isinstance(node, ast.Dict):
        return any(_text(key) in keys for key in node.keys)
    sources: list[ast.expr] = []
    if isinstance(node, ast.BoolOp):
        sources = node.values
    elif isinstance(node, ast.IfExp):
        sources = [node.body, node.orelse]
    elif isinstance(node, ast.NamedExpr):
        sources = [node.value]
    elif isinstance(node, ast.Name) and node.id not in seen:
        seen.add(node.id)
        sources = _values_of(node.id, scope)
    return any(_is_result(source, scope, keys, seen) for source in sources)


def _values_of(name: str, scope: _Scope) -> list[ast.expr]:
    """Every value a local name is set to with `=` or `:=`, also in `a, b = x, y`."""
    found = []
    for node in scope.nodes:
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.NamedExpr) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            pairs = [(target, node.value) for target in targets]
            for target, value in pairs:  # grows while a tuple is taken apart
                if isinstance(target, ast.Name) and target.id == name:
                    found.append(value)
                elif isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple):
                    pairs += zip(target.elts, value.elts, strict=False)
    return found


# --- all agent files together (L1, L5, L6, L7) ------------------------------------------------


def _parse(text: str) -> ast.Module | None:
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return None


def file_agents(
    trees: dict[str, ast.Module | None], entries: dict[str, dict], policy: Policy,
    known: dict[str, list[str]] | None = None,
) -> dict[str, set[str]]:
    """path -> its agents. A workflow has the agent whose Module field names it, a step file the
    agents of every workflow that imports it (so a shared step file has more than one).

    `known` (path -> agents, from an earlier time) adds the agents of a step file whose workflow is
    not here to ask."""  # fmt: skip
    owners: dict[str, set[str]] = {}
    imports: list[tuple[str, set[str]]] = []
    for path, tree in trees.items():
        if is_workflow(path, policy):
            agent = agent_for_module(dotted_module(path), entries, policy)
            owners[path] = {agent} - {""}
            if agent and tree is not None:
                imports.append((agent, _imported_modules(tree)))
    for path in trees:
        if path not in owners:
            module = dotted_module(path)
            owners[path] = {agent for agent, used in imports if module in used}
            if known:
                owners[path] |= set(known.get(path, [])) - {agent for agent, _ in imports}
    return owners


def is_workflow(path: str, policy: Policy) -> bool:
    return matches_any(path.lower(), policy.agent_workflow_files)


def read_links(
    texts: dict[str, str], entries: dict[str, dict], policy: Policy,
    known: dict[str, list[str]] | None = None,
) -> dict:
    """Everything G31 knows about the agents, as plain data that can be saved.

    `texts` holds the workflow and step files, by a path that starts with `src/`. The answer has:
    agents (with what the agent list says about them), files (their agents and writes), reads,
    links, not_clear (a count) and differences (L7). `known`: see `file_agents`."""  # fmt: skip
    trees = {path: _parse(texts[path]) for path in sorted(texts)}
    owners = file_agents(trees, entries, policy, known)
    files: dict[str, dict] = {}
    links: list[dict] = []
    reads_of: dict[str, list[list[str]]] = {}
    not_clear = 0
    for path, tree in trees.items():
        flow = is_workflow(path, policy)
        writes, clear = file_writes(tree, policy, strict=not flow) if tree else ({}, False)
        files[path] = {"agents": sorted(owners[path]), "workflow": flow, "clear": clear,
                       "writes": {a: sorted(f) for a, f in sorted(writes.items())}}  # fmt: skip
        reads, unclear = file_reads(tree, set(entries), policy) if tree else ([], 1)
        reads_of[path] = [[read.agent, read.field] for read in reads]
        not_clear += unclear + (0 if owners[path] else len(reads))
        links += [
            {"reader": agent, "file": path, "line": read.line, "writer": read.agent,
             "field": read.field}
            for agent in sorted(owners[path]) for read in reads if read.agent != agent
        ]  # fmt: skip
    for link in links:
        link["writer_file"] = _writer_file(link, files)
    return {
        "agents": {name: {"module": str(entry.get(policy.agent_module_field, "")),
                          "enabled": entry.get(policy.agent_enabled_field) is not False,
                          "description": _description(entry), "needs": _needs(entry, policy)}
                   for name, entry in entries.items()},
        "files": files,
        "reads": reads_of,  # G38: every read of a file, also of its own agent (that is no link)
        "links": links,
        "not_clear": not_clear + sum(not link["field"] for link in links),
        "differences": _differences(links, entries, policy),
    }  # fmt: skip


def _description(entry: dict) -> str:
    """G38 A1: the entry's `description` on one line. The card has no setting for this field."""
    text = next((v for k, v in entry.items() if str(k).lower() == "description"), None)
    return " ".join(str(text or "").split())


def _writer_file(link: dict, files: dict[str, dict]) -> str:
    """L5: the file that writes the field, "" unless exactly one is known."""
    found = [path for path, file in files.items() if link["writer"] in file["writes"]
             and (not link["field"] or link["field"] in file["writes"][link["writer"]])]
    return found[0] if len(found) == 1 else ""


def _differences(links: list[dict], entries: dict[str, dict], policy: Policy) -> list[dict]:
    """L7: what the code reads against what the agent list says."""
    found = []
    for name, entry in entries.items():
        listed = set(_needs(entry, policy))
        read = {link["writer"] for link in links if link["reader"] == name}
        found += [{"agent": name, "other": o, "kind": NOT_LISTED} for o in sorted(read - listed)]
        found += [{"agent": name, "other": o, "kind": NOT_READ} for o in sorted(listed - read)]
    return found
