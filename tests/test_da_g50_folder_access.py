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
from agents import da_build_loop as loop
from agents import da_handoff_screen as handoff_screen
from agents import da_refine_actions as refine_actions
from agents import da_refine_flow as refine_flow
from agents import da_refine_lanes as lanes
from agents import da_workspace_flow as workspace_flow
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts.da_busy_text import busy_line
from tests.da_browser import INIT_SCRIPT, READ_JS, SEED_JS
from tests.da_build_play import CREATE, MODIFY, chat, ready_with_workspace
from tests.da_refine_play import written_request
from tests.da_tree import all_text
from tests.da_workspace_play import facts_of, good_folder, ready_to_build_id
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

SRC = Path(__file__).resolve().parents[1] / "src"
NAME = "Allow folder access"
WAIT_MS = 20000
WRITTEN_BANNER = "The code files are in your folder"
NOT_WRITTEN_BANNER = "Built, not written yet"
WRITING_LINE = "Your code files are being written to your folder"
FINISHED_LINE = "The build is finished. Press Allow folder access so I can write the files."
RUNNING_LINE = "Chrome needs your permission again before the files can be written."
BLOCKED_LINE = (
    "The browser did not allow the folder. Nothing was written. Press Allow folder access and "
    "choose Allow."
)
WRONG_FOLDER_LINE = "That is not the folder of this request. Nothing was written."
CHAT_SENTENCE = "The files are written when your folder is connected."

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
    `remembered` False is a browser that forgot the folder. `folder` holds the files; "" is the
    top folder, which has no name."""
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    contexts = []

    def build(request_id, permission="prompt", remembered=True, folder="codevision"):
        context = _chromium.new_context()
        contexts.append(context)
        page = context.new_page()
        page.add_init_script(INIT_SCRIPT)
        page.add_init_script(PERMISSION_SCRIPT % permission)
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.wait_for_function("() => !!(window.dash_clientside && dash_clientside.set_props)")
        files = {f"{folder}/{p}".lstrip("/"): text for p, text in good_folder().files.items()}
        page.evaluate(SEED_JS, files)
        if remembered:
            page.evaluate(REMEMBER_JS, folder)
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
    assert loop.run_build(settings, request_id) == "done"


# --- G50-1 and G50-5: steady, and never a question without a click ---


def test_g50_1_the_button_stays_visible_in_every_frame(settings, ready, open_request):
    request_id, _ = ready
    start(settings, request_id)
    page = open_request(request_id)
    page.locator("#da-ws-perm-needs").wait_for(state="visible", timeout=WAIT_MS)
    assert page.get_by_text(RUNNING_LINE).is_visible()  # P4: why the button is there
    assert allow(page).get_attribute("data-variant") == "light"
    page.evaluate(RECORD_JS)

    wait_redraws(page, 2)
    finish(settings, request_id)
    page.get_by_text(NOT_WRITTEN_BANNER).first.wait_for(timeout=WAIT_MS)
    page.wait_for_timeout(500)
    assert page.get_by_text(RUNNING_LINE).count() == 0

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


# --- G50-2 to G50-4 and G50-9: after the build ---


@pytest.fixture
def nothing_open(monkeypatch):
    """The review left nothing to fix, and the plan changes no file he already has (before the
    write the app takes such a file for his own edit). Then Ready for handoff is offered."""
    monkeypatch.setattr(handoff_screen, "get_open_fixes", lambda settings, request_id: [])
    monkeypatch.setattr(
        handoff_screen, "get_edit_view", lambda settings, request_id: refine_flow.EditView()
    )


@pytest.fixture
def built(settings, ready, nothing_open):
    """A request whose build is finished and not written."""
    request_id, _ = ready
    start(settings, request_id)
    finish(settings, request_id)
    return request_id


def ready_button(page):
    return page.get_by_role("button", name="Ready for handoff", exact=True)


def colour(button):
    return button.evaluate("(el) => getComputedStyle(el).backgroundColor")


def file_in(page, path, folder="codevision"):
    return page.evaluate(READ_JS, f"{folder}/{path}".lstrip("/"))


def wait_finished_line(page):
    page.get_by_text(FINISHED_LINE).wait_for(state="visible", timeout=WAIT_MS)


def saved(settings, request_id):
    """Everything a refused press could have changed on the server."""
    state = flow.get_state(settings, request_id)
    return state.step, state.write_state, state.revision, chat(settings, request_id)


def assert_written(page, settings, request_id, folder="codevision"):
    page.get_by_text(WRITTEN_BANNER).first.wait_for(timeout=WAIT_MS)
    allow(page).wait_for(state="hidden", timeout=WAIT_MS)
    state = flow.get_state(settings, request_id)
    assert (state.step, state.write_state) == ("b_written", "written")
    assert "not sheet.get" in file_in(page, CREATE, folder)
    assert ".xlsx" in file_in(page, MODIFY, folder)


def test_g50_2_and_3_after_the_build_the_screen_says_what_to_press_and_allow_writes(
    settings, built, open_request
):
    page = open_request(built)
    wait_finished_line(page)

    assert not page.get_by_text(WRITING_LINE).is_visible()
    assert allow(page).get_attribute("data-variant") == "filled"
    filled = colour(allow(page))
    assert ready_button(page).is_enabled() and colour(ready_button(page)) != filled
    bar = page.locator("#da-build-chat-status").locator("xpath=..").get_by_role("button")
    assert bar.first.inner_text() == NAME

    allow(page).click()

    assert_written(page, settings, built)
    page.mouse.move(0, 0)  # Ready for handoff now stands under the mouse, in its hover colour
    page.wait_for_timeout(300)
    assert colour(ready_button(page)) == filled
    assert counters(page) == [1, 0]


def test_g50_4_with_permission_nothing_extra_shows_and_nothing_asks(
    settings, ready, nothing_open, open_request
):
    request_id, _ = ready
    start(settings, request_id)
    page = open_request(request_id, "granted")
    page.locator("#da-ws-perm-ok").wait_for(state="visible", timeout=WAIT_MS)
    page.evaluate(RECORD_JS)
    wait_redraws(page, 1)
    assert not page.get_by_text(RUNNING_LINE).is_visible()

    finish(settings, request_id)

    assert_written(page, settings, request_id)
    assert not page.get_by_text(FINISHED_LINE).is_visible()
    frames = page.evaluate("() => window.__frames")
    assert len(frames) > 50 and all(frame == [False, False, True] for frame in frames)
    assert counters(page) == [0, 0]


def test_g50_9_a_write_that_came_back_not_connected_runs_after_the_button(
    settings, ready, open_request
):
    request_id, _ = ready
    start(settings, request_id)
    page = open_request(request_id, "granted")
    page.wait_for_function("() => !!window.daWorkspace")
    page.evaluate(  # Chrome takes the permission away just before the first write
        "() => { const real = window.daWorkspace.write;"
        " window.daWorkspace.write = (job) => { window.daWorkspace.write = real;"
        " window.__perm = 'prompt'; return real(job); }; }"
    )
    finish(settings, request_id)
    page.get_by_text("Your folder is not connected right now.").wait_for(timeout=WAIT_MS)
    assert file_in(page, CREATE) is None

    allow(page).wait_for(state="visible", timeout=WAIT_MS)  # the red line names it
    allow(page).click()

    assert_written(page, settings, request_id)


# --- G50-6 and G50-7: Block, a closed picker, and a folder the browser forgot ---


@pytest.mark.parametrize(("remembered", "answer"), [(True, "denied"), (False, "closed")])
def test_g50_6_block_or_a_closed_picker_says_what_to_do_and_a_second_press_writes(
    settings, built, open_request, remembered, answer
):
    before = saved(settings, built)
    page = open_request(built, remembered=remembered)
    wait_finished_line(page)
    page.evaluate("(a) => { window.__answer = a; window.__next = 'codevision'; }", answer)

    allow(page).click()

    page.get_by_text(BLOCKED_LINE).wait_for(timeout=WAIT_MS)
    assert allow(page).is_visible() and page.get_by_text(FINISHED_LINE).is_visible()
    assert saved(settings, built) == before and file_in(page, CREATE) is None

    page.evaluate("() => { window.__answer = 'granted'; }")
    allow(page).click()

    assert_written(page, settings, built)
    assert page.get_by_text(BLOCKED_LINE).count() == 0


def test_g50_7_a_forgotten_folder_is_picked_again_and_another_one_is_refused(
    settings, built, open_request
):
    before = saved(settings, built)
    page = open_request(built, remembered=False)
    wait_finished_line(page)
    page.evaluate("() => { window.__next = 'another'; }")

    allow(page).click()

    page.get_by_text(WRONG_FOLDER_LINE).wait_for(timeout=WAIT_MS)
    assert page.evaluate("() => window.daWorkspace.chip()")["name"] == ""  # not remembered
    assert saved(settings, built) == before and allow(page).is_visible()

    page.evaluate("() => { window.__next = 'codevision'; }")
    allow(page).click()

    assert_written(page, settings, built)
    assert page.evaluate("() => window.daWorkspace.chip()")["name"] == "codevision"


def test_g50_7_a_folder_without_a_name_counts_as_folder(settings, open_request):
    """collectFacts saves "folder" for it, so the comparison must do the same."""
    request_id, _ = ready_with_workspace(settings, good_folder("folder"))
    start(settings, request_id)
    finish(settings, request_id)
    page = open_request(request_id, remembered=False, folder="")
    wait_finished_line(page)

    allow(page).click()  # the stand-in picker gives the top folder, which has no name

    assert_written(page, settings, request_id, "")


# --- G50-8 and P4: the chat line, a check run and download mode ---


def draw(request_id):
    return all_text(cb.show_page(f"?request={request_id}", 0))


def test_g50_8_the_chat_line_of_a_build_and_of_a_check_run(settings):
    request_id, folder = written_request(settings)
    build_line = next(t for t in chat(settings, request_id, "assistant") if "tests passed in" in t)
    assert CHAT_SENTENCE in build_line and "Writing your code files" not in build_line

    folder.edit(MODIFY, "# my note\n" + folder.files[MODIFY])
    refine_flow.rescan(
        settings, request_id, facts_of(settings, request_id, folder),
        flow.get_revision(settings, request_id),
    )
    refine_actions.perform_refine(
        settings, "check_edits", request_id, lanes.get_refine_revision(settings, request_id),
        build_revision=flow.get_revision(settings, request_id),
    )
    assert flow.get_build_view(settings, request_id).polling
    assert NAME in draw(request_id) and RUNNING_LINE not in draw(request_id)
    finish(settings, request_id)

    check_line = [t for t in chat(settings, request_id, "assistant") if "tests passed in" in t][-1]
    assert "Nothing was written." in check_line and CHAT_SENTENCE not in check_line


def test_p4_download_mode_has_no_line_about_the_permission(settings):
    request_id = ready_to_build_id(settings)
    view = workspace_flow.use_fallback(settings, request_id, "unsupported", 0)
    facts = facts_of(settings, request_id, good_folder())
    workspace_flow.check_uploaded(settings, request_id, facts, view.revision)
    start(settings, request_id)

    assert RUNNING_LINE not in draw(request_id) and NAME not in draw(request_id)
    finish(settings, request_id)
    assert FINISHED_LINE not in draw(request_id) and "Download ZIP" in draw(request_id)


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
