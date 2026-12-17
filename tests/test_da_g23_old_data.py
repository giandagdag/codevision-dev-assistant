"""Fix G23 'Saved data from older versions': the two old-data lines of the spec.
1. A request already past Understand is not re-checked: it still opens (G9 U9 unchanged).
2. A revision proposal with one criterion (all G22 and older wrote) still opens and confirms."""

import pytest

from agents import da_refine_lanes as lanes
from agents import da_understand_flow as flow
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_discover_play import confirmed_id
from tests.da_refine_play import lane_reply, rev, written_request
from tests.da_stub_client import StubClient

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_a_confirmed_request_is_not_re_checked_and_still_opens(make_settings):
    settings = make_settings()
    request_id = confirmed_id(settings)

    view = flow.get_understand_view(settings, request_id)

    assert view is not None and view.open_questions == 0


def test_a_one_criterion_proposal_opens_and_confirms(make_settings):
    settings = make_settings()
    request_id, _ = written_request(settings)
    lanes.suggest(settings, request_id, "Reject it", rev(settings, request_id),
                  StubClient(lane_reply("requirement")))
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    one = {"criteria_ops": [{"op": "change", "id": "AC-1", "then": "a new result shows"}]}

    state = lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient(one))
    assert state.step == "req_checkpoint"
    assert isinstance(state.pending_record, RequestRecord)

    lanes.confirm_revision(settings, request_id, rev(settings, request_id))  # fake provider
