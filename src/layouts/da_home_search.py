"""Home pieces for fix G29 (R-2, R-3, R-7): the search box, the Mine / Everyone switch, the result
card and the Everyone table with its Owner column and Assign owner.

The search and the switch are plain links and a plain GET form, so they need no callback: a press
of Enter loads Home again with `?q=...`, after web/da_search_check.js had the text checked. Only
Assign owner has a callback (one per row).
"""

import dash_mantine_components as dmc
from dash import dcc, html

from agents.da_request_search import HINT, RequestRow
from styles import da_styles
from web import da_web_components as parts

ASSIGN_SELECT = "da-assign-select"
ASSIGN_BUTTON = "da-assign-button"
ASSIGN_MESSAGE = "da-assign-message"


def search_box(text: str = "") -> html.Form:
    """A real form, so Enter sends it. A plain input: a Mantine input is not a form field."""
    return html.Form(
        [
            html.Label("Search", htmlFor="da-home-search", style={"fontWeight": 600}),
            dcc.Input(id="da-home-search", name="q", value=text, style={"margin": "0 8px"}),
            dmc.Text(HINT, size="xs", c=da_styles.MUTED),
            # Filled by web/da_search_check.js when the text cannot be searched (G40 C7).
            html.Div(id="da-home-search-problem", role="alert", style={"color": "red"}),
        ],
        method="get",
        action="",
        style={"marginBottom": "12px"},
    )


def view_switch(everyone: bool) -> dmc.Group:
    """Admins only: Mine / Everyone."""
    return dmc.Group(
        [
            dcc.Link(
                "Mine", href="?", id="da-home-mine",
                style={"fontWeight": 400 if everyone else 700},
            ),
            dcc.Link(
                "Everyone", href="?view=everyone", id="da-home-everyone",
                style={"fontWeight": 700 if everyone else 400},
            ),
        ],
        mb="sm",
    )


def result_card(card: RequestRow, notes: dict[str, str] | None = None) -> dmc.Paper:
    note = (notes or {}).get(card.request_id, "")
    return dmc.Paper(
        [
            dmc.Text(f"{card.request_id}: {card.title}", fw=700),
            dmc.Text(f"Owner: {card.owner_label}", size="sm"),
            dmc.Group(
                [
                    dmc.Text("Step:", size="sm", c=da_styles.MUTED),
                    parts.status_pill(card.status, note),
                    dmc.Text(f"Updated: {card.updated_at}", size="sm", c=da_styles.MUTED),
                ],
                gap="xs",
            ),
            dcc.Link(
                "Open" if card.mine else "Open read only",
                href=f"?request={card.request_id}",
                id="da-search-open",
            ),
        ],
        withBorder=True, radius="md", p="md", mb="md",
    )  # fmt: skip


def search_results(result, text: str, notes: dict[str, str] | None = None) -> list:
    """Under the search box: the card, the count line, the matching rows, or the not-found line."""
    if result is None:
        return []
    if result.card is not None:
        return [result_card(result.card, notes)]
    blocks = [dmc.Text(result.line, size="sm", c=da_styles.MUTED, mb="sm")]
    if result.rows:
        blocks.append(_table(result.rows, notes))
    return blocks


def _table(rows: list[RequestRow], notes: dict[str, str] | None = None) -> dmc.Table:
    notes = notes or {}
    head = dmc.TableThead(
        dmc.TableTr([dmc.TableTh(h) for h in ("Request", "Title", "Status")])
    )
    body = [
        dmc.TableTr(
            [
                dmc.TableTd(dcc.Link(r.request_id, href=f"?request={r.request_id}")),
                dmc.TableTd(r.title),
                dmc.TableTd(parts.status_pill(r.status, notes.get(r.request_id, ""))),
            ]
        )
        for r in rows
    ]
    return dmc.Table([head, dmc.TableTbody(body)])


def everyone_table(
    rows: list[RequestRow], accounts: list[tuple[str, str]], notes: dict[str, str] | None = None
):
    """Every request with its Owner. A row with no owner gets Assign owner (R-7)."""
    notes = notes or {}
    if not rows:
        return dmc.Text("No requests yet.", c=da_styles.MUTED, size="sm")
    head = dmc.TableThead(
        dmc.TableTr([dmc.TableTh(h) for h in ("Request", "Title", "Status", "Owner")])
    )
    body = [
        dmc.TableTr(
            [
                dmc.TableTd(dcc.Link(r.request_id, href=f"?request={r.request_id}")),
                dmc.TableTd(r.title),
                dmc.TableTd(parts.status_pill(r.status, notes.get(r.request_id, ""))),
                dmc.TableTd(_owner_cell(r, accounts)),
            ]
        )
        for r in rows
    ]
    return dmc.Table([head, dmc.TableTbody(body)], highlightOnHover=True)


def _owner_cell(row: RequestRow, accounts: list[tuple[str, str]]):
    if row.owner_label != "Owner unknown":  # blank, or an old ID no account has, is unknown
        return row.owner_label
    return dmc.Group(
        [dmc.Text(row.owner_label, size="sm"), *assign_controls(row.request_id, accounts)],
        gap="xs",
    )


def assign_controls(key: str, accounts: list[tuple[str, str]]) -> list:
    """The dropdown, button and message of Assign owner for one request (Everyone row, banner)."""
    return [
        dmc.Select(
            id={"type": ASSIGN_SELECT, "request": key},
            data=[{"value": lan, "label": label} for lan, label in accounts],
            placeholder="Active account",
            size="xs",
            w=200,
        ),
        dmc.Button("Assign owner", id={"type": ASSIGN_BUTTON, "request": key}, size="xs"),
        dmc.Text("", id={"type": ASSIGN_MESSAGE, "request": key}, size="xs", c="red"),
    ]
