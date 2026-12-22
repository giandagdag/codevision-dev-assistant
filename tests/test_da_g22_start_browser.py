"""G22-1 in a real browser: a request whose folder was linked and that went back to the folder step
shows exactly "Use /<folder>" (filled) and "Pick a different folder" (light), and no Dash error."""

from datetime import UTC, datetime

import pytest

from agents import da_workspace_flow as flow
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_workspace import read_workspace_state, save_workspace_state
from tests.da_workspace_play import good_folder, pick, ready_to_build_id
from tests.test_da_g9_inbox_browser import WAIT_MS, serve, settings  # noqa: F401
from tests.test_da_g17_workspace_buttons import _open

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _back_at_start_with_a_linked_folder(settings):  # noqa: F811
    request_id = ready_to_build_id(settings)
    view, _ = pick(settings, request_id, good_folder())
    with open_db(settings.db_path) as conn:
        state = read_workspace_state(conn, request_id)
        back = state.model_copy(update={"step": "start", "last_check": None})
        save_workspace_state(conn, back, view.revision, datetime.now(UTC))
    assert flow.get_workspace_view(settings, request_id).step == "start"
    return request_id


def test_g22_1_linked_start_in_the_browser(_chromium, settings, serve):  # noqa: F811
    request_id = _back_at_start_with_a_linked_folder(settings)
    context, page = _open(_chromium, f"{serve()}/?request={request_id}", "practice")
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    try:
        use = page.get_by_role("button", name="Use /practice", exact=True)
        use.wait_for(timeout=WAIT_MS)
        pick_other = page.get_by_role("button", name="Pick a different folder", exact=True)
        assert use.get_attribute("data-variant") == "filled"
        assert pick_other.get_attribute("data-variant") == "light"
        assert page.get_by_role("button", name="Choose workspace folder").count() == 0
        assert [e for e in errors if "ReferenceError" in e or "nonexistent" in e] == []
    finally:
        context.close()
