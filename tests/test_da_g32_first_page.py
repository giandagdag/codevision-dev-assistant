"""G32 Part 2: the first page after sign-in loads in a freshly started app (#205).

pytest has usually imported every library already, so a library imported inside a callback can only
show in a new Python process. tests/da_first_page_child.py is that process.

The cause was our own da_part_boundary, loaded a second time under its bare name. These tests fail
if that comes back, or if a page ever starts to import another component library late.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from agents import da_accounts
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from layouts.da_admin_page import ADMIN_PATH
from layouts.da_build_panel import REPORT_DOWNLOAD_TYPE
from layouts.da_capability_map_view import MAP_PATH
from layouts.da_inbox_page import INBOX_PATH
from tests.da_build_play import ready_with_workspace
from tests.test_da_g29_sign_in_pages import GOOD, NOW

CHILD = Path(__file__).with_name("da_first_page_child.py")


@pytest.fixture
def open_in_fresh_process(tmp_path, db_path, make_settings, published_rulebook, monkeypatch):
    """Start the app in a new process, sign ADM001 in and open one address."""
    # Also for this process: the account request below writes to the audit file in that folder.
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    admins = tmp_path / "da_admins.json"
    admins.write_text(json.dumps([{"lan_id": "ADM001", "name": "Ada Min"}]), encoding="utf-8")
    da_accounts.request_account(  # pending; being on the Admin list makes it active at sign-in
        make_settings(admins_file=admins), "ADM001", "Ada Min", "adm001@uobgroup.com", GOOD, GOOD,
        now=NOW,
    )  # fmt: skip
    # Drop every DA_ value of this computer, then set only the test's own.
    env = {name: value for name, value in os.environ.items() if not name.startswith("DA_")}
    env |= {
        "DA_LLM_PROVIDER": "fake",
        "DA_DB_PATH": str(db_path),
        "DA_ADMINS_FILE": str(admins),
        "DA_CODE_INDEX_DIR": str(tmp_path / "index"),
        "PYTHONIOENCODING": "utf-8",
    }

    def run(address):
        done = subprocess.run(
            [sys.executable, str(CHILD), address], capture_output=True, text=True,
            encoding="utf-8", env=env, cwd=tmp_path, timeout=300, check=False,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr[-3000:]
        return json.loads(done.stdout.splitlines()[-1]), done.stderr

    return run


def check_first_page(result, log, output_start):
    """Nothing was imported late, every callback answered, and the page's own callback drew."""
    assert result["late"] == [], f"component libraries imported inside a callback: {result['late']}"
    failed = [(call["call"], call["status"]) for call in result["calls"] if call["status"] >= 400]
    assert not failed, log[-3000:]
    assert result["calls"][0]["status"] == 200  # the page itself, not a redirect to sign-in
    drawn = [call for call in result["calls"] if call["call"].startswith(output_start)]
    assert [call["status"] for call in drawn] == [200]
    text = json.dumps(drawn[0]["reply"])
    assert "(DA-E-" not in text  # show_page answers 200 with such a code when a draw failed
    return drawn[0]["reply"]["response"], text


def test_g32_3_home_is_the_first_page(open_in_fresh_process):
    _, text = check_first_page(*open_in_fresh_process("/"), "da-page-content.")
    assert "My recent requests" in text


def test_admin_is_the_first_page(open_in_fresh_process):
    _, text = check_first_page(*open_in_fresh_process(ADMIN_PATH), "..da-admin-content.")
    assert "Overview" in text


@pytest.mark.parametrize("address, shell", [
    (INBOX_PATH, "da-inbox-shell"), (MAP_PATH, "da-map-shell"),
])  # fmt: skip
def test_inbox_and_capability_map_are_the_first_page(open_in_fresh_process, address, shell):
    response, _ = check_first_page(*open_in_fresh_process(address), f"..{shell}.")
    assert response[shell]["style"].get("display") != "none"  # shown, not the hidden shell


def test_a_request_with_a_test_report_is_the_first_page(open_in_fresh_process, make_settings):
    """The test report has no address of its own: it is the Tests tab of a built request."""
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id)
    result = open_in_fresh_process(f"/?request={request_id}")
    _, text = check_first_page(*result, "da-page-content.")
    assert REPORT_DOWNLOAD_TYPE in text  # the button only a built request with a report has
