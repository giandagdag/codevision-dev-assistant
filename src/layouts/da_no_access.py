"""The "no access" card (fix G29, W-7). Replaces the old one-line refusals on screen.

A Developer who opens the Admin console or the Inbox sees this. It names the address asked for and
offers a way back. No data of the page behind it is on the card.
"""

import dash_mantine_components as dmc
from dash import html

from styles import da_styles

NO_ACCESS_TITLE = "You don't have access to this page"
NO_ACCESS_TEXT = (
    "The Admin console and the Inbox are for Admins. If you need access, ask an Admin."
)
GO_HOME_LABEL = "Go to Home"


def no_access_card(address: str = "") -> html.Div:
    lines = [dmc.Text(NO_ACCESS_TITLE, fw=700, size="lg"), dmc.Text(NO_ACCESS_TEXT, size="sm")]
    if address:
        lines.append(dmc.Text(f"Address asked for: {address}", size="sm", c=da_styles.MUTED))
    lines.append(dmc.Anchor(dmc.Button(GO_HOME_LABEL), href="/", refresh=True))
    return html.Div(dmc.Stack(lines, gap="sm"), style=da_styles.PAGE)
