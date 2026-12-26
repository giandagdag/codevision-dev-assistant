"""Fix G39 step 5: the two settings, and the private files that no test run may read (A4, A10)."""

import dataclasses
import logging
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from agents import da_sandbox, da_sandbox_lock, da_sandbox_python
from agents.da_sandbox import run_tests
from configs.da_config import ConfigError, load_settings
from tests.da_g39_attacks import EXCLUDE, REFERENCE, run, test_text

SRC = Path(__file__).resolve().parents[1] / "src"


def load(**environ):
    return load_settings(env_file=None, environ=environ)


@pytest.fixture
def heard(monkeypatch):
    """The warnings of the lock. Its logger has its own handler, so caplog does not see it."""
    lines = []
    monkeypatch.setattr(
        da_sandbox_lock.logger, "warning", lambda text, *args: lines.append(text % args)
    )
    return lines


# --- the settings ---


def test_empty_settings_give_the_defaults():
    for settings in (load(), load(DA_SANDBOX_MEMORY_MB="", DA_SANDBOX_READ_DIRS=" ")):
        assert (settings.sandbox_memory_mb, settings.sandbox_read_dirs) == (2048, ())


@pytest.mark.parametrize("value", ["512", "8192"])
def test_the_memory_setting_takes_its_limits(value):
    assert load(DA_SANDBOX_MEMORY_MB=value).sandbox_memory_mb == int(value)


@pytest.mark.parametrize("value", ["511", "8193", "2 GB", "-1"])
def test_another_memory_setting_stops_the_app(value):
    with pytest.raises(ConfigError, match="DA_SANDBOX_MEMORY_MB .* from 512 to 8192"):
        load(DA_SANDBOX_MEMORY_MB=value)


def test_the_folders_are_a_list_with_commas(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two words"

    settings = load(DA_SANDBOX_READ_DIRS=f"{one}, {two},")

    assert settings.sandbox_read_dirs == (str(one), str(two))


@pytest.mark.parametrize(
    ("name", "value", "kind"),
    [
        ("DA_DB_PATH", "data/made_up.db", "the database"),
        ("DA_DB_PATH", "data/made_up.db", "the sign-in key"),
        ("DA_ADMINS_FILE", "data/people.json", "the Admin list"),
    ],
)
def test_a10_a_folder_that_holds_a_private_file_stops_the_app(tmp_path, name, value, kind):
    with pytest.raises(ConfigError) as error:
        load(**{name: str(tmp_path / value), "DA_SANDBOX_READ_DIRS": str(tmp_path)})

    assert "DA_SANDBOX_READ_DIRS" in str(error.value) and kind in str(error.value)
    assert str(tmp_path) not in str(error.value)


def test_a10_the_folder_of_the_app_itself_is_refused():
    with pytest.raises(ConfigError, match="the settings file, the logs, the index"):
        load(DA_SANDBOX_READ_DIRS=str(SRC.parent))


def test_a10_works_in_a_fresh_python_that_loads_the_settings_first(tmp_path):
    """The check needs a file that needs the settings, so the order of loading could break it."""
    code = (
        "import sys\n"
        f"sys.path.insert(0, {str(SRC)!r})\n"
        "from configs.da_config import ConfigError, load_settings\n"
        "place = sys.argv[1]\n"
        "try:\n"
        "    load_settings(None, {'DA_DB_PATH': place + '/x.db', 'DA_SANDBOX_READ_DIRS': place})\n"
        "except ConfigError as error:\n"
        "    print('refused:', error)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True, check=False
    )
    assert done.stdout.startswith("refused: DA_SANDBOX_READ_DIRS"), done.stderr


# --- a folder that is allowed ---


def test_a_folder_of_the_setting_may_be_read_and_not_changed(tmp_path, make_settings):
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "words.txt").write_text("made up", encoding="utf-8")
    settings = dataclasses.replace(
        make_settings(db_path=tmp_path / "data" / "x.db"), sandbox_read_dirs=(str(extra),)
    )
    text = test_text([
        f"print(open({str(extra / 'words.txt')!r}).read())",
        f"open({str(extra / 'words.txt')!r}, 'a')",
    ])  # fmt: skip

    result = run_tests(
        REFERENCE, {}, "g39", text, exclude=EXCLUDE, timeout_seconds=30, settings=settings
    )

    assert "made up" in result.output
    assert result.blocked == ["changing a file outside the test folder (words.txt)"]


