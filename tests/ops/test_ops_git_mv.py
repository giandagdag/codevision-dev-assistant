"""16 Dec (#150): workers may rename files with git mv, but only inside src/, tests/ and specs/."""

import json
from pathlib import Path

import pytest
import safety_hook as s

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = json.loads((ROOT / "ops" / "worker_settings.json").read_text(encoding="utf-8"))
ALLOW, DENY = SETTINGS["permissions"]["allow"], SETTINGS["permissions"]["deny"]


@pytest.fixture(autouse=True)
def worker(monkeypatch):
    monkeypatch.setenv("DA_WORKER", "1")


def bash(command):
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(ROOT)}


def allowed(command: str) -> bool:
    """The same `Bash(prefix:*)` rule as test_ops_worker_settings.py."""
    def matches(pattern):
        if not (pattern.startswith("Bash(") and pattern.endswith(":*)")):
            return False
        prefix = pattern[len("Bash("):-len(":*)")]
        return command == prefix or command.startswith(prefix + " ")
    return any(matches(p) for p in ALLOW) and not any(matches(p) for p in DENY)


@pytest.mark.parametrize("command", [
    "git mv tests/test_tmp_debug.py tests/test_da_g17_screens.py",
    "git mv src/agents/old_name.py src/agents/new_name.py",
    "git mv specs/fix-g-24-draft.md specs/fix-g-24.md",
    "git mv -v tests/a.py tests/b.py",
])
def test_a_rename_inside_src_tests_or_specs_is_allowed(command):
    assert s.check(bash(command)) is None
    assert allowed(command)


@pytest.mark.parametrize("command", [
    "git mv ops/quiet.py ops/quiet2.py", "git mv tests/a.py ops/a.py",
    "git mv .claude/settings.json tests/x.json", "git mv src/a.py ../outside.py",
    "git mv README.md docs/README.md", "git mv tests/../ops/quiet.py tests/q.py",
    "git mv -f tests/a.py tests/b.py", "git mv --force tests/a.py tests/b.py",
    "git mv -kf tests/a.py tests/b.py", "git mv tests/a.py",
])
def test_a_rename_anywhere_else_or_by_force_is_blocked(command):
    assert s.check(bash(command)) is not None


def test_the_allow_list_has_one_git_mv_entry_and_the_hook_checks_the_folders():
    """Permission rules cannot look inside a path, so the safety hook is what limits the folders."""
    assert [entry for entry in ALLOW if entry.startswith("Bash(git mv")] == ["Bash(git mv:*)"]
    assert allowed("git mv ops/quiet.py ops/q.py")  # passes the allow list ...
    assert s.check(bash("git mv ops/quiet.py ops/q.py")) is not None  # ... the hook refuses it
