"""Fix G37 step 6 (Part D, T10): the index file is read once, until it changes. Made-up paths."""

import json

import pytest

from agents import da_admin_modules as modules
from agents.da_admin_modules import module_paths
from agents.da_code_index import PIECES_NAME


@pytest.fixture
def reads(monkeypatch):
    """One entry for each time an index file is really read; nothing is kept at the start."""
    monkeypatch.setattr(modules, "_kept", None)
    seen, real = [], json.loads

    def loads(text, *args, **kwargs):
        seen.append(text)
        return real(text, *args, **kwargs)

    monkeypatch.setattr(modules.json, "loads", loads)
    return seen


def write_index(folder, *paths):
    text = json.dumps({"pieces": [{"path": p} for p in paths]})
    (folder / PIECES_NAME).write_text(text, encoding="utf-8")


def test_t10_an_unchanged_index_is_read_once_and_a_changed_one_again(tmp_path, reads):
    write_index(tmp_path, "b.py", "a.py", "a.py")
    assert [module_paths(index_dir=tmp_path) for _ in range(3)] == [["a.py", "b.py"]] * 3
    assert len(reads) == 1

    write_index(tmp_path, "a.py", "new.py")
    assert module_paths(index_dir=tmp_path) == ["a.py", "new.py"]
    assert len(reads) == 2


def test_another_index_folder_is_another_answer(tmp_path, reads):
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        write_index(tmp_path / name, f"{name}.py")
    assert module_paths(index_dir=tmp_path / "one") == ["one.py"]
    assert module_paths(index_dir=tmp_path / "two") == ["two.py"]


def test_a_caller_that_changes_its_list_does_not_change_the_kept_one(tmp_path, reads):
    write_index(tmp_path, "a.py")
    module_paths(index_dir=tmp_path).append("mine.py")
    module_paths(index_dir=tmp_path).append("mine.py")
    assert module_paths(index_dir=tmp_path) == ["a.py"]


def test_a_damaged_or_missing_index_works_as_before_and_is_not_kept(tmp_path, reads, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "from_files.py").write_text("", encoding="utf-8")
    monkeypatch.setenv("DA_CODE_INDEX_SOURCE", str(source))
    assert module_paths(index_dir=tmp_path) == ["from_files.py"]  # no index file

    write_index(tmp_path, "a.py")
    assert module_paths(index_dir=tmp_path) == ["a.py"]
    (tmp_path / PIECES_NAME).write_text("{damaged", encoding="utf-8")
    assert module_paths(index_dir=tmp_path) == ["from_files.py"]
    write_index(tmp_path, "a.py", "b.py")
    assert module_paths(index_dir=tmp_path) == ["a.py", "b.py"]
