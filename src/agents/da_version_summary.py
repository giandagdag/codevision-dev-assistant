"""G12 V1: a short summary of what a rulebook version changed, one line per area. Plain code, no AI.

Built on `diff_rulebooks` and `area_of_path`. The full +/- detail only goes into the PDF (V2).
"""

from pathlib import Path

from agents.da_admin_diff import (
    RulebookDiff,
    area_of_path,
    diff_rulebooks,
    plain_diff_lines,
    plain_path,
)
from agents.da_pdf_writer import PdfReport
from db_table_functions.db_tbl_da_requests import list_pinned_request_ids
from db_table_functions.db_tbl_da_rulebook import get_version
from web.da_web_components import format_singapore_time

SUMMARY_PDF_TITLE = "Rulebook version summary"
DETAIL_TITLE = "Detail"
NO_PINNED_LINE = "No requests pinned."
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


def pdf_file_name(number: int) -> str:
    return f"rulebook-v{number}-summary.pdf"


def summary_pdf(db_path: Path, number: int) -> tuple[bytes, str] | None:
    """G12 V2: the version summary as a PDF. Page 1: the summary, who, when, note, pinned requests.
    Page 2 onward: the full +/- detail per area. None when the version does not exist."""
    version = get_version(db_path, number)
    if version is None:
        return None
    older = get_version(db_path, number - 1) if number > 1 else None
    diff = diff_rulebooks(older.rulebook, version.rulebook) if older else RulebookDiff()
    pdf = PdfReport(f"{SUMMARY_PDF_TITLE} v{number}")
    pdf.heading(f"{SUMMARY_PDF_TITLE}: v{number}")
    saved = format_singapore_time(version.saved_at)
    pdf.paragraph(f"Saved by {version.saved_by} on {saved}.")
    pdf.paragraph(f"Note: {version.change_note}")
    for line in summary_lines(diff) or [NO_CHANGES_LINE]:
        pdf.paragraph("- " + line)
    pinned = list_pinned_request_ids(db_path).get(number, [])
    pdf.paragraph("Requests pinned: " + (", ".join(pinned) if pinned else NO_PINNED_LINE))
    pdf.page_break()
    pdf.heading(DETAIL_TITLE)
    for kind, text in plain_diff_lines(diff):
        if kind == "area":
            pdf.paragraph(text, bold=True)
        else:
            pdf.paragraph(("+ " if kind == "+" else "- ") + text)
    return pdf.to_bytes(), pdf_file_name(number)
