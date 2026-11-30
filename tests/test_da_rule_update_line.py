"""Upgrade H step 5 (D7, H-21): the line on a request pinned to an older rulebook version."""

import dash_mantine_components as dmc

from agents.da_rule_update_line import rules_updated_line
from db_table_functions.db_tbl_da_requests import create_request
from db_table_functions.db_tbl_da_rulebook import get_active_version, save_new_version
from layouts.da_developer_assistant_page import add_rules_line
from tests.test_da_admin_page import all_text

ADMIN = "admin-0001"


def publish_v2(db_path):
    rulebook = get_active_version(db_path).rulebook
    rules = [r.model_copy(update={"why": "Changed."}) for r in rulebook.rules]
    save_new_version(db_path, rulebook.model_copy(update={"rules": rules}), 1, ADMIN, "Second")


def test_a_request_on_an_older_version_gets_the_line_h21(db_path, published_rulebook):
    old = create_request(db_path, "Old one", ADMIN)
    publish_v2(db_path)
    new = create_request(db_path, "New one", ADMIN)

    assert rules_updated_line(db_path, old.request_id) == (
        "Rules were updated to v2. This request stays on v1."
    )
    assert rules_updated_line(db_path, new.request_id) == ""  # pinned to the active version
    assert rules_updated_line(db_path, "CVDA-0000-0000") == ""


def test_the_line_sits_between_the_title_row_and_the_chat():
    page = [dmc.Text("title"), dmc.Text("chat grid")]

    add_rules_line(page, "Rules were updated to v2. This request stays on v1.")

    assert "Rules were updated" in all_text(page[1])  # index 1: after the title, before the chat
    assert all_text(page[2]) == all_text(dmc.Text("chat grid"))
    assert len(add_rules_line([dmc.Text("a"), dmc.Text("b")], "")) == 2  # no line, no change
