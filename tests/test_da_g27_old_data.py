"""Fix G27 old data: a Must fix saved before G27 on a rule now at FYI stays as saved."""

import pytest

from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_tester import read_reviews
from tests.da_old_shapes import old_must_fix_on_fyi_rule_request

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_g27_a_pre_g27_must_fix_on_a_fyi_rule_is_read_back_as_saved(make_settings):
    settings = make_settings()
    request_id = old_must_fix_on_fyi_rule_request(settings)
    with open_db(settings.db_path) as conn:
        saved = read_reviews(conn, request_id, 1)
    assert [(f.cites, f.severity) for f in saved[0].findings] == [("CV-PY-001", "must_fix")]
