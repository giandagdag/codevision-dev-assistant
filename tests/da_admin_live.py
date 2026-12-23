"""Fix G37: a running Admin console for the browser tests, with a made-up job that starts and ends
when the test says so. Made-up data only; no AI, no index build, no other Python."""

import json
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from agents import da_admin_job as job
from agents import da_admin_watch as watch
from agents.da_admin_rebuild import LOCK_NAME
from agents.da_admin_tag_store import save_store
from agents.da_arch_demo import DEMO_RULES
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from db_table_functions.db_tbl_da_rulebook import get_active_version, save_new_version
from layouts import da_admin_page as admin_layout
from layouts.da_admin_common import ADMIN_TABS
from layouts.da_admin_page import ADMIN_PATH
from web import da_home_web_server as server_module

ADMIN = "admin-0001"
POLL_MS = 700  # the page asks for the job this often in these tests (15 seconds in the app)
LABELS = {tab: label for tab, label, _ in ADMIN_TABS}


@dataclass
class AdminLive:
    url: str
    settings: object
    folder: Path  # the index folder: the job files and the AI cards live here

    def start_job(self) -> None:
        started = datetime.now()
        job.begin(self.folder, started, ADMIN, "full", "Manual")
        lock = {"started": started.isoformat(), "by": ADMIN}
        (self.folder / LOCK_NAME).write_text(json.dumps(lock), encoding="utf-8")

    def end_job(self) -> None:
        (self.folder / LOCK_NAME).unlink()

    def save_cards(self, *names: str) -> None:
        """One open AI card for each name. The first one fits no capability (it brings the Re-check
        button), the others are proposed for the made-up capability."""
        modules = {
            f"src/demo/{name}.py": {
                "state": "proposed", "proposed_capability": "" if i == 0 else "Made-up area",
                "confidence": "high", "summary": f"Program {name}.", "reason": "made up",
                "file_hash": "h",
            }
            for i, name in enumerate(names)
        }  # fmt: skip
        save_store({"modules": modules, "runs": []}, self.folder)

    def save_without_a_backup(self) -> None:
        """A new version whose first capability has no backup senior (Overview then says Assign)."""
        active = get_active_version(self.settings.db_path)
        first, *others = active.rulebook.policy.capabilities
        capabilities = [first.model_copy(update={"backup_senior": ""}), *others]
        policy = active.rulebook.policy.model_copy(update={"capabilities": capabilities})
        updated = active.rulebook.model_copy(update={"policy": policy})
        save_new_version(
            self.settings.db_path, updated, active.version_number, ADMIN, "No backup yet"
        )

    def save_with_architecture_rules(self) -> None:
        """A new version with the demo rules (Project charter then shows its report buttons)."""
        active = get_active_version(self.settings.db_path)
        charter = active.rulebook.charter.model_copy(update={"arch_rules": DEMO_RULES})
        updated = active.rulebook.model_copy(update={"charter": charter})
        save_new_version(
            self.settings.db_path, updated, active.version_number, ADMIN, "Demo rules"
        )


@pytest.fixture
def admin_live(make_settings, published_rulebook, monkeypatch, tmp_path):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    folder = tmp_path / "index"
    folder.mkdir()
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(folder))
    for module in (watch, admin_layout):
        monkeypatch.setattr(module, "IDLE_MS", POLL_MS)
    monkeypatch.setattr(watch, "RUNNING_MS", POLL_MS)
    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    live = AdminLive(f"http://127.0.0.1:{server.server_port}{ADMIN_PATH}", settings, folder)
    live.save_cards("one", "two")
    yield live
    server.shutdown()


def expect(locator):
    """Playwright's own waiting check, with 20 seconds for a slow runner. Imported here, so a
    computer without Playwright skips these tests and does not fail on the import."""
    from playwright.sync_api import expect as playwright_expect

    playwright_expect.set_options(timeout=20000)
    return playwright_expect(locator)


def wait_polls(page, count: int = 3) -> None:
    """Long enough for `count` polls: a job must run for one whole poll, or the page misses it."""
    page.wait_for_timeout(count * POLL_MS + 500)


def click_tab(page, tab: str) -> None:
    page.get_by_role("tab", name=LABELS[tab], exact=True).click()


def body_of(page, tab: str):
    return page.locator(f"#adm-body-{tab}")


def wait_built(page, tab: str) -> None:
    """Until the tab that was opened shows its content and no longer "Opening..."."""
    expect(body_of(page, tab)).to_be_visible()
    expect(body_of(page, tab)).not_to_contain_text("Opening...")


def open_with_console(make_live_page, url: str):
    """(page, errors): the page opened with a list that collects every console error."""
    page = make_live_page("about:blank")
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.get_by_role("tab", name=LABELS["overview"], exact=True).wait_for(timeout=30000)
    return page, errors
