"""G29-20: old-data pack rows (G12 R1) for sign-in: an old owner and an escalation."""

from dataclasses import replace

import pytest

from agents.da_inbox import inbox_rows
from agents.da_request_owner import may_change
from agents.da_understand_flow import create_understand_request
from tests.da_old_shapes import build_old_data_pack, open_escalation

pytestmark = pytest.mark.usefixtures("published_rulebook")

OLD_OWNER = "dev-home-01"  # a request saved before accounts existed


@pytest.fixture
def settings(make_settings):
    return make_settings(admin_ids=("ADM001",), developer_id=OLD_OWNER)


def test_a_request_owned_by_the_old_developer_id_belongs_to_that_person_only(settings):
    request_id = create_understand_request(settings, "limits report", OLD_OWNER).request.request_id

    assert may_change(settings, request_id, "DEV-HOME-01")  # case ignored (R-1)
    assert not may_change(settings, request_id, "OTHER1")


def test_an_open_escalation_to_a_senior_who_is_not_an_admin_shows_under_all_admins(settings):
    pack = build_old_data_pack(settings)
    open_escalation(settings, pack["plain_options"])

    rows = inbox_rows(replace(settings, developer_id="ADM001"), "ADM001", mine=False)

    assert pack["plain_options"] in [row.request_id for row in rows]
