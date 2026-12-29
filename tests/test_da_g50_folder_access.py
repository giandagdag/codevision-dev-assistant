"""Fix G50: the button "Allow folder access" is steady, says what it does, and the screen says what
to press. Mostly in a real browser, against the real page, with the fake AI.

Chrome's permission box cannot be clicked in a headless browser, so the page gets a stand-in that
also counts every question. Only the check at work proves it with the real box.
Skipped, not failed, when Playwright or its browser is missing."""

import ast
import re
import threading
import time
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from agents import da_build_flow as flow
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts.da_busy_text import busy_line
from tests.da_browser import INIT_SCRIPT, SEED_JS
from tests.da_build_play import ready_with_workspace
from tests.da_workspace_play import good_folder
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

SRC = Path(__file__).resolve().parents[1] / "src"
NAME = "Allow folder access"
WAIT_MS = 20000
WRITTEN_BANNER = "The code files are in your folder"
NOT_WRITTEN_BANNER = "Built, not written yet"

# `answer` is what the developer does in Chrome's box: granted, denied, or closed (the picker).
PERMISSION_SCRIPT = """
window.__perm = '%s'; window.__answer = 'granted'; window.__asked = 0; window.__picked = 0;
FileSystemHandle.prototype.queryPermission = async () => window.__perm;
FileSystemHandle.prototype.requestPermission = async () => {
  window.__asked += 1;
  if (window.__answer === 'granted') { window.__perm = 'granted'; }
  return window.__perm;
};
window.showDirectoryPicker = async () => {
  window.__picked += 1;
  if (window.__answer === 'closed') { throw new DOMException('closed', 'AbortError'); }
  const top = await navigator.storage.getDirectory();
  return window.__next ? top.getDirectoryHandle(window.__next, { create: true }) : top;
};
"""
# What an earlier visit left behind: this browser remembers the folder.
REMEMBER_JS = """
async (name) => {
  const top = await navigator.storage.getDirectory();
  const folder = await top.getDirectoryHandle(name, { create: true });
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open('da_workspace', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('handles');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  await new Promise((resolve, reject) => {
    const tx = db.transaction('handles', 'readwrite');
    tx.objectStore('handles').put(folder, 'handle');
    tx.oncomplete = resolve;
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}
"""
# Found by its id, not its name: the check must see a gap of the button under any name.
RECORD_JS = """
() => {
  window.__frames = [];
  const seen = (el) => !!el && el.getClientRects().length > 0;
  const look = () => {
    window.__frames.push([
      seen(document.querySelector(`button[id*='"index":"reconnect"']`)),
      seen(document.getElementById('da-ws-perm-needs')),
      seen(document.getElementById('da-ws-perm-ok')),
    ]);
    requestAnimationFrame(look);
  };
  look();
}
"""


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def ready(settings):
    """(request id, pretend folder): the folder "codevision" is linked, no build yet."""
    return ready_with_workspace(settings)


@pytest.fixture
def open_request(settings, _chromium):
    """Open one request in a fresh browser. `permission` is Chrome's answer when the page opens;
    `remembered` False is a browser that forgot the folder."""
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    contexts = []

    def build(request_id, permission="prompt", remembered=True):
        context = _chromium.new_context()
        contexts.append(context)
        page = context.new_page()
        page.add_init_script(INIT_SCRIPT)
        page.add_init_script(PERMISSION_SCRIPT % permission)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("() => !!(window.dash_clientside && dash_clientside.set_props)")
        files = {f"codevision/{path}": text for path, text in good_folder().files.items()}
        page.evaluate(SEED_JS, files)
        if remembered:
            page.evaluate(REMEMBER_JS, "codevision")
        # Not a new page load: the stand-in keeps the remembered folder in this page's memory.
        page.evaluate(
            "(search) => { history.pushState({}, '', search);"
            " window.dispatchEvent(new PopStateEvent('popstate')); }",
            f"?request={request_id}",
        )
        page.locator("#da-ws-chip").wait_for(timeout=WAIT_MS)
        return page

    try:
        yield build
    finally:
        for context in contexts:
            context.close()
        server.shutdown()
        thread.join(timeout=5)


