"""G32 Part 2 helper: one fresh Python process that starts the app and opens pages like a browser.

Run by tests/test_da_g32_first_page.py, never by pytest itself. It must import nothing from Dash
before the app does: a library imported here first would hide the very bug it looks for (#205).

Argument: one page address. Settings come from the environment (never from .env). It signs in,
opens the address, fires every callback the browser fires on a page load, and prints one JSON
line: {"calls": [...], "late": [component libraries that were imported too late]}.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The real start (python src/web/da_home_web_server.py) leaves src/web on the path too, and #205
# only shows then: Dash found our da_part_boundary there by its bare name.
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "src" / "web")]


def main(address: str) -> None:
    from configs import da_config

    da_config.load_settings.__defaults__ = (None, None)  # never read the real .env

    from web.da_home_web_server import create_app

    app = create_app()

    from dash.development.base_component import ComponentRegistry

    at_start = set(ComponentRegistry.registry)
    client = app.server.test_client()
    _sign_in(client)
    calls = _open_page(client, address)
    late = sorted(set(ComponentRegistry.registry) - at_start)
    print(json.dumps({"calls": calls, "late": late}))


def _sign_in(client) -> None:
    page = client.get("/login").text
    token = re.search(r"name='token' value='([^']+)'", page).group(1)
    form = {"token": token, "lan_id": "ADM001", "password": "correct horse battery"}
    reply = client.post("/login", data=form)
    assert reply.status_code == 302, f"the test account could not sign in: {reply.status_code}"


def _open_page(client, address: str) -> list[dict]:
    """GET the page, its layout and its callbacks, then fire each first-load callback once."""
    from dash._utils import split_callback_id  # here, not at the top: the app must come first

    pathname, _, query = address.partition("?")
    calls = [{"page": address, "call": "page", "status": client.get(address).status_code}]
    layout = client.get("/_dash-layout").get_json()
    known = {}
    _collect(layout, known)
    where = {"pathname": pathname, "search": f"?{query}" if query else "", "hash": ""}
    for item in client.get("/_dash-dependencies").get_json():
        if item["clientside_function"] or item["prevent_initial_call"]:
            continue
        ids = [part["id"] for part in item["inputs"]]
        if any(i.startswith("{") for i in ids) or not any(i in known for i in ids):
            continue
        body = {
            "output": item["output"],
            "outputs": split_callback_id(item["output"]),
            "inputs": [_with_value(part, known, where) for part in item["inputs"]],
            "state": [_with_value(part, known, where) for part in item["state"]],
            "changedPropIds": [],  # on a page load nothing was clicked or changed yet
        }
        reply = client.post("/_dash-update-component", json=body)
        calls.append({"page": address, "call": item["output"], "status": reply.status_code,
                      "reply": reply.get_json(silent=True)})
    return calls


def _with_value(part: dict, known: dict, where: dict) -> dict:
    value = known.get(part["id"], {}).get(part["property"], where.get(part["property"]))
    return {**part, "value": value}


def _collect(node, known: dict) -> None:
    """Every component id in the layout with its properties."""
    if isinstance(node, list):
        for item in node:
            _collect(item, known)
    elif isinstance(node, dict):
        props = node.get("props")
        if isinstance(props, dict) and isinstance(props.get("id"), str):
            known[props["id"]] = props
        for value in node.values():
            _collect(value, known)


if __name__ == "__main__":
    main(sys.argv[1])
