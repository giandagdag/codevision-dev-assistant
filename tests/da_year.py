"""Test helper: the year the app puts into a new request ID (CVDA-<year>-0001).

Fix G51: some tests had 2026 typed in, and broke on 1 January 2027. The app takes the year from the
clock in Singapore time (`_next_request_id`), so a test must do the same."""

from datetime import datetime

from db_table_functions.db_tbl_da_requests import SINGAPORE_TIME


def request_year() -> int:
    return datetime.now(SINGAPORE_TIME).year
