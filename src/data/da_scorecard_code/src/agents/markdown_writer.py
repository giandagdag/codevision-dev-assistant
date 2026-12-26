"""Made-up sample for the AI scorecard: the markdown writer that already exists (request 20 asks for
a new one, and Discover should find this one). Not real UOB code."""


def write_heading(title, level=1):
    """Markdown writer: a heading line."""
    return f"{'#' * level} {title}"


def write_list(items):
    """Markdown writer: a list with one bullet for each item."""
    return "\n".join(f"- {item}" for item in items)


def write_table(columns, rows):
    """Markdown writer: a table with column names. A row with too few cells is refused."""
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("Each row needs one cell for each column.")
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def write_document(title, columns, rows):
    """Markdown writer: the whole markdown text, a heading and a table."""
    return f"{write_heading(title)}\n\n{write_table(columns, rows)}"
