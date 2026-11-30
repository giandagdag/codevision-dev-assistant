"""Print failed tests as GitHub error annotations, so they show on the public check-run API.

Standard library only. Usage: python ci_annotate.py ci-junit.xml
Never fails itself: a missing or broken file prints one line and exits 0, so the real
test failure stays the red part of the run.
"""

import sys
import xml.etree.ElementTree as ET

MAX_SHOWN = 10
MESSAGE_LINES = 3


def escape(text: str, title: bool = False) -> str:
    """GitHub workflow-command escapes; a title also needs ':' and ','."""
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if title else text


def test_id(case: ET.Element) -> str:
    # pytest writes classname "tests.test_x" (or "tests.test_x.TestClass") and name "test_y"
    return case.get("classname", "").replace(".", "/") + ".py::" + case.get("name", "")


def main(path: str) -> None:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        print(f"no junit file to read ({error})")
        return
    failed = [
        (case, bad)
        for case in root.iter("testcase")
        for bad in case
        if bad.tag in ("failure", "error")
    ]
    for case, bad in failed[:MAX_SHOWN]:
        lines = (bad.get("message") or bad.text or "").splitlines()[:MESSAGE_LINES]
        print(f"::error title={escape(test_id(case), title=True)}::{escape(chr(10).join(lines))}")
    if len(failed) > MAX_SHOWN:
        print(f"{len(failed) - MAX_SHOWN} more failed")
    print(summary(root))


def summary(root: ET.Element) -> str:
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    if suite is None:
        return "no test summary found"
    total, skipped = int(suite.get("tests", 0)), int(suite.get("skipped", 0))
    bad = int(suite.get("failures", 0)) + int(suite.get("errors", 0))
    return f"{bad} failed, {total - bad - skipped} passed, {skipped} skipped"


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "ci-junit.xml")
