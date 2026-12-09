"""G13 K2: allowed = standard library or installed, minus blocked imports."""

from types import SimpleNamespace

from agents import da_installed_packages as pk
from agents.da_installed_packages import InstalledList, Package, allowed


def _policy(approved=(), blocked=("requests",)):
    return SimpleNamespace(approved_libraries=list(approved), build_blocked_imports=list(blocked))


def _installed(monkeypatch, *names, error=""):
    found = InstalledList(tuple(Package(n, n, "1.0") for n in names), 1.0, error)
    monkeypatch.setattr(pk, "_settings", object())
    monkeypatch.setattr(pk, "installed_packages", lambda settings, force=False: found)


def test_g13_19_installed_and_standard_allowed_blocked_refused(monkeypatch):
    _installed(monkeypatch, "pandas", "requests")
    policy = _policy()
    assert allowed("pandas", policy)
    assert allowed("json", policy)
    assert allowed("xml.etree.ElementTree", policy)
    assert not allowed("requests", policy)  # installed but blocked
    assert not allowed("email-validator", policy)  # not installed


def test_g13_19_approved_but_not_installed_is_not_allowed(monkeypatch):
    _installed(monkeypatch, "pandas")
    assert not allowed("openpyxl", _policy(approved=["openpyxl"]))


def test_g13_19_unread_list_falls_back_to_approved(monkeypatch):
    _installed(monkeypatch, error="no python")
    policy = _policy(approved=["openpyxl"])
    assert allowed("openpyxl", policy)
    assert not allowed("other", policy)


def test_g13_19_unconfigured_uses_approved_list():
    assert allowed("openpyxl", _policy(approved=["openpyxl"]))
