"""Upgrade I A2 to A4: the architecture report buttons and the last-run line (plain layout code).

The same bar sits on the Project charter tab and on the Capability catalog, so each button id
carries `where`. The job's progress shows in the catalog's job panel (mode "arch")."""

import dash_mantine_components as dmc
from dash import html

ARCH_RUN_TYPE = "adm-arch-run"
ARCH_PDF_TYPE = "adm-arch-pdf"
ARCH_NOTE_TYPE = "adm-arch-note"
RUN_LABEL = "Run architecture report"
PDF_LABEL = "Download report (PDF)"


def arch_report_bar(where: str):
    """Two buttons and a line; the line is filled in by the callback when the page opens."""
    return html.Div(
        [
            dmc.Group(
                [
                    dmc.Button(
                        RUN_LABEL, id={"type": ARCH_RUN_TYPE, "where": where},
                        variant="default", size="xs",
                    ),
                    dmc.Button(
                        PDF_LABEL, id={"type": ARCH_PDF_TYPE, "where": where},
                        variant="subtle", size="xs",
                    ),
                ],
                gap="xs",
            ),
            dmc.Text("", id={"type": ARCH_NOTE_TYPE, "where": where}, size="xs", mt=4),
        ],
        style={"marginBottom": "8px"},
    )
