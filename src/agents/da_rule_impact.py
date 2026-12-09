"""Rule impact report, data part: what a rule draft would touch in the code (Upgrade H, Part 2).

Plain code, plain dicts, no PDF and no AI here. AS400 picture: DSPPGMREF plus a scan of the source
members for a text, run before a change goes live. The code is only ever READ (C8, H-23).
Exact scans here (C2, C4, C5); the AI check for rules without a find pattern comes in a later step.
"""

import ast
import re
from pathlib import Path

from agents.da_admin_diff import diff_rulebooks, plain_path
from agents.da_code_splitter import SKIPPED_FOLDERS
from agents.da_search_index import looks_secret
from da_build_code_index import _is_excluded, _is_product_code
from db_table_functions.db_tbl_da_requests import list_pinned_request_ids
from db_table_functions.db_tbl_da_rulebook import list_versions
from pydantic_classes.da_rulebook_models import Rulebook

# The report's numbers, together in one place (spec Parts 3 and 4). AI_SHORTLIST and
# MODULE_TEXT_LIMIT live in da_rule_impact_ai.py, next to the code that uses them.
HUB_MIN = 5  # a module used by this many modules or more counts as widely used
LOOKS_MIN_PER_HIT = 5  # rough minutes to touch one line of a looks change
LOGIC_MIN_PER_HIT = 20  # rough minutes to touch one line of a logic change
MIN_PER_MODULE = 15  # rough minutes per module for opening, testing and the pull request
REPORTS_KEPT = 20  # the newest reports keep their PDF; older ones keep report.json only

HOW_EXACT = "Exact"
STYLES_FOLDER = "styles"
PENDING_VALUE = "Pending brand guide"
REGEX_PREFIX = "re:"
MAX_LINES_PER_MODULE = 50  # line numbers kept per module, so one huge file cannot bloat the report
PENDING_NOTE = "The old value is a placeholder (Pending brand guide), so no scan was done."

# A rule change is checked against the code only when one of these fields changed; a change to
# wording, tags or source is listed as "Changed, not checked against the code" (C7).
CHECKED_RULE_FIELDS = frozenset({"find_pattern", "bad_example", "good_example", "kind", "severity"})


def read_modules(source: Path, exclusions: list[str] | None = None) -> dict[str, str]:
    """Every Python file the index would read: path from the source folder down -> text.

    Same rules as the index (C8): skipped folders, secret-looking names, da_ files, exclusions.
    Opens files for reading only."""
    modules: dict[str, str] = {}
    for file in sorted(source.rglob("*.py")):
        relative = file.relative_to(source)
        path = relative.as_posix()
        if SKIPPED_FOLDERS & set(relative.parts) or looks_secret(path):
            continue
        if not _is_product_code(path) or _is_excluded(path, exclusions or []):
            continue
        modules[path] = file.read_text(encoding="utf-8", errors="replace")
    return modules


def _in_styles(path: str) -> bool:
    return STYLES_FOLDER in Path(path).parts


def _line_matcher(pattern_line: str):
    """A function text-line -> bool for one find-pattern line (case-insensitive; `re:` = regex)."""
    if pattern_line.lower().startswith(REGEX_PREFIX):  # same case rule as the form check
        compiled = re.compile(pattern_line[len(REGEX_PREFIX):], re.IGNORECASE)
        return lambda line: compiled.search(line) is not None
    wanted = pattern_line.lower()
    return lambda line: wanted in line.lower()


def scan_text(
    modules: dict[str, str], patterns: list[str], skip_styles: bool = False
) -> list[dict]:
    """Modules with a line matching any pattern: {"module", "hits", "lines"}. Line numbers only,
    never the code text (P5). One hit = one matching line."""
    matchers = [_line_matcher(p) for p in patterns if p.strip()]
    found = []
    for path, text in modules.items():
        if skip_styles and _in_styles(path):
            continue
        numbers = [
            number
            for number, line in enumerate(text.splitlines(), start=1)
            if any(match(line) for match in matchers)
        ]
        if numbers:
            found.append(
                {"module": path, "hits": len(numbers), "lines": numbers[:MAX_LINES_PER_MODULE]}
            )
    return found


def modules_using_name(modules: dict[str, str], name: str) -> list[str]:
    """Modules outside the styles folder that mention the constant's name (reads it from styles)."""
    word = re.compile(rf"\b{re.escape(name)}\b")
    return [p for p, text in modules.items() if not _in_styles(p) and word.search(text)]


def modules_importing(modules: dict[str, str], library: str) -> list[dict]:
    """Modules that import `library` (its top package), found with `ast`; broken files skipped."""
    top = library.strip().split(".")[0].lower()
    found = []
    for path, text in modules.items():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        lines = sorted({n.lineno for n in ast.walk(tree) if _imports(n, top)})
        if lines:
            found.append(
                {"module": path, "hits": len(lines), "lines": lines[:MAX_LINES_PER_MODULE]}
            )
    return found


def _imports(node: ast.AST, top: str) -> bool:
    if isinstance(node, ast.Import):
        return any(a.name.split(".")[0].lower() == top for a in node.names)
    if isinstance(node, ast.ImportFrom):
        return node.level == 0 and (node.module or "").split(".")[0].lower() == top
    return False


