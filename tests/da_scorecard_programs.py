"""Fix G42 T11: for each of the 6 programs of the full check one right program, and wrong ones.

A wrong one is the right one with one mistake that a programmer or an AI could make. They prove our
own cases. All made up.

`python -m tests.da_scorecard_programs` writes the page that Gian reads
(specs/fix-g-42-samples.md) from the two data files, so the page can never say something else."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "data"
PAGE = ROOT / "specs" / "fix-g-42-samples.md"

COBOL = '''"""Lists what is in one COBOL program."""

import json
import re

TOKEN = re.compile(r"'[^']*'|\\"[^\\"]*\\"|[A-Z0-9][A-Z0-9-]*")
PARAGRAPH = re.compile(r"([A-Z0-9][A-Z0-9-]*)\\s*\\.")


def _code_lines(source):
    """The code of each line, from column 8. Comment lines are left out."""
    return [line[7:].upper() for line in source.splitlines() if line[6:7] not in ("*", "/")]


def _paragraphs(lines):
    names, inside = [], False
    for line in lines:
        if line.startswith("PROCEDURE DIVISION"):
            inside = True
            continue
        found = PARAGRAPH.match(line)
        if inside and found:
            names.append(found.group(1))
    return names


def list_program(source):
    lines = _code_lines(source)
    tokens = TOKEN.findall("\\n".join(lines))
    if "PROGRAM-ID" not in tokens:
        return json.dumps({"error": "This text cannot be read as a COBOL program."})
    found = {
        "paragraphs": _paragraphs(lines), "called_programs": [], "files": [], "copybooks": [],
    }
    for word, name in zip(tokens, tokens[1:]):
        if word == "CALL":
            quoted = name[0] in "'\\""
            found["called_programs"].append(name[1:-1] if quoted else name + " (dynamic)")
        elif word == "SELECT":
            found["files"].append(name)
        elif word == "COPY":
            found["copybooks"].append(name.strip("'\\""))
    return json.dumps({key: list(dict.fromkeys(names)) for key, names in found.items()})
'''

WORD = '''"""Turns a Word specification into markdown."""

import io
import zipfile
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"


def _text(part):
    return "".join(piece.text or "" for piece in part.iter(W + "t"))


def _style(paragraph):
    style = paragraph.find(f"{W}pPr/{W}pStyle")
    return "" if style is None else style.get(W + "val")


def _paragraph(paragraph, number):
    if paragraph.find(f".//{W}drawing") is not None:
        details = paragraph.find(f".//{WP}docPr")
        caption = "" if details is None else details.get("descr", "")
        return f"[Picture: {caption}]" if caption else "[Picture]"
    text, style = _text(paragraph), _style(paragraph)
    if not text:
        return ""
    if style.startswith("Heading"):
        return "#" * int(style[7:]) + " " + text
    if style == "ListBullet":
        return "- " + text
    return f"{number}. {text}" if style == "ListNumber" else text


def _table(table):
    lines = []
    for row in table.iter(W + "tr"):
        cells = []
        for cell in row.iter(W + "tc"):
            span = cell.find(f"{W}tcPr/{W}gridSpan")
            wide = 1 if span is None else int(span.get(W + "val"))
            cells += [_text(cell)] * wide
        lines.append("| " + " | ".join(cells) + " |")
        if len(lines) == 1:
            lines.append("|" + " --- |" * len(cells))
    return "\\n".join(lines)


def convert_spec(content):
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as packed:
            body = ElementTree.fromstring(packed.read("word/document.xml")).find(W + "body")
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        return f"ERROR: this is not a Word document ({error})"
    made, number = [], 0
    for part in body:
        if part.tag == W + "tbl":
            made.append(_table(part))
            number = 0
        elif part.tag == W + "p":
            number = number + 1 if _style(part) == "ListNumber" else 0
            made.append(_paragraph(part, number))
    return "\\n\\n".join(text for text in made if text)
'''

CONTROLM = '''"""Lists the jobs of a Control-M folder as markdown."""

from xml.etree import ElementTree


def _job(job):
    start = job.get("TIMEFROM")
    schedule = f"{start[:2]}:{start[2:]}" if start else "Not scheduled"
    waits_for = ", ".join(item.get("NAME") for item in job.findall("INCOND")) or "None"
    return f"## {job.get('JOBNAME')}\\n\\n- Schedule: {schedule}\\n- Depends on: {waits_for}"


def list_jobs(xml_text):
    try:
        jobs = list(ElementTree.fromstring(xml_text).iter("JOB"))
    except ElementTree.ParseError as error:
        return f"ERROR: the XML cannot be read ({error})"
    if not jobs:
        return "ERROR: there is no job in this XML"
    return "\\n\\n".join(_job(job) for job in jobs)
'''

MATCHES = '''"""Finds the best matches for a question."""

MOST = 5
GOOD = 0.5


def find_matches(question, search):
    if not question.strip():
        return {"message": "ERROR: the question is empty", "matches": []}
    try:
        pieces = search(question)
    except Exception as error:
        return {"message": f"ERROR: the search failed ({error})", "matches": []}
    good = [piece for piece in pieces if piece["score"] >= GOOD]
    best = sorted(good, key=lambda piece: piece["score"], reverse=True)[:MOST]
    return {"message": "" if best else "Nothing good was found.", "matches": best}
'''

TOOLS = '''"""Chooses one tool for a question."""


def choose_tool(question, tools, ask_ai):
    if not question.strip():
        return {"tool": "none", "answer": "ERROR: the question is empty"}
    names = ", ".join(tools)
    prompt = f"Question: {question}\\nTools: {names}\\nAnswer with one tool name, or none."
    name = ask_ai(prompt).strip().rstrip(".").lower()
    if name not in tools:
        return {"tool": "none", "answer": f"No tool fits. The tools are: {names}."}
    try:
        return {"tool": name, "answer": tools[name](question)}
    except Exception as error:
        return {"tool": name, "answer": f"ERROR: {name} failed: {error}"}
'''

_SAMPLE = DATA / "da_scorecard_code" / "src" / "agents" / "controlm_to_markdown.py"
FAULTY = _SAMPLE.read_text(encoding="utf-8")
_OLD = '    waits_for = job.find("INCOND").get("NAME")\n'
BUGFIX = FAULTY.replace(
    _OLD,
    '    condition = job.find("INCOND")\n'
    '    waits_for = "None" if condition is None else condition.get("NAME")\n',
)

RIGHT = {1: COBOL, 4: WORD, 5: CONTROLM, 6: MATCHES, 7: TOOLS, 10: BUGFIX}

# request -> what is wrong: (the text of the right program, what stands there instead)
MISTAKES = {
    1: {
        "reads comment lines": ('not in ("*", "/")', 'not in ("",)'),
        "lists a program twice": ("list(dict.fromkeys(names))", "names"),
        "does not mark a variable": ('name + " (dynamic)"', "name"),
        "gives empty lists for a text that is not COBOL": (
            'if "PROGRAM-ID" not in tokens', "if False",
        ),
    },
    4: {
        "loses the merged cell": ("] * wide", ']'),
        "goes on counting in the next list": (
            '== "ListNumber" else 0', '== "ListNumber" else number',
        ),
        "leaves out pictures": ('f"[Picture: {caption}]" if caption else "[Picture]"', '""'),
        "stops on a file that is not Word": ("zipfile.BadZipFile, KeyError, ", ""),
    },
    5: {
        "shows the first dependency only": ('job.findall("INCOND")', 'job.findall("INCOND")[:1]'),
        "looks in the first folder only": ('.iter("JOB")', '.findall("*/JOB")'),
        "leaves the time as it is": ('f"{start[:2]}:{start[2:]}"', "start"),
        "gives an empty text when there is no job": ("if not jobs", "if False"),
    },
    6: {
        "shows the worst match first": ("reverse=True", "reverse=False"),
        "shows bad matches": ('piece["score"] >= GOOD', "True"),
        "shows more than 5": ("MOST = 5", "MOST = 10"),
        "stops when the search fails": ("except Exception as error", "except KeyError as error"),
    },
    7: {
        "takes the first tool when none fits": (
            "    if name not in tools:\n",
            '    name = name if name in tools else "search"\n    if name not in tools:\n',
        ),
        "does not clean the answer of the AI": ('.strip().rstrip(".").lower()', ""),
        "does not say why a tool failed": (" failed: {error}", " failed"),
        "asks the AI about an empty question": ("if not question.strip()", "if False"),
    },
    10: {
        "leaves the job out": (
            'for job in read_jobs(xml_text)',
            'for job in read_jobs(xml_text) if job.find("INCOND") is not None',
        ),
        "writes nothing after the colon": ('"None" if', '"" if'),
        "says None for every job": ('condition.get("NAME")', '"None"'),
        "hides the error of a text that is not XML": (
            '    return "\\n\\n".join(',
            '    if xml_text[:1] != "<":\n        return ""\n    return "\\n\\n".join(',
        ),
    },
}  # fmt: skip


def wrong(number: int, mistake: str) -> str:
    """The right program with this one mistake in it."""
    old, new = MISTAKES[number][mistake]
    assert RIGHT[number].count(old) == 1, f"{mistake}: the text to change is not there once"
    return RIGHT[number].replace(old, new)


# --- the page for Gian ---

INTRO = """# Fix G42: the 6 sample programs and what we expect

