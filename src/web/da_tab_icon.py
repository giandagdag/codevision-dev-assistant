"""The icon on the browser tab (fix G47): `assets/brand/favicon.ico`, sent at `/favicon.ico`.

The address is open to people not signed in (`OPEN_PATHS`), so it sends this one file only and takes
no file name from the browser. Without a usable file the answer is empty.
"""

from hashlib import sha256

from dash import Dash
from flask import Response, g

from web.da_brand import tab_icon

ICON_PATH = "/favicon.ico"


def icon_line() -> str:
    """The line in the head of a page that names the icon; empty without a usable file. The hash
    gives a changed file a new address, because browsers keep tab icons for a long time."""
    data = tab_icon()
    if not data:
        return ""
    version = sha256(data).hexdigest()[:8]
    return f"<link rel='icon' type='image/x-icon' href='{ICON_PATH}?v={version}'>"


def add_tab_icon(app: Dash) -> None:
    """The route, and the icon line on every Dash page. Dash calls `interpolate_index` at each page
    load, so a new file shows without a restart."""
    dash_page = app.interpolate_index

    def page_with_icon(**parts):
        if line := icon_line():
            parts["favicon"] = line  # else Dash's own icon stays
        return dash_page(**parts)

    app.interpolate_index = page_with_icon

    @app.server.get(ICON_PATH)
    def tab_icon_file():
        # A late icon answer must not put an old session cookie back after a sign-out (as G40 T5).
        g.da_keep_cookie = True
        data = tab_icon()
        reply = Response(data, mimetype="image/x-icon") if data else Response(status=204)
        reply.headers["Cache-Control"] = "no-cache"  # the browser asks again, so a new file shows
        return reply
