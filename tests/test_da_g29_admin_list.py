import json
import logging

from agents.da_admin_access import is_admin
from agents.da_admin_list import load_admin_list


def write(settings, text):
    (settings.db_path.parent / "da_admins.json").write_text(text, encoding="utf-8")


def test_valid_file_gives_people_in_capitals(make_settings):
    settings = make_settings()
    write(settings, json.dumps([{"lan_id": "gdag01", "name": "Gian Dagdag"}]))

    admins = load_admin_list(settings)

    assert admins.people == (("GDAG01", "Gian Dagdag"),)
    assert admins.from_file and not admins.error
    assert is_admin(settings, "gdag01")
    assert not is_admin(settings, "OTHER1")


def test_missing_file_falls_back_to_admin_ids(make_settings):
    settings = make_settings(admin_ids=("boss-01",))

    admins = load_admin_list(settings)

    assert not admins.from_file
    assert is_admin(settings, "boss-01")
    assert not is_admin(settings, "dev-0002")


def test_bad_files_give_empty_list_and_one_log_line(make_settings, caplog):
    bad = [
        "not json",
        json.dumps({"lan_id": "GDAG01"}),
        json.dumps([{"lan_id": "TOOLONG1", "name": "A"}]),
        json.dumps([{"lan_id": "GDAG01", "name": "A"}, {"lan_id": "gdag01", "name": "B"}]),
    ]
    for text in bad:
        settings = make_settings(admin_ids=("GDAG01",))
        write(settings, text)
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            admins = load_admin_list(settings)
        assert admins.people == () and admins.error
        assert len([r for r in caplog.records if "Admin list file" in r.message]) == 1
        # A bad file means nobody is Admin by the file, even when DA_ADMIN_IDS names them.
        assert not is_admin(settings, "GDAG01")
