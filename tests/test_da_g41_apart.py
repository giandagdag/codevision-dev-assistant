"""Fix G41 step 5 (B2, T2): a whole scorecard run changes nothing of the installation around it,
byte for byte:database (requests, Inbox, health numbers, audit trail), index, catalog and logs."""

import json
import tempfile
from datetime import datetime

import pytest
import requests

from agents import da_scorecard_job as sjob
from agents.da_admin_index import record_run
from agents.da_admin_metrics import health_report
from agents.da_code_index import PIECES_NAME
from agents.da_escalation_routing import configure_admins
from agents.da_installed_packages import configure as configure_packages
from agents.da_rejected_reply_log import write_rejected_reply
from tests.da_old_shapes import build_old_data_pack
from tests.da_scorecard_ai import ScriptedAI, ScriptedBuilder
from tests.test_da_llm_client_onprem import onprem_settings


@pytest.fixture
def installation(make_settings, published_rulebook, monkeypatch, tmp_path):
    """A made-up installation: many requests, open Inbox items, an index with its job log, a list of
    Admins and a log. Returns its settings."""
    build_old_data_pack(make_settings())  # with the fake AI, as a test always makes them
    index = tmp_path / "index"
    index.mkdir()
    pieces = {"build_id": "real", "pieces": [{"path": "src/real/REAL_PROGRAM.py"}]}
    (index / PIECES_NAME).write_text(json.dumps(pieces), encoding="utf-8")
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(index))
    record_run("admin-0001", datetime(2026, 12, 1, 9, 0), True, 1, [], "Saved.", index, {})
    write_rejected_reply("CVDA-2026-0001", 1, "onprem", "m", ["bad"], "a real reply")
    admins = tmp_path / "admins.txt"
    admins.write_text("ADMIN01\n", encoding="utf-8")
    settings = onprem_settings(make_settings, search_provider="codevision", admins_file=admins)
    configure_admins(settings)
    configure_packages(settings)
    health_report(settings.db_path)  # makes the last empty tables, as an open Admin page does
    return settings


def _files(folder, but):
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and but not in path.parents
    }


@pytest.mark.parametrize("mind", ["good", "bad", "useless", "full"])
def test_t2_everything_else_is_the_same_byte_for_byte(installation, monkeypatch, tmp_path, mind):
    class Useless(ScriptedAI):
        """Its answers are not usable, so the app writes them to a log."""

        def reply(self, prompt):
            return "just words"

    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    monkeypatch.setattr(sjob, "ATTEMPTS", 1)
    scorecard = sjob.folder_of(installation)
    before = _files(tmp_path, scorecard)
    assert {"test.db", f"index/{PIECES_NAME}", "logs/rejected.log"} <= set(before)

    full = mind == "full"  # Fix G42: the run that also builds 6 programs
    ai = ScriptedBuilder() if full else (Useless if mind == "useless" else ScriptedAI)(mind)
    monkeypatch.setattr(requests, "post", ai)
    assert sjob.start_scorecard(installation, "admin-0001", wait=True, full=full)[0]
    run = sjob.all_runs(installation)[0].run
    assert (run.status, len(run.tries)) == ("complete", 20)
    assert [b.passed for b in run.builds] == [True] * (6 if full else 0)
    if mind == "useless":
        assert sum(t.unusable for t in run.tries) > 20

    after = _files(tmp_path, scorecard)
    assert sorted(after) == sorted(before)
    assert [name for name in before if after[name] != before[name]] == []
    assert list(temporary.iterdir()) == []  # the run cleans up after itself
    assert sorted(path.name for path in scorecard.iterdir()) == [
        "da_index_job.json", "da_models_seen.json", f"{run.run_id}.json",
    ]  # fmt: skip
