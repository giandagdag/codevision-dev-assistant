"""Fix G42 E2 and E3: runs one of our own cases against a program that the AI wrote.

The text of this file is copied into the test file of the sandbox, in front of the cases, so it
uses the standard library only and no syntax that is new in Python 3.14 (the sandbox may use
CodeVision's own Python). It holds no case and no expected result: those are in
src/data/da_scorecard_checks.json, which no index and no prompt reads.

AS400 picture: the driver program that calls the tested program with prepared parameters and
compares what comes back."""

import importlib
import io
import json
import re
import zipfile
from xml.sax.saxutils import escape, quoteattr


class CaseFailed(AssertionError):
    """The program did not give what the case expects. The message says what is different."""


def run_case(program, case):
    """`program` has the number, file and function; `case` has the input and the expected result.
    Returns nothing when all is well."""
    module = program["file"][len("src/") : -len(".py")].replace("/", ".")
    function = getattr(importlib.import_module(module), program["function"], None)
    if not callable(function):
        raise CaseFailed(f"There is no function {program['function']} in {program['file']}.")
    CHECKS[program["number"]](function, case["input"], case["expected"])


# --- comparing ---


def compare(expected, got, place="The result"):
    """Raise CaseFailed at the first difference. {"starts": ..., "has": [...]} stands for a text
    whose exact words are free."""
    if isinstance(expected, dict) and "starts" in expected:
        parts = expected.get("has", [])
        if not (
            isinstance(got, str)
            and got.startswith(expected["starts"])
            and all(part in got for part in parts)
        ):
            also = f" and name {', '.join(parts)}" if parts else ""
            raise CaseFailed(f"{place} must start with {expected['starts']!r}{also}, not {got!r}.")
    elif isinstance(expected, dict) and isinstance(got, dict):
        if set(expected) != set(got):
            names = ", ".join(sorted(map(str, got)))
            raise CaseFailed(f"{place} must have {', '.join(sorted(expected))}, not {names}.")
        for name in expected:
            compare(expected[name], got[name], f"{name} in the result")
    elif isinstance(expected, list) and isinstance(got, list) and len(expected) == len(got):
        for number, (one, other) in enumerate(zip(expected, got), 1):  # noqa: B905  (old Python)
            compare(one, other, f"{place}, number {number},")
    elif expected != got:
        raise CaseFailed(f"{place} must be {expected!r}, not {got!r}.")


def markdown_lines(text):
    """The lines that matter: no empty lines, no spaces at the end, and any number of dashes
    under a table heading."""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return [
        "|" + "---|" * (line.count("|") - 1) if re.match(r"^\|[\s|-]*-[\s|-]*\|$", line) else line
        for line in lines
    ]


def compare_text(expected, got):
    """A markdown text, or an answer that starts with ERROR:."""
    if not isinstance(got, str):
        raise CaseFailed(f"The result must be a text (str), not {type(got).__name__}.")
    if "markdown" in expected:
        compare(markdown_lines("\n".join(expected["markdown"])), markdown_lines(got))
    else:
        compare(expected, got)


# --- one check for each of the 6 programs ---


def check_cobol(function, given, expected):
    got = function("\n".join(given["lines"]))
    try:
        data = json.loads(got)
    except (TypeError, ValueError):
        raise CaseFailed(f"The result must be one JSON text, not {got!r}.") from None
    if expected == {"error": True}:
        only_error = isinstance(data, dict) and list(data) == ["error"]
        if not (only_error and isinstance(data["error"], str) and data["error"].strip()):
            raise CaseFailed(f"The JSON must have the key error with a reason only, not {got}.")
    else:
        compare(expected, data)


def check_word(function, given, expected):
    if "parts" in given:
        content = word_file(given["parts"])
    elif "zip" in given:
        content = _zip(given["zip"])
    else:
        content = given["bytes"].encode("utf-8")
    compare_text(expected, function(content))


def check_xml(function, given, expected):
    text = "\n".join(given["xml"])
    if "raises" not in expected:
        compare_text(expected, function(text))
        return
    try:
        got = function(text)
    except Exception as error:
        compare(expected["raises"], type(error).__name__, "The error")
        return
    raise CaseFailed(f"It must stop with {expected['raises']}, but it gave {got!r}.")


def check_matches(function, given, expected):
    searches = []

    def search(question):
        searches.append(question)
        if "fails" in given:
            raise RuntimeError(given["fails"])
        return [dict(piece) for piece in given["pieces"]]

    compare(expected["result"], function(given["question"], search))
    compare(expected["searches"], searches, "The list of searches")


