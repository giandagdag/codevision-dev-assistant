"""G15 E3: Layer A checks on the error contract (plain code, AST, no AI).

Three findings, codes C1 to C3 (A1 to A9 and E1 exist already):
  C1  a call to a function that `raises X` is not inside a `try` that catches X (or a parent class)
  C2  the caller tests the result for None, but the callee `raises` (never returns None)
  C3  a function's code raises an exception type that its contract does not name

Skipped when no function has an error contract (an old request, E4). A call is matched to a
function of another planned file by name only: simple on purpose; a clash of two same-named
functions in two files is a rare case and at worst gives a finding the Generator can read.
"""

import ast
import builtins

from pydantic_classes.da_build_models import Contract, LayerAProblem

# Exception names that catch everything a normal exception can be.
_CATCH_ALL = {"*", "Exception", "BaseException"}


def _ancestors(name: str) -> set[str]:
    """The name and its parent classes. Only built-in exceptions have known parents."""
    found = getattr(builtins, name, None)
    if isinstance(found, type) and issubclass(found, BaseException):
        return {cls.__name__ for cls in found.__mro__}
    return {name}


def _last_name(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _handler_names(handler: ast.ExceptHandler) -> set[str]:
    if handler.type is None:
        return {"*"}
    parts = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return {_last_name(part) for part in parts}


def _raised_type(rule: str) -> str:
    """'raises ValueError' -> 'ValueError'; a 'returns ...' rule -> ''."""
    words = rule.split()
    return words[1].rstrip(".,;:") if len(words) > 1 and words[0] == "raises" else ""


def _calls_with_catches(tree: ast.AST):
    """Every call node with the set of exception names caught around it."""

    def walk(node: ast.AST, caught: frozenset[str]):
        if isinstance(node, ast.Call):
            yield node, caught
        if isinstance(node, ast.Try):
            inner = caught | {n for h in node.handlers for n in _handler_names(h)}
            for child in node.body:
                yield from walk(child, frozenset(inner))
            rest = [*node.handlers, *node.orelse, *node.finalbody]
            for child in rest:
                yield from walk(child, caught)
            return
        for child in ast.iter_child_nodes(node):
            yield from walk(child, caught)

    yield from walk(tree, frozenset())


def _is_none_test(node: ast.Compare) -> bool:
    ops_ok = all(isinstance(op, ast.Is | ast.IsNot | ast.Eq | ast.NotEq) for op in node.ops)
    none_side = any(isinstance(c, ast.Constant) and c.value is None for c in node.comparators)
    return ops_ok and none_side


def _none_tests(tree: ast.AST, callees: set[str]) -> list[tuple[int, str]]:
    """(line, callee) where a result of a callee is tested for None, directly or by the name it
    was assigned to."""
    assigned: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            name = _last_name(node.value.func)
            if name in callees:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assigned[target.id] = name
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and _is_none_test(node):
            left = node.left
            callee = _last_name(left.func) if isinstance(left, ast.Call) else ""
            callee = callee if callee in callees else assigned.get(_last_name(left), "")
            if callee:
                found.append((node.lineno, callee))
    return found


def _stray_raises(func: ast.AST, allowed: str) -> list[tuple[int, str]]:
    """(line, type) of each `raise X` in a function that is not X, a child of the contract's
    type, or inside a `try` that has a handler (raised to be caught there)."""
    stray = []

    def walk(node: ast.AST, guarded: bool):
        if isinstance(node, ast.Raise) and node.exc is not None and not guarded:
            target = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            name = _last_name(target)
            if name and (not allowed or allowed not in _ancestors(name)):
                stray.append((node.lineno, name))
        for child in ast.iter_child_nodes(node):
            walk(child, guarded or (isinstance(node, ast.Try) and child in node.body
                                    and bool(node.handlers)))

    walk(func, False)
    return stray


def find_error_contract_problems(
    texts: dict[str, str], contract: Contract
) -> list[LayerAProblem]:
    """C1 to C3 over the planned files' current texts (path -> text)."""
    rules = {  # function name -> (its file, its rule)
        item.name: (entry.path, item.error_contract)
        for entry in contract.files
        for item in entry.items
        if item.error_contract
    }
    if not rules:
        return []
    trees = {}
    for path, text in texts.items():
        try:
            trees[path] = ast.parse(text)
        except SyntaxError:
            continue  # A1 reports it
    problems: list[LayerAProblem] = []
    for path, tree in trees.items():
        problems += _caller_problems(path, tree, rules)
        problems += _callee_problems(path, tree, rules)
    return problems


def _caller_problems(path: str, tree: ast.AST, rules: dict) -> list[LayerAProblem]:
    here = path.rsplit("/", 1)[-1]
    others = {n: r for n, (p, r) in rules.items() if p != path}
    raisers = {n: _raised_type(r) for n, r in others.items() if _raised_type(r)}
    problems = []
    for call, caught in _calls_with_catches(tree):
        name = _last_name(call.func)
        raised = raisers.get(name)
        if raised and not (_CATCH_ALL | _ancestors(raised)) & caught:
            problems.append(LayerAProblem(
                code="C1", path=path,
                text=f"{here} line {call.lineno} calls {name}, which raises {raised}, "
                "without catching it.",
            ))  # fmt: skip
    for line, name in _none_tests(tree, set(raisers)):
        problems.append(LayerAProblem(
            code="C2", path=path,
            text=f"{here} line {line} checks for None, but {name} never returns None "
            f"(it raises {raisers[name]}).",
        ))  # fmt: skip
    return problems


def _callee_problems(path: str, tree: ast.AST, rules: dict) -> list[LayerAProblem]:
    here = path.rsplit("/", 1)[-1]
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        owner = rules.get(node.name)
        if owner is None or owner[0] != path:
            continue
        for line, name in _stray_raises(node, _raised_type(owner[1])):
            problems.append(LayerAProblem(
                code="C3", path=path,
                text=f"{here} line {line}: {node.name} raises {name}, but its contract says "
                f"{owner[1]}.",
            ))  # fmt: skip
    return problems
