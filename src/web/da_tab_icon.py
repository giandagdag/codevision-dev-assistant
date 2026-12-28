"""The icon on the browser tab (fix G47): `assets/brand/favicon.ico`, sent at `/favicon.ico`.

The address is open to people not signed in (`OPEN_PATHS`), so it sends this one file only and takes
no file name from the browser. Without a usable file the answer is empty.
"""

from dash import Dash
from flask import Response, g

from web.da_brand import tab_icon

ICON_PATH = "/favicon.ico"


def add_tab_icon(app: Dash) -> None:
    @app.server.get(ICON_PATH)
    def tab_icon_file():
        # A late icon answer must not put an old session cookie back after a sign-out (as G40 T5).
        g.da_keep_cookie = True
        data = tab_icon()
        reply = Response(data, mimetype="image/x-icon") if data else Response(status=204)
        reply.headers["Cache-Control"] = "no-cache"  # the browser asks again, so a new file shows
        return reply
