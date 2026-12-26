"""Made-up sample for the AI scorecard: a very small COBOL reader. Not real UOB code."""

import re

CALL = re.compile(r"\bCALL\s+'([A-Z0-9-]+)'")
COPY = re.compile(r"\bCOPY\s+([A-Z0-9-]+)")


def called_programs(source):
    """The names after CALL, each one once, in the order they appear."""
    return list(dict.fromkeys(CALL.findall(source)))


def copybooks(source):
    """The names after COPY, each one once, in the order they appear."""
    return list(dict.fromkeys(COPY.findall(source)))


def parse_program(name, source):
    """What the other sample agents use: the program, its calls and its copybooks."""
    return {"program": name, "calls": called_programs(source), "copybooks": copybooks(source)}
