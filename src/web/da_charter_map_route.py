"""Upgrade I (M2): serves the uploaded architecture map as an SVG file for the charter page iframe.

Not in the home-only web server: CodeVision's app calls register_charter_map_route(app.server)
at work. The CSP keeps the map's own script working but blocks any network call or nested page."""

from flask import Flask, Response, abort

from configs.da_config import load_settings
from db_table_functions.db_tbl_da_rulebook import get_version

MAP_ROUTE = "/da/charter/map/<int:version>.svg"
# "sandbox allow-scripts" matters for Open full screen: the map opened as its own page would
# otherwise run on the app's origin and could read its cookies. The iframe is sandboxed too.
CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
    "sandbox allow-scripts"
)


def map_url(version: int) -> str:
    return f"/da/charter/map/{version}.svg"


def register_charter_map_route(server: Flask) -> None:
    @server.route(MAP_ROUTE)
    def charter_map(version: int):
        found = get_version(load_settings().db_path, version)
        svg = found.rulebook.charter.arch_map if found else ""
        if not svg:
            abort(404)
        response = Response(svg.encode("utf-8"), mimetype="image/svg+xml")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = CSP
        return response
