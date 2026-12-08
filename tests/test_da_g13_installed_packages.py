"""G13 K1: the installed-package list over a fake test Python."""

import sys
from types import SimpleNamespace

import pytest
from src.agents import da_installed_packages as ip

OUT = "yaml\tPyYAML\t6.0\npydantic\tpydantic\t2.9\n\n"


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    ip._cache.clear()
    calls = []

    def fake_probe(path, args):
        calls.append(path)
        return OUT

    monkeypatch.setattr(ip, "_probe", fake_probe)
    return calls


SETTINGS = SimpleNamespace(codevision_python="")


def test_reads_names_and_versions(_fresh):
    found = ip.installed_packages(SETTINGS)
    assert found.error == ""
    assert {(p.import_name, p.name, p.version) for p in found.packages} == {
        ("yaml", "PyYAML", "6.0"), ("pydantic", "pydantic", "2.9")
    }
    assert found.import_names == {"yaml", "pydantic"}
    assert _fresh == [sys.executable]


def test_cached_for_ten_minutes_then_asked_again(_fresh, monkeypatch):
    ip.installed_packages(SETTINGS)
    ip.installed_packages(SETTINGS)
    assert len(_fresh) == 1
    real = ip.time.monotonic
    monkeypatch.setattr(ip.time, "monotonic", lambda: real() + ip.CACHE_SECONDS + 1)
    ip.installed_packages(SETTINGS)
    assert len(_fresh) == 2


def test_check_again_forgets_the_cache(_fresh):
    ip.installed_packages(SETTINGS)
    ip.check_again(SETTINGS)
    assert len(_fresh) == 2


def test_failed_read_is_not_kept(monkeypatch):
    monkeypatch.setattr(ip, "_probe", lambda path, args: None)
    assert ip.installed_packages(SETTINGS).error
    monkeypatch.setattr(ip, "_probe", lambda path, args: OUT)
    assert ip.installed_packages(SETTINGS).error == ""


def test_failed_check_again_keeps_the_older_list(monkeypatch):
    ip.installed_packages(SETTINGS)
    monkeypatch.setattr(ip, "_probe", lambda path, args: None)
    assert ip.check_again(SETTINGS).import_names == {"yaml", "pydantic"}


def test_unusable_python_gives_its_error(tmp_path):
    found = ip.installed_packages(SimpleNamespace(codevision_python=str(tmp_path / "none.exe")))
    assert found.error and not found.packages


def test_real_python_lists_itself(monkeypatch):
    from src.agents import da_sandbox_python as sp

    monkeypatch.setattr(ip, "_probe", sp._probe)  # the real probe, no fake
    assert "pytest" in ip.installed_packages(SETTINGS).import_names