def allow(page):
    return page.get_by_role("button", name=NAME, exact=True)


def wait_redraws(page, count):
    """Wait until the server has drawn the page `count` more times (a running build does it every
    3 seconds)."""
    wanted, deadline = cb.SHOW_PAGE_CALLS + count, time.monotonic() + WAIT_MS / 1000
    while cb.SHOW_PAGE_CALLS < wanted:
        assert time.monotonic() < deadline, "the page was not drawn again"
        page.wait_for_timeout(100)
    page.wait_for_timeout(400)  # the browser has drawn it and has asked for the permission


def counters(page):
    return page.evaluate("() => [window.__asked, window.__picked]")


def start(settings, request_id):
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))


def finish(settings, request_id):
    from agents import da_build_loop as loop

    assert loop.run_build(settings, request_id) == "done"


# --- G50-1 and G50-5: steady, and never a question without a click ---


def test_g50_1_the_button_stays_visible_in_every_frame(settings, ready, open_request):
    request_id, _ = ready
    start(settings, request_id)
    page = open_request(request_id)
    page.locator("#da-ws-perm-needs").wait_for(state="visible", timeout=WAIT_MS)
    page.evaluate(RECORD_JS)

    wait_redraws(page, 2)
    finish(settings, request_id)
    page.get_by_text(NOT_WRITTEN_BANNER).first.wait_for(timeout=WAIT_MS)
    page.wait_for_timeout(500)

    frames = page.evaluate("() => window.__frames")
    assert len(frames) > 100
    gaps = [number for number, frame in enumerate(frames) if frame != [True, True, False]]
    assert gaps == [], f"{len(gaps)} of {len(frames)} frames: {[frames[n] for n in gaps[:3]]}"


@pytest.mark.parametrize("remembered", [True, False])
def test_g50_5_without_a_click_nothing_asks_for_the_folder(
    settings, ready, open_request, remembered
):
    request_id, _ = ready
    start(settings, request_id)
    page = open_request(request_id, remembered=remembered)

    wait_redraws(page, 1)
    finish(settings, request_id)
    page.get_by_text(NOT_WRITTEN_BANNER).first.wait_for(timeout=WAIT_MS)
    page.wait_for_timeout(500)

    assert counters(page) == [0, 0]
    assert flow.get_state(settings, request_id).step == "b_done"


def test_p1_before_a_build_the_button_and_the_chip_follow_the_browser(ready, open_request):
    """ws_ready: with permission no button and the tick; without it the button and "Needs your OK".
    A press that is allowed brings the tick back."""
    request_id, _ = ready
    granted = open_request(request_id, "granted")
    granted.wait_for_timeout(500)
    assert not allow(granted).is_visible() and granted.locator("#da-ws-perm-ok").is_visible()

    page = open_request(request_id)
    allow(page).wait_for(state="visible", timeout=WAIT_MS)
    assert not page.locator("#da-ws-perm-ok").is_visible()
    allow(page).click()

    allow(page).wait_for(state="hidden", timeout=WAIT_MS)
    page.locator("#da-ws-perm-ok").wait_for(state="visible", timeout=WAIT_MS)
    assert counters(page) == [1, 0]


# --- G50-10: the new name ---


def screen_texts(path: Path) -> list[str]:
    """Every text in a source file that can reach a screen: no comments and no docstrings."""
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".js":
        return [re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.DOTALL)]
    tree = ast.parse(source)
    docs = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
    }
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
    ]


def test_g50_10_no_text_on_a_screen_says_reconnect():
    files = [*SRC.rglob("*.py"), *SRC.rglob("*.js")]
    assert len(files) > 100

    found = [path.name for path in files if any("Reconnect" in t for t in screen_texts(path))]

    assert found == []


def test_p2_the_waiting_line_belongs_to_the_new_name():
    assert busy_line(NAME) == "⏳ Connecting to your folder…"
