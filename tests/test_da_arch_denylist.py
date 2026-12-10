"""AF-2 denylist check (Upgrade I, UI-10).

`logs/arch_denylist.txt` is git-ignored: Gian may fill it at home with real names (one per line)
that must never appear in a tracked file. Missing or empty file = the check is skipped.
"""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DENYLIST = ROOT / "logs" / "arch_denylist.txt"


def read_words(path: Path) -> list[str]:
    """Words from the file, lower case; blank lines and # comments are ignored."""
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [x.strip().lower() for x in lines if x.strip() and not x.lstrip().startswith("#")]


def find_hits(words: list[str], files: list[Path], root: Path) -> list[str]:
    """'file: word' for every denylist word found in a text file (case blind)."""
    hits = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8").lower()
        except (UnicodeDecodeError, OSError):
            continue  # binary files (images, db) are not text
        hits += [f"{f.relative_to(root).as_posix()}: {w}" for w in words if w in text]
    return hits


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [ROOT / x for x in out.splitlines() if (ROOT / x).is_file()]


def test_ui10_word_in_tracked_file_fails(tmp_path):
    (tmp_path / "a.txt").write_text("the Secret Bank layer", encoding="utf-8")
    (tmp_path / "b.txt").write_text("clean", encoding="utf-8")
    deny = tmp_path / "deny.txt"
    deny.write_text("# note\n\nsecret bank\n", encoding="utf-8")
    hits = find_hits(read_words(deny), [tmp_path / "a.txt", tmp_path / "b.txt"], tmp_path)
    assert hits == ["a.txt: secret bank"]


def test_ui10_missing_or_empty_file_gives_no_words(tmp_path):
    assert read_words(tmp_path / "none.txt") == []
    empty = tmp_path / "empty.txt"
    empty.write_text("\n# only a comment\n", encoding="utf-8")
    assert read_words(empty) == []


def test_ui10_no_denylist_word_in_any_tracked_file():
    words = read_words(DENYLIST)
    if not words:
        pytest.skip("no logs/arch_denylist.txt (or it is empty): check skipped")
    assert find_hits(words, tracked_files(), ROOT) == []
