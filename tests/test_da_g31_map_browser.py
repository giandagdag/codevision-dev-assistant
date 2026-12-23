"""G31 T9 (G31-1, G31-4): the hover card and the "Show agent links" switch in a real browser at
1366 px. Pictures go to logs/admin-screens/g31. Made-up Harbour Loans agents only. Skipped, not
failed, when Playwright or its browser is missing."""

import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from agents import da_agent_yaml
from agents.da_agent_links_store import make_links, save_links
from agents.da_agent_state import read_agent_files
from agents.da_code_graph import build_graph, save_graph
from callbacks.screen_callbacks import da_capability_map_callbacks as map_cb
from layouts.da_capability_map_view import AGENT_LEGEND, AGENTS_LABEL, MAP_PATH
from tests.da_admin_live import expect
from tests.da_browser import wait_for_map_ready, wait_for_tap_hook, wait_page_ready
from tests.da_g31_demo import DEMO, DEMO_SRC, ENTRIES
from tests.test_da_capability_map_browser import BOXES_JS, close_page, overlap
from tests.test_da_g31_map import CATALOG
from web import da_home_web_server as server_module

OUT = Path(__file__).resolve().parents[1] / "logs" / "admin-screens" / "g31"
CY = "document.getElementById('da-map-graph')._cyreg.cy"
SWITCHES = "#da-map-picture .mantine-Switch-root"


@pytest.fixture
def live(make_settings, seed_rulebook, monkeypatch, tmp_path):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: ENTRIES)
    policy = seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "capabilities": CATALOG})
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))
    paths = [p.relative_to(DEMO_SRC).as_posix() for p in DEMO_SRC.rglob("*.py")]
    save_graph(build_graph(DEMO_SRC, paths).graph, tmp_path)
    save_links(make_links(read_agent_files(DEMO, policy), policy), tmp_path)
    monkeypatch.setattr(map_cb, "active_policy", lambda: policy)
    settings = make_settings()
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}{MAP_PATH}"
    server.shutdown()


def wait_agent_lines(page, count: int) -> None:
    page.wait_for_function(
        "(n) => { const el = document.getElementById('da-map-graph');"
        " const c = el && el._cyreg && el._cyreg.cy;"
        " return !!c && c.edges('.agent').length === n; }", arg=count, timeout=20000)


def emit(page, bubble: str, event: str) -> None:
    """The braces matter: without them the script gives back cytoscape itself, and Playwright then
    copies that whole object (over 20 seconds, and sometimes it never ends)."""
    page.evaluate(f"() => {{ {CY}.getElementById('{bubble}').emit('{event}'); }}")


def check_no_overlap(page, name: str) -> None:
    page.wait_for_timeout(800)  # the layout settles
    nodes = page.evaluate(BOXES_JS)["nodes"]
    for a in nodes:
        for b in nodes:
            if a["id"] != b["id"]:
                assert not overlap(a["label"], b["bubble"]), (name, a["id"], b["id"])
                assert not overlap(a["label"], b["label"]), (name, a["id"], b["id"])
    boxes = [b.bounding_box() for b in page.locator(SWITCHES).all() if b.is_visible()]
    boxes = [{"x1": b["x"], "x2": b["x"] + b["width"], "y1": b["y"], "y2": b["y"] + b["height"]}
             for b in boxes]  # fmt: skip
    assert len(boxes) == 4  # the three switches of before and the new one
    assert all(b["x2"] <= 1366 for b in boxes)
    assert not any(overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    page.screenshot(path=str(OUT / f"{name}.png"))


def test_t9_hover_and_the_switch_at_1366(make_live_page, live):
    OUT.mkdir(parents=True, exist_ok=True)
    page = make_live_page(live)
    try:
        check_map(page)
    finally:
        close_page(page)


def check_map(page) -> None:
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.set_viewport_size({"width": 1366, "height": 768})
    page.reload()
    wait_page_ready(page, "#da-map-graph")
    wait_for_map_ready(page, min_nodes=2)
    wait_for_tap_hook(page)
    wait_agent_lines(page, 0)

    page.get_by_text(AGENTS_LABEL, exact=True).click()
    wait_agent_lines(page, 1)
    expect(page.locator("#da-map-legend")).to_contain_text(AGENT_LEGEND)
    check_no_overlap(page, "map-on")

    card = page.locator("#da-map-hover")
    emit(page, "Lookups", "mouseover")
    expect(card).to_contain_text("2 programs")

    # focus and open: level 2, then the step file. The line must follow each move: cytoscape cannot
    # move the ends of a line it already has, so a line needs an id of its own ends
    emit(page, "Lookups", "tap")
    page.get_by_text("Open", exact=True).first.click()
    step = "harbour_steps.rate.step_lookup"
    page.wait_for_function(
        f"() => {CY}.getElementById('{step}').nonempty()", timeout=20000)
    wait_agent_lines(page, 1)
    emit(page, step, "tap")
    page.wait_for_function(
        f"() => {CY}.getElementById('{step}.run').nonempty()", timeout=20000)
    wait_agent_lines(page, 1)

    page.get_by_text(AGENTS_LABEL, exact=True).click()  # off: an opened module keeps its line
    expect(page.locator("#da-map-agents")).not_to_be_checked()
    page.wait_for_timeout(500)
    wait_agent_lines(page, 1)
    emit(page, step, "mouseover")
    expect(card).to_contain_text("Read by: RATE_CHECK, field rate")
    check_no_overlap(page, "map-module")

    assert errors == []
