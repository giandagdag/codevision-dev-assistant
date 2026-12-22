"""Fix CI-1 C3 (CI-3): a map browser test touches the map only after `wait_for_map_ready`."""

import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
FILES = ("test_da_capability_map_browser.py", "test_da_admin_screens_browser.py")


def test_ci_3_map_tests_wait_before_they_touch_the_map():
    checked = 0
    for name in FILES:
        text = (TESTS / name).read_text(encoding="utf-8")
        for part in re.split(r"\n(?=def test_|@pytest)", text):
            match = re.search(r"def (test_\w+)", part)
            touch = re.search(r"_cyreg|BOXES_JS", part)
            if not (match and touch):
                continue
            wait = part.find("wait_for_map_ready(")
            assert 0 <= wait < touch.start(), f"{name}::{match.group(1)}"
            checked += 1
    assert checked >= 5  # a vacuous pass is no pass
