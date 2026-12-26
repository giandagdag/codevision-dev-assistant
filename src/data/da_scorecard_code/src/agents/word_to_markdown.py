"""Made-up sample for the AI scorecard: turns the parts of a Word document into markdown.

Known fault, on purpose (scorecard request 9): a merged table cell is written once, and the other
places it covers stay empty. Not real UOB code."""


def heading_to_markdown(text, level):
    """A heading of level 1 to 6."""
    return f"{'#' * level} {text}"


def list_to_markdown(items):
    """One bullet for each item."""
    return "\n".join(f"- {item}" for item in items)


def table_to_markdown(rows):
    """A markdown table. A cell is a text, or None where a merged cell goes on."""
    if not rows:
        return ""
    lines = ["| " + " | ".join(cell or "" for cell in row) + " |" for row in rows]
    lines.insert(1, "|" + "---|" * len(rows[0]))
    return "\n".join(lines)


def convert_document(parts):
    """The whole document. Each part is (kind, value): heading, list or table."""
    made = []
    for kind, value in parts:
        if kind == "heading":
            made.append(heading_to_markdown(*value))
        elif kind == "list":
            made.append(list_to_markdown(value))
        elif kind == "table":
            made.append(table_to_markdown(value))
    return "\n\n".join(made)