This page is made from `src/data/da_scorecard_checks.json` and
`src/data/da_scorecard_requests.json`. Do not change it by hand: a test compares it with them.

For each program: what the AI is told (the contract), and then our own cases. **The AI never sees
the cases.** A program passes only when all its cases are right. All names are made up.

Please check, the COBOL program first: is each expected result what a correct program must give?
"""


def _load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _block(text: str) -> str:
    return f"```text\n{text or '(empty)'}\n```\n"


def _given(given: dict) -> str:
    for key in ("lines", "xml"):
        if key in given:
            return _block("\n".join(given[key]))
    if "bytes" in given:
        return _block(given["bytes"])
    if "zip" in given:
        return _block("A zip file with only this in it: " + ", ".join(given["zip"]))
    if "parts" in given:
        return _block("\n".join(_word_line(part) for part in given["parts"]))
    lines = [f"Question: {given['question']!r}"]
    lines += [f"The search gives: {p['score']}  {p['text']}  ({p['source']})"
              for p in given.get("pieces", [])]  # fmt: skip
    if "fails" in given:
        lines.append(f"The search stops with this error: {given['fails']}")
    if "tools" in given:
        lines.append(f"The AI answers: {given['ai']!r}")
        lines += [f"The tool {name} would give: {_tool(what)}"
                  for name, what in given["tools"].items()]  # fmt: skip
    return _block("\n".join(lines))


def _tool(what) -> str:
    return what if isinstance(what, str) else f"an error, {what['fails']}"


def _word_line(part: dict) -> str:
    if "heading" in part:
        return f"Heading {part['heading']}: {part['text']}"
    if "table" in part:
        rows = [
            " / ".join(c if isinstance(c, str) else f"{c['text']} (covers {c['columns']} columns)"
                       for c in row)
            for row in part["table"]
        ]  # fmt: skip
        return "\n".join(f"Table row: {row}" for row in rows)
    if "text" in part:
        return f"Text: {''.join(part['text']) or '(an empty paragraph)'}"
    kind, text = next(iter(part.items()))
    name = {"bullet": "Bullet", "number": "Numbered item", "picture": "Picture, caption"}[kind]
    return f"{name}: {text or '(none)'}"


def _wanted(expected: dict) -> str:
    if expected == {"error": True}:
        return "A JSON text with only the key `error` and a reason. The words are free.\n"
    if "raises" in expected:
        return f"The program stops with the error `{expected['raises']}`, as it does today.\n"
    if "starts" in expected:
        return f"A text that starts with `{expected['starts']}`. The words after it are free.\n"
    if "markdown" in expected:
        return _block("\n".join(expected["markdown"]))
    lines = _fields(expected.get("result", expected))
    if "searches" in expected:
        lines.append(f"Calls of the search: {len(expected['searches'])}")
    if "ai_calls" in expected:
        tools = ", ".join(name for name, _question in expected["tools_called"])
        lines += [f"Calls of the AI: {expected['ai_calls']}", f"Tools called: {tools or 'none'}"]
    return _block("\n".join(lines))


def _fields(result: dict) -> list[str]:
    """One line for each part of the result, or one line for each piece of a list of pieces."""
    lines = []
    for name, value in result.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            lines += [f"{name} {n}: {p['score']}  {p['text']}  ({p['source']})"
                      for n, p in enumerate(value, 1)]  # fmt: skip
        elif isinstance(value, list):
            lines.append(f"{name}: {', '.join(value) or '(empty list)'}")
        elif isinstance(value, dict):
            also = f", with in it: {', '.join(value['has'])}" if value.get("has") else ""
            lines.append(f"{name}: starts with {value['starts']} (the other words are free){also}")
        else:
            lines.append(f"{name}: {value or '(empty text)'}")
    return lines


def page() -> str:
    checks = _load("da_scorecard_checks.json")
    requests = {r["number"]: r for r in _load("da_scorecard_requests.json")["requests"]}
    out = [INTRO]
    for program in checks["programs"]:
        request = requests[program["number"]]
        out.append(f"## Number {program['number']}: {request['name']}\n")
        out.append(f"Function `{program['function']}` in `{program['file']}`.\n")
        out.append("**What the AI is told**\n")
        out.append("\n".join(f"- {line}" for line in request["contract"]) + "\n")
        for place, case in enumerate(program["cases"], 1):
            mark = " (negative)" if case["negative"] else ""
            out.append(f"### Case {program['number']}.{place}: {case['name']}{mark}\n")
            out += ["Input:\n", _given(case["input"]), "Expected:\n", _wanted(case["expected"])]
    return "\n".join(out)


if __name__ == "__main__":
    PAGE.write_text(page(), encoding="utf-8", newline="\n")
