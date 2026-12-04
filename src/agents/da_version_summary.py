"""G12 V1: a short summary of what a rulebook version changed, one line per area. Plain code, no AI.

Built on `diff_rulebooks` and `area_of_path`. The full +/- detail only goes into the PDF (V2).
"""

from agents.da_admin_diff import RulebookDiff, area_of_path, plain_path

MAX_SUMMARY_LINES = 8
MAX_EXAMPLES = 2
NO_CHANGES_LINE = "No changes."


def more_line(count: int) -> str:
    return f"and {count} more"


def summary_lines(diff: RulebookDiff) -> list[str]:
    """One line per area, for example "Coding standards: 2 added, 1 changed (Rules CV-PY-014)".
    Up to MAX_SUMMARY_LINES lines, then "and N more"."""
    counts: dict[str, dict[str, int]] = {}
    examples: dict[str, list[str]] = {}
    kinds = (("added", diff.added), ("removed", diff.removed), ("changed", diff.changed))
    for kind, paths in kinds:
        for path in paths:
            area = area_of_path(path)
            by_kind = counts.setdefault(area, {})
            by_kind[kind] = by_kind.get(kind, 0) + 1
            name = plain_path(path).split(":")[0]
            if name not in examples.setdefault(area, []):
                examples[area].append(name)
    lines = []
    for area in sorted(counts):
        parts = ", ".join(f"{number} {kind}" for kind, number in counts[area].items())
        lines.append(f"{area}: {parts} ({'; '.join(examples[area][:MAX_EXAMPLES])})")
    if len(lines) <= MAX_SUMMARY_LINES:
        return lines
    left = len(lines) - MAX_SUMMARY_LINES
    return [*lines[:MAX_SUMMARY_LINES], more_line(left)]
