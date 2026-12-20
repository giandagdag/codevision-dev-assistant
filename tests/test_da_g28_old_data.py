"""Fix G28-10 (old data): a request at APPROACH_PROPOSED with a clash saved before G28 (a refine
state row written without the `criterion_change` marker) reads back and can start the change."""

import json

import pytest

from agents import da_approach_flow as flow
from agents import da_criterion_change as change
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_refine import read_refine_state
from pydantic_classes.da_refine_models import RefineState
from tests.da_approach_play import at_review, discovery_confirmed_id
from tests.test_da_g28_card import _clash_world

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _save_pre_g28_refine_row(settings, request_id):
    """Plain SQL: the state JSON of a G27 build, with no `criterion_change` key at all."""
    old = json.loads(RefineState(request_id=request_id).model_dump_json())
    old.pop("criterion_change", None)
    old.pop("revision", None)
    with open_db(settings.db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO da_refine_state (request_id, state, revision, updated_at)"
            " VALUES (?, ?, 1, '2026-12-01T09:00:00')",
            (request_id, json.dumps(old)),
        )


def test_g28_a_pre_g28_clash_request_reads_back_and_can_start_the_change(
    make_settings, monkeypatch
):
    settings = make_settings()
    request_id = discovery_confirmed_id(settings)
    at_review(settings, request_id)
    _clash_world(monkeypatch)
    _save_pre_g28_refine_row(settings, request_id)
    with open_db(settings.db_path) as conn:
        assert read_refine_state(conn, request_id).criterion_change is None

    view = flow.get_approach_view(settings, request_id)
    assert view.clash.criterion_id == "AC-2" and view.can_change_criterion

    asked = flow.ask_criterion_change(settings, request_id, view.revision)
    state = change.start_criterion_change(settings, request_id, asked.revision)
    assert state.criterion_change.criterion_id == "AC-2"