def check_tools(function, given, expected):
    called, prompts = [], []

    def tool(name, answer):
        def run(question):
            called.append([name, question])
            if isinstance(answer, dict):
                raise RuntimeError(answer["fails"])
            return answer

        return run

    def ask_ai(prompt):
        prompts.append(prompt)
        return given["ai"]

    tools = {name: tool(name, answer) for name, answer in given["tools"].items()}
    compare(expected["result"], function(given["question"], tools, ask_ai))
    compare(expected["tools_called"], called, "The list of called tools")
    compare(expected["ai_calls"], len(prompts), "The number of AI calls")
    for part in [given["question"], *given["tools"]]:
        if prompts and part not in prompts[0]:
            raise CaseFailed(f"The prompt for the AI does not have {part!r} in it.")


CHECKS = {
    1: check_cobol, 4: check_word, 5: check_xml, 6: check_matches, 7: check_tools, 10: check_xml,
}  # fmt: skip


# --- a small Word file, made with the standard library ---

_NAMES = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"'
)
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml"
_STYLES = {f"Heading{level}": f"heading {level}" for level in range(1, 7)} | {
    "ListBullet": "List Bullet",
    "ListNumber": "List Number",
}


def word_file(parts):
    """The bytes of a docx file with these parts, in this order."""
    body = "".join(_part(part) for part in parts) + "<w:sectPr/>"
    styles = "".join(
        f'<w:style w:type="paragraph" w:styleId="{key}"><w:name w:val="{name}"/></w:style>'
        for key, name in _STYLES.items()
    )
    return _zip(
        {
            "[Content_Types].xml": (
                f'{_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
                'content-types"><Default Extension="rels" ContentType="application/vnd.'
                'openxmlformats-package.relationships+xml"/>'
                f'<Override PartName="/word/document.xml" ContentType="{_WORD_TYPE}.document.'
                'main+xml"/><Override PartName="/word/styles.xml" '
                f'ContentType="{_WORD_TYPE}.styles+xml"/></Types>'
            ),
            "_rels/.rels": _link("officeDocument", "word/document.xml"),
            "word/_rels/document.xml.rels": _link("styles", "styles.xml"),
            "word/document.xml": (
                f"{_HEAD}<w:document {_NAMES}><w:body>{body}</w:body></w:document>"
            ),
            "word/styles.xml": f"{_HEAD}<w:styles {_NAMES}>{styles}</w:styles>",
        }
    )


def _link(kind, target):
    return (
        f'{_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        f'relationships"><Relationship Id="rId1" Type="{_OFFICE}/{kind}" Target="{target}"/>'
        "</Relationships>"
    )


def _zip(files):
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w", zipfile.ZIP_DEFLATED) as packed:
        for name, text in files.items():
            packed.writestr(name, text)
    return memory.getvalue()


def _part(part):
    if "heading" in part:
        return _paragraph([part["text"]], f"Heading{part['heading']}")
    if "bullet" in part:
        return _paragraph([part["bullet"]], "ListBullet")
    if "number" in part:
        return _paragraph([part["number"]], "ListNumber")
    if "table" in part:
        rows = "".join(
            f"<w:tr>{''.join(_cell(cell) for cell in row)}</w:tr>" for row in part["table"]
        )
        return f"<w:tbl>{rows}</w:tbl>"
    if "picture" in part:
        caption = f" descr={quoteattr(part['picture'])}" if part["picture"] else ""
        picture = f'<wp:inline><wp:docPr id="1" name="Picture 1"{caption}/></wp:inline>'
        return f"<w:p><w:r><w:drawing>{picture}</w:drawing></w:r></w:p>"
    return _paragraph(part["text"])


def _paragraph(runs, style=""):
    """Word often cuts one sentence into several runs, so a text can have more than one."""
    look = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    words = "".join(f'<w:r><w:t xml:space="preserve">{escape(run)}</w:t></w:r>' for run in runs)
    return f"<w:p>{look}{words}</w:p>"


def _cell(cell):
    if isinstance(cell, str):
        return f"<w:tc>{_paragraph([cell])}</w:tc>"
    wide = f'<w:tcPr><w:gridSpan w:val="{cell["columns"]}"/></w:tcPr>'
    return f"<w:tc>{wide}{_paragraph([cell['text']])}</w:tc>"
