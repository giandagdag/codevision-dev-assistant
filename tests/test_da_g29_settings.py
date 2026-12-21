import logging

import pytest

from agents.da_secret_key import get_secret_key
from configs.da_config import ConfigError, load_settings


def test_new_settings_have_safe_defaults():
    settings = load_settings(env_file=None, environ={})

    assert settings.admin_setup_code == ""  # empty = Admin self-sign-up is off
    assert settings.admins_file is None
    assert settings.session_idle_minutes == 30
    assert settings.cookie_secure is False
    assert "setup" not in repr(settings).lower()


def test_new_settings_are_read():
    settings = load_settings(
        env_file=None,
        environ={
            "DA_ADMIN_SETUP_CODE": "open-sesame",
            "DA_SESSION_IDLE_MINUTES": "10",
            "DA_COOKIE_SECURE": "TRUE",
            "DA_SECRET_KEY": "abc",
        },
    )

    assert settings.admin_setup_code == "open-sesame"
    assert settings.session_idle_minutes == 10
    assert settings.cookie_secure is True
    assert "open-sesame" not in repr(settings) and "abc" not in repr(settings)


def test_bad_idle_minutes_is_refused():
    with pytest.raises(ConfigError):
        load_settings(env_file=None, environ={"DA_SESSION_IDLE_MINUTES": "0"})


def test_retired_settings_log_one_line_each_without_the_value(caplog):
    environ = {"DA_DEVELOPER_ID": "secretish-id", "DA_SENIOR_IDS": "a,b"}
    with caplog.at_level(logging.WARNING):
        load_settings(env_file=None, environ=environ)

    lines = [r.getMessage() for r in caplog.records if "no longer used" in r.getMessage()]
    assert lines == [
        "DA_DEVELOPER_ID is no longer used: people sign in now.",
        "DA_SENIOR_IDS is no longer used: people sign in now.",
    ]


def test_secret_key_is_made_once_and_reused(make_settings):
    settings = make_settings()

    first = get_secret_key(settings)

    assert len(first) == 64
    assert (settings.db_path.parent / "da_secret.key").exists()
    assert get_secret_key(settings) == first


def test_secret_key_from_env_wins_and_writes_no_file(make_settings):
    settings = make_settings(secret_key="from-env")

    assert get_secret_key(settings) == "from-env"
    assert not (settings.db_path.parent / "da_secret.key").exists()