def changed_items(old: Rulebook, new: Rulebook) -> dict:
    """Sort what changed between two rulebooks by how it is checked (C1).

    Keys: rules_added, rules_changed, rules_deleted (rule dicts), constants (name, old, new),
    libraries (name, why), other (plain path, old, new). Everything comes from `diff_rulebooks`."""
    diff = diff_rulebooks(old, new)
    old_rules = {r.rule_id: r.model_dump() for r in old.rules}
    new_rules = {r.rule_id: r.model_dump() for r in new.rules}
    items: dict = {
        "rules_added": [new_rules[i] for i in new_rules if i not in old_rules],
        "rules_deleted": [old_rules[i] for i in old_rules if i not in new_rules],
        "rules_changed": [],
        "constants": [],
        "libraries": [],
        "other": [],
    }
    consumed: list[str] = []
    for rule_id, rule in new_rules.items():
        before = old_rules.get(rule_id)
        fields = {k for k in rule if before is not None and rule[k] != before[k]}
        if before is None or fields & CHECKED_RULE_FIELDS:
            consumed.append(f"rules[{rule_id}]")
            if before is not None:
                items["rules_changed"].append({**rule, "changed_fields": sorted(fields)})
    consumed += [f"rules[{r['rule_id']}]" for r in items["rules_deleted"]]
    old_constants = {c.name: c.value for c in old.brand_constants}
    for constant in new.brand_constants:
        before = old_constants.get(constant.name)
        if before is not None and before != constant.value:
            items["constants"].append({"name": constant.name, "old": before, "new": constant.value})
            consumed.append(f"brand_constants[{constant.name}].value")
    for word in set(new.policy.build_blocked_imports) - set(old.policy.build_blocked_imports):
        items["libraries"].append({"name": word, "why": "blocked"})
        consumed.append(f"policy.build_blocked_imports[{word}]")
    for word in set(old.policy.approved_libraries) - set(new.policy.approved_libraries):
        items["libraries"].append({"name": word, "why": "no longer approved"})
        consumed.append(f"policy.approved_libraries[{word}]")
    for path in diff.paths:
        if any(path == c or path.startswith(c + ".") or path.startswith(c + "[") for c in consumed):
            continue
        before, after = (diff.changed.get(path) or (diff.removed.get(path), diff.added.get(path)))
        items["other"].append({"item": plain_path(path), "old": before, "new": after})
    items["libraries"].sort(key=lambda x: x["name"])
    return items


def open_requests_using(db_path: Path, rule_id: str) -> list[dict]:
    """Open (not handed off) requests pinned to a version that still has the rule (C6)."""
    open_pinned = list_pinned_request_ids(db_path, open_only=True)
    found = []
    for version in sorted(list_versions(db_path), key=lambda v: v.version_number):
        if any(r.rule_id == rule_id for r in version.rulebook.rules):
            found += [
                {"request_id": rid, "version": version.version_number}
                for rid in open_pinned.get(version.version_number, [])
            ]
    return found


class _CountedModules(dict):
    """Fix G14 I4: tells `tick(done, total)` after each module a scan has gone through, so the
    job status moves while the exact scan runs. Only the first scan ticks, so the count climbs
    once to the total and never restarts (G14 review)."""

    def __init__(self, data: dict, tick):
        super().__init__(data)
        self._tick = tick
        self._passes = 0

    def items(self):
        ticking = self._passes == 0
        self._passes += 1
        for number, pair in enumerate(super().items(), start=1):
            yield pair
            if ticking:
                self._tick(number, len(self))


def exact_report(
    db_path: Path,
    old: Rulebook,
    new: Rulebook,
    source: Path,
    exclusions: list[str] | None = None,
    modules: dict[str, str] | None = None,
    progress=None,
) -> dict:
    """The exact part of the report: pattern scans (C2), brand constants (C4), libraries (C5),
    deleted rules (C6) and everything else changed (C7). Rules without a find pattern are listed in
    "needs_ai" for the AI check. Reads code, never writes it. `progress(done, total)`: optional."""
    items = changed_items(old, new)
    modules = modules if modules is not None else read_modules(source, exclusions)
    if progress is not None:
        modules = _CountedModules(modules, progress)
    report: dict = {
        "module_count": len(modules),
        "rule_scans": [], "needs_ai": [], "constant_scans": [], "library_scans": [],
        "deleted": [], "other": items["other"],
    }
    for rule in items["rules_added"] + items["rules_changed"]:
        patterns = [p for p in rule["find_pattern"].splitlines() if p.strip()]
        if patterns:
            hits = scan_text(modules, patterns)
            report["rule_scans"].append(
                {"rule_id": rule["rule_id"], "how": HOW_EXACT, "modules": hits}
            )
        else:
            report["needs_ai"].append({"rule_id": rule["rule_id"], "title": rule["title"]})
    for constant in items["constants"]:
        report["constant_scans"].append(_scan_constant(modules, constant))
    for library in items["libraries"]:
        found = modules_importing(modules, library["name"])
        report["library_scans"].append({**library, "how": HOW_EXACT, "modules": found})
    for rule in items["rules_deleted"]:
        report["deleted"].append(
            {
                "rule_id": rule["rule_id"], "title": rule["title"],
                "open_requests": open_requests_using(db_path, rule["rule_id"]),
            }
        )
    return report


def _scan_constant(modules: dict[str, str], constant: dict) -> dict:
    """C4: typed-in old value (will NOT change by itself), users of the name (changes by itself)."""
    result = {
        "name": constant["name"], "old": constant["old"], "new": constant["new"],
        "how": HOW_EXACT, "typed_in": [], "reads_from_styles": 0, "note": "",
    }
    result["reads_from_styles"] = len(modules_using_name(modules, constant["name"]))
    if constant["old"].strip().lower() == PENDING_VALUE.lower():
        result["note"] = PENDING_NOTE
    else:
        result["typed_in"] = scan_text(modules, [constant["old"]], skip_styles=True)
    return result
