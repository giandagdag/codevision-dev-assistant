"""Fix G40 C7 (issue #228, option A): the Home search text is checked before the search starts.

The rules stay in one place (agents/da_customer_data.py): da_search_check.js in the page asks this
address, and starts the search only when the answer is empty.
"""

from pathlib import Path

from flask import jsonify, request

from agents.da_customer_data import customer_data_problem

# "/_dash" in front: the sign-in guard and the session script treat it like any other call.
CHECK_PATH = "/_dash-da-search-check"
SCRIPT = Path(__file__).with_name("da_search_check.js").read_text(encoding="utf-8")


def add_search_check(app) -> None:
    with_script = "{%scripts%}\n<script>\n" + SCRIPT + "\n</script>"
    app.index_string = app.index_string.replace("{%scripts%}", with_script)

    @app.server.post(CHECK_PATH)
    def check_search_text():
        # In the body, never in the address: the web server writes each address to its log.
        text = request.get_json()["text"]
        return jsonify(problem=customer_data_problem(text) or "")
