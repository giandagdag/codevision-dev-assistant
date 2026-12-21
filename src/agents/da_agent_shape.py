"""G30 Part 1: the shape of a workflow file (A11 problems S1 to S5, warnings S7 and S8).

Plain `ast` code, no AI. The names it looks for (state class, build method, run method) are
Admin settings, never written here. Each message names the class and the line and says what to add.
"""

import ast

from pydantic_classes.da_rulebook_models import Policy

NO_CLASS = "This is a workflow file, so it needs a workflow class."


def _name_of(node: ast.AST) -> str:
    """The last name of `a.b.C` or `C` (empty for anything else)."""
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _calls(node: ast.AST, name: str) -> list[ast.Call]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Call) and _name_of(n.func) == name]


def _methods(cls: ast.ClassDef) -> dict[str, ast.FunctionDef]:
    return {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}


def workflow_class(tree: ast.AST, policy: Policy) -> ast.ClassDef | None:
    """The class that holds the build or run method, else the first class in the file."""
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    for cls in classes:
        if {policy.agent_build_method, policy.agent_run_method} & set(_methods(cls)):
            return cls
    return classes[0] if classes else None


def _sets_graph(init: ast.FunctionDef, build: str) -> bool:
    """`self.graph = self.<build>()` somewhere in __init__."""
    for node in ast.walk(init):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            target = node.targets[0]
            is_graph = isinstance(target, ast.Attribute) and target.attr == "graph"
            if is_graph and _name_of(node.value.func) == build:
                return True
    return False


def _returns_compile(method: ast.FunctionDef) -> bool:
    """`return ....compile()`, directly or through one local name."""
    compiled = {
        t.id
        for n in ast.walk(method)
        if isinstance(n, ast.Assign) and _name_of(getattr(n.value, "func", None)) == "compile"
        for t in n.targets
        if isinstance(t, ast.Name)
    }
    for node in ast.walk(method):
        if isinstance(node, ast.Return) and node.value is not None:
            value = node.value
            if isinstance(value, ast.Call) and _name_of(value.func) == "compile":
                return True
            if isinstance(value, ast.Name) and value.id in compiled:
                return True
    return False


def _build_problems(cls: ast.ClassDef, method: ast.FunctionDef | None, policy: Policy) -> list[str]:
    name = policy.agent_build_method
    if method is None:  # already reported by S2
        return []
    problems: list[str] = []
    graphs = _calls(method, "StateGraph")
    state = policy.agent_state_class
    if not any(
        a and (ast.unparse(a) == state or ast.unparse(a).endswith("." + state))
        for g in graphs
        for a in g.args[:1]
    ):
        problems.append(
            f"Class {cls.name}, line {method.lineno}: `{name}` must make `StateGraph(...)` with "
            f"the state class `{state}`."
        )
    if not any(c.args and _name_of(c.args[0]) == "START" for c in _calls(method, "add_edge")):
        problems.append(
            f"Class {cls.name}, line {method.lineno}: `{name}` must call `add_edge(START, ...)` "
            "at least once."
        )
    if not _returns_compile(method):
        problems.append(
            f"Class {cls.name}, line {method.lineno}: `{name}` must return the result of "
            "`.compile()`."
        )
    return problems


def _node_problems(tree: ast.AST, cls: ast.ClassDef) -> list[str]:
    problems: list[str] = []
    seen: dict[str, int] = {}
    for call in sorted(_calls(tree, "add_node"), key=lambda c: c.lineno):
        first = call.args[0] if call.args else None
        if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
            problems.append(
                f"Class {cls.name}, line {call.lineno}: the first argument of `add_node` must be a "
                "text such as \"RATE_CHECK\"."
            )
        elif first.value in seen:
            problems.append(
                f"Class {cls.name}, line {call.lineno}: the node name \"{first.value}\" is already "
                f"used on line {seen[first.value]}. Each `add_node` needs its own name."
            )
        else:
            seen[first.value] = call.lineno
    return problems


def _run_problems(cls: ast.ClassDef, policy: Policy) -> list[str]:
    run = _methods(cls).get(policy.agent_run_method)
    name = policy.agent_run_method
    if run is None:
        return [
            f"Class {cls.name}, line {cls.lineno}: add the method `{name}(self, <state>)` that "
            "returns `self.graph.invoke(<state>)`."
        ]
    args = [a.arg for a in run.args.args]
    if len(args) != 2:
        return [
            f"Class {cls.name}, line {run.lineno}: `{name}` must take `self` and one more argument."
        ]
    for node in ast.walk(run):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Call):
            call = node.value
            on_graph = ast.unparse(call.func) == "self.graph.invoke"
            if on_graph and call.args and ast.unparse(call.args[0]) == args[1]:
                return []
    return [
        f"Class {cls.name}, line {run.lineno}: `{name}` must return `self.graph.invoke({args[1]})`."
    ]


def shape_problems(tree: ast.AST, policy: Policy) -> list[str]:
    """A11: one problem for each missing piece (S1 to S5), so the whole list shows at once."""
    cls = workflow_class(tree, policy)
    if cls is None:
        return [NO_CLASS]
    methods = _methods(cls)
    build = methods.get(policy.agent_build_method)
    init = methods.get("__init__")
    problems: list[str] = []
    if init is None or not _sets_graph(init, policy.agent_build_method):
        line = init.lineno if init else cls.lineno
        problems.append(
            f"Class {cls.name}, line {line}: `__init__` must set "
            f"`self.graph = self.{policy.agent_build_method}()`."
        )
    if build is None:
        problems.append(
            f"Class {cls.name}, line {cls.lineno}: add the method "
            f"`{policy.agent_build_method}(self)` that makes the graph."
        )
    problems += _build_problems(cls, build, policy)
    problems += _node_problems(tree, cls)
    problems += _run_problems(cls, policy)
    return problems


def shape_warnings(tree: ast.AST, policy: Policy) -> list[str]:
    """S7 and S8: never fail a round."""
    warnings: list[str] = []
    functions = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for call in _calls(tree, "add_node"):
        target = call.args[1] if len(call.args) > 1 else None
        # a plain name or self.name; `module.name` points at another file
        is_local = isinstance(target, ast.Name) or (
            isinstance(target, ast.Attribute) and ast.unparse(target.value) == "self"
        )
        if is_local and _name_of(target) in functions:
            warnings.append(
                f"Line {call.lineno}: `{_name_of(target)}` is defined in this workflow file. "
                "Step functions should live in their own module."
            )
    cls = workflow_class(tree, policy)
    build = _methods(cls).get(policy.agent_build_method) if cls else None
    for call in _calls(build, "print") if build else []:
        warnings.append(
            f"Line {call.lineno}: Graph printing is for debugging. Remove it before handoff."
        )
    return warnings
