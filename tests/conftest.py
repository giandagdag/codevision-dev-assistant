"""Shared test helpers. Nothing here touches a real AI, the internet, .env, or the real database."""

from datetime import UTC, datetime

import anthropic
import pytest

from agents import da_escalation_routing, da_llm_client, da_rejected_reply_log
from configs.da_config import PROJECT_ROOT, Settings
from db_table_functions.db_tbl_da_rulebook import (
    SEED_RULEBOOK_FILE,
    load_rulebook_file,
    publish_first_version,
)
from tests.da_browser import _chromium, make_live_page, make_page  # noqa: F401  (browser fixtures, skip when missing)
from tests.da_browser_retry import (  # noqa: F401  (G21 B2: one retry for browser tests only)
    pytest_runtest_protocol,
    pytest_terminal_summary,
)

SEED_PUBLISHED_AT = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def block_real_claude(monkeypatch):
    """Safety net for rule R3: any test that forgets to mock Claude fails instead of calling it."""

    def refuse(*args, **kwargs):
        raise AssertionError("A test tried to create a real Anthropic client. Mock it instead.")

    monkeypatch.setattr(anthropic, "Anthropic", refuse)


@pytest.fixture(autouse=True)
def keep_rejected_reply_log_out_of_the_project(monkeypatch, tmp_path):
    """Tests that reject replies write to a temporary log, never into the real logs/ folder."""
    monkeypatch.setattr(da_rejected_reply_log, "LOG_FILE", tmp_path / "logs" / "rejected.log")


@pytest.fixture(autouse=True)
def keep_model_names_out_of_the_project(monkeypatch, tmp_path):
    """G41 C7: a test client with the default database never writes into the real data/ folder."""
    from agents import da_models_seen

    real, project_data = da_models_seen.scorecard_dir, PROJECT_ROOT / "data"
    monkeypatch.setattr(
        da_models_seen, "scorecard_dir",
        lambda db_path: tmp_path / "project-scorecard"
        if real(db_path).parent == project_data else real(db_path),
    )  # fmt: skip


@pytest.fixture(autouse=True)
def forget_admin_lookup(monkeypatch):
    """G13 Q5: the app tells the routing module who the Admins are; a test starts with that unset
    (an escalation with no senior stays Unassigned, as before) and sets it where it needs it."""
    monkeypatch.setattr(da_escalation_routing, "_settings", None)


@pytest.fixture(autouse=True)
def sign_in_off_for_tests(monkeypatch):
    """G29 D2: the old single-user tests run with no sign-in, as before. A G29 test that needs the
    real guard sets this switch back to False with monkeypatch."""
    from agents import da_current_user

    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", True)


@pytest.fixture(autouse=True)
def no_real_logos(monkeypatch, tmp_path):
    """G34: a test never reads the real logos of this computer. Logo tests put made-up pictures in
    this folder (`tests/da_brand_files.py`)."""
    from web import da_brand

    monkeypatch.setattr(da_brand, "BRAND_DIR", tmp_path / "brand")


@pytest.fixture(autouse=True)
def forget_package_lookup(monkeypatch):
    """G13 K2: create_app sets the settings for the installed list; a test starts with it unset
    (the old approved list serves) and sets it where it needs the real list."""
    from agents import da_installed_packages

    monkeypatch.setattr(da_installed_packages, "_settings", None)


@pytest.fixture
def sleeps(monkeypatch):
    """No real waiting in the onprem client's retries: the waits it asked for are kept here."""
    waits: list[int] = []
    monkeypatch.setattr(da_llm_client, "sleep", waits.append)
    return waits


@pytest.fixture
def db_path(tmp_path):
    """A fresh, empty database file in a temporary folder, deleted after the test."""
    return tmp_path / "test.db"


@pytest.fixture
def seed_rulebook():
    """The made-up starter rulebook from src/data, as a Rulebook object."""
    return load_rulebook_file(SEED_RULEBOOK_FILE)


@pytest.fixture
def published_rulebook(db_path, seed_rulebook):
    """Publish the seed as v1 in the test database. Requests can only be created after this."""
    return publish_first_version(
        db_path, seed_rulebook, "admin-0001", "Starter rulebook", now=SEED_PUBLISHED_AT
    )


@pytest.fixture
def make_settings(db_path):
    """Build Settings directly, with a temporary database, instead of reading .env."""

    def build(**changes):
        values = {
            "llm_provider": "fake",
            "claude_generator_model": "",
            "claude_reviewer_model": "",
            "db_path": db_path,
            "anthropic_api_key": "",
        }
        values.update(changes)
        return Settings(**values)

    return build