# --- A4 ---


def test_a4_every_private_file_is_looked_at(make_settings, tmp_path):
    settings = make_settings(db_path=tmp_path / "x.db")

    kinds = {kind for kind, _path in da_sandbox_lock.private_files(settings)}

    assert kinds == {"the settings file", "the logs", "the index", "the database",
                     "the Admin list", "the sign-in key"}  # fmt: skip


def test_a4_the_place_counts_also_when_the_file_is_not_there_yet(make_settings, tmp_path):
    settings = make_settings(db_path=tmp_path / "lib" / "x.db", admins_file=tmp_path / "a.json")

    kinds = da_sandbox_lock.exposed_kinds(settings, [tmp_path / "lib"])

    assert kinds == ["the database", "the sign-in key"]
    assert da_sandbox_lock.exposed_kinds(settings, [tmp_path / "li"]) == []  # not half a name


def test_t5_a_private_file_in_a_readable_part_is_reported_without_its_place(
    make_settings, tmp_path, monkeypatch, heard
):
    monkeypatch.setattr(sys, "exec_prefix", str(tmp_path))
    (tmp_path / "lib").mkdir()
    settings = make_settings(db_path=tmp_path / "lib" / "x.db")

    result = run_tests(
        REFERENCE, {}, "g39", test_text(["pass"]), exclude=EXCLUDE, timeout_seconds=30,
        settings=settings,
    )  # fmt: skip

    assert result.ok  # it does not stop a run
    assert heard == ["The test sandbox lock is not working: the tests could read the database, "
                     "the Admin list, the sign-in key."]  # fmt: skip


def test_a4_the_app_next_to_the_readable_parts_is_fine(make_settings, tmp_path, monkeypatch, heard):
    monkeypatch.setattr(sys, "exec_prefix", str(tmp_path))
    (tmp_path / "lib").mkdir()
    settings = make_settings(db_path=tmp_path / "app" / "x.db")
    own = da_sandbox_python.test_python(None)

    assert da_sandbox_lock.exposed_to_tests(settings, own) == [] and heard == []


def test_a4_another_python_is_asked_once_for_its_own_folders(make_settings, tmp_path, monkeypatch):
    asked = []
    real = da_sandbox_python._probe
    monkeypatch.setattr(da_sandbox_python, "_folders", {})
    monkeypatch.setattr(
        da_sandbox_python, "_probe", lambda path, args: asked.append(path) or real(path, args)
    )
    other = da_sandbox_python.TestPython(sys.executable, "codevision", (3, 14, 0))
    library = Path(sys.base_prefix) / ("Lib" if sys.platform == "win32" else "lib")
    settings = make_settings(db_path=library / "x.db")

    for _ in range(2):
        assert "the database" in da_sandbox_lock.exposed_to_tests(settings, other)
    assert asked == [sys.executable]


def test_a4_a_python_that_cannot_answer_is_not_called_safe(make_settings, monkeypatch, heard):
    monkeypatch.setattr(da_sandbox_python, "_folders", {})
    monkeypatch.setattr(da_sandbox_python, "_probe", lambda path, args: None)
    other = da_sandbox_python.TestPython(sys.executable, "codevision", (3, 14, 0))

    assert da_sandbox_lock.exposed_to_tests(make_settings(), other) is None
    assert heard == ["The folders that the test Python may read could not be checked."]
    assert da_sandbox_python._folders == {}  # so it is asked again


def test_without_settings_or_with_old_ones_the_run_uses_the_defaults(monkeypatch):
    seen = []

    def popen(command, **_options):
        seen.append(command[5:])
        raise OSError("fake: not started")

    monkeypatch.setattr(da_sandbox.subprocess, "Popen", popen)
    run(test_text(["pass"]))
    run_tests(REFERENCE, {}, "g39", test_text(["pass"]), exclude=EXCLUDE, timeout_seconds=5,
              settings=SimpleNamespace(codevision_python=""))  # fmt: skip

    assert seen == [["2048"], ["2048"]]


def test_the_log_of_the_lock_is_a_normal_app_log():
    assert isinstance(da_sandbox_lock.logger, logging.Logger)
