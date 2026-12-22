"""Upgrade I step 4 (M2, M3, M5, UI-1): the map route and the map card on the charter page."""

from types import SimpleNamespace

import pytest
from flask import Flask

from agents.da_admin_forms import RESULT_SAVED, save_from_form
from agents.da_arch_demo import DEMO_SVG
from agents.da_arch_map import check_svg
from layouts.da_admin_page import MAP_FRAME_ID, MAP_NONE_TEXT, MAP_OPEN_LABEL, charter_view
from tests.test_da_admin_page import all_text, walk
from tests.test_da_arch_map_save import upload
from tests.test_da_check_impact import ADMIN
from web import da_charter_map_route as route


def _with_map(db_path):
    form = upload(DEMO_SVG.encode("utf-8"))
    result = save_from_form(db_path, "charter", form, 1, ADMIN, "Add map")
    assert result.kind == RESULT_SAVED
    return result


@pytest.fixture
def client(db_path, published_rulebook, monkeypatch):
    monkeypatch.setattr(route, "load_settings", lambda: SimpleNamespace(db_path=db_path))
    server = Flask(__name__)
    route.register_charter_map_route(server)
    return server.test_client()


def test_route_serves_the_map_with_safe_headers(client, db_path):
    _with_map(db_path)

    response = client.get("/da/charter/map/2.svg")

    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("image/svg+xml")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Security-Policy"] == route.CSP
    # Open full screen shows the file as its own page: the CSP must sandbox it, without same-origin
    assert "sandbox allow-scripts" in route.CSP and "allow-same-origin" not in route.CSP
    assert response.data == DEMO_SVG.encode("utf-8")


def test_route_is_404_without_a_map_or_version(client):
    assert client.get("/da/charter/map/1.svg").status_code == 404
    assert client.get("/da/charter/map/99.svg").status_code == 404


def test_card_without_a_map_shows_the_no_map_text(published_rulebook):
    text = all_text(charter_view(published_rulebook))

    assert MAP_NONE_TEXT in text
    assert not [c for c in walk(charter_view(published_rulebook)) if type(c).__name__ == "Iframe"]


def test_card_with_a_map_is_a_sandbox_without_same_origin(db_path, published_rulebook):
    from db_table_functions.db_tbl_da_rulebook import get_active_version

    _with_map(db_path)
    view = charter_view(get_active_version(db_path))

    frame = next(c for c in walk(view) if type(c).__name__ == "Iframe")
    assert frame.id == MAP_FRAME_ID and frame.src == "/da/charter/map/2.svg"
    assert frame.sandbox == "allow-scripts"
    assert "allow-same-origin" not in frame.sandbox
    assert MAP_OPEN_LABEL in all_text(view)


def test_the_demo_svg_file_is_a_valid_map():
    from pathlib import Path

    path = Path(__file__).parent.parent / "src" / "data" / "da_arch_demo" / "harbour_loans.svg"

    assert check_svg(path.read_bytes(), path.name) == ""
