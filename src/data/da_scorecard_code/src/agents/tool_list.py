"""Made-up sample for the AI scorecard: the names of the tools an agent may call. Not real UOB
code."""

TOOLS = {
    "search": "Finds pieces of text for a question.",
    "cobol_parser": "Reads a COBOL program and lists its calls and copybooks.",
    "markdown_writer": "Writes headings, lists and tables as markdown.",
}


def describe_tools():
    """One line for each tool, for a prompt."""
    return "\n".join(f"{name}: {what}" for name, what in TOOLS.items())
