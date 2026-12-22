"""Fix G10 step 12: counting no-rule advice and the "Suggested design advice rule" card
(R1 to R3, R5, G10-13). Made-up audit rows; no AI."""

from datetime import UTC, datetime, timedelta

import pytest

from agents.da_admin_review import ReviewFilter, bulk_plan, filter_advice
from agents.da_advice_suggestions import SUGGESTION_TITLE, drafted_when, suggested_rules
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import ensure_audit_table, insert_audit_event
from db_table_functions.db_tbl_da_requests import create_request
from db_table_functions.db_tbl_da_rulebook import get_active_version
from db_table_functions.db_tbl_da_understand import (
    ensure_understand_tables,
    insert_confirmed_record,
)
from layouts.da_admin_catalog_tab import review_items
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rulebook_models import AdviceRule, Policy

pytestmark = pytest.mark.usefixtures("published_rulebook")

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
CSV_TO_JSON = {"about": "AC-1", "rule": "none", "asked": "csv", "suggest": "json",
               "output_consumer": "program"}  # fmt: skip


def _requests(db_path, count: int) -> list[str]:
    return [create_request(db_path, f"Change {n}", "dev-0001", now=NOW).request_id
            for n in range(count)]  # fmt: skip


def _events(db_path, request_ids, event, times=1, days_ago=1, **details):
    with open_db(db_path) as conn:
        ensure_audit_table(conn)
        for request_id in request_ids:
            for _ in range(times):
                insert_audit_event(conn, request_id, "system", event, CSV_TO_JSON | details,
                                   NOW - timedelta(days=days_ago))  # fmt: skip


def _rulebook(db_path):
    return get_active_version(db_path).rulebook


def test_g10_13_five_times_in_three_requests_makes_one_card(db_path):
    first, second, third = _requests(db_path, 3)
    _events(db_path, [first], "advice_given", times=3)
    _events(db_path, [second, third], "advice_given")
    _events(db_path, [first], "advice_switched")
    _events(db_path, [second, third], "advice_kept")

    cards = suggested_rules(db_path, _rulebook(db_path), NOW)

    assert len(cards) == 1
    card = cards[0]
    assert (card.asked, card.suggest, card.consumer) == ("csv", "json", "program")
    assert (card.given, card.requests, card.switched, card.kept) == (5, 3, 1, 2)
    assert card.when == "output read by program and csv is asked"


def test_g10_13_five_times_in_only_two_requests_makes_no_card(db_path):
    first, second = _requests(db_path, 2)
    _events(db_path, [first], "advice_given", times=3)
    _events(db_path, [second], "advice_given", times=2)

    assert suggested_rules(db_path, _rulebook(db_path), NOW) == []


def test_thresholds_come_from_the_policy_and_old_rulebooks_get_5_and_3(db_path):
    first, second = _requests(db_path, 2)
    _events(db_path, [first, second], "advice_given", times=1)
    book = _rulebook(db_path)
    assert (book.policy.advice_suggest_times, book.policy.advice_suggest_requests) == (5, 3)

    lowered = Policy.model_validate(book.policy.model_dump() | {
        "advice_suggest_times": 2, "advice_suggest_requests": 2})  # fmt: skip
    cards = suggested_rules(db_path, book.model_copy(update={"policy": lowered}), NOW)

    assert [c.given for c in cards] == [2]


def test_events_older_than_30_days_and_advice_with_a_rule_are_not_counted(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2, days_ago=31)
    _events(db_path, requests, "advice_given", times=2, rule="ADV-1")

    assert suggested_rules(db_path, _rulebook(db_path), NOW) == []


def test_the_key_is_lower_case_and_spaces_trimmed(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests[:2], "advice_given", times=2)
    _events(db_path, requests[2:], "advice_given", asked=" CSV ", suggest="JSON")

    assert [c.given for c in suggested_rules(db_path, _rulebook(db_path), NOW)] == [5]


def test_r5_a_key_that_breaks_an_existing_rule_makes_no_card(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2, asked="markdown")  # ADV-1 backs this

    assert suggested_rules(db_path, _rulebook(db_path), NOW) == []


def test_r5_csv_is_allowed_by_adv_1_so_the_g10_13_key_still_makes_a_card(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2)
    book = _rulebook(db_path)

    assert any(rule.rule_id == "ADV-1" for rule in book.design_advice)
    assert len(suggested_rules(db_path, book, NOW)) == 1


def test_a_hand_written_rule_for_the_same_key_hides_the_card(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2, asked="xml", suggest="html",
            output_consumer="person")  # fmt: skip
    rule = AdviceRule(rule_id="ADV-6", when="output read by person and xml is asked",
                      suggest="html", why="w", trade_off="t", source="admin")  # fmt: skip
    book = _rulebook(db_path)

    assert len(suggested_rules(db_path, book, NOW)) == 1
    with_rule = book.model_copy(update={"design_advice": [*book.design_advice, rule]})
    assert suggested_rules(db_path, with_rule, NOW) == []


def test_a_key_with_no_reader_makes_no_card(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2, output_consumer="")

    assert suggested_rules(db_path, _rulebook(db_path), NOW) == []


def test_r3_why_trade_off_and_latest_three_keep_reasons_come_from_the_records(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2)
    item = AdviceItem(about="AC-1", asked="csv", suggest="json", consumer="program",
                      why="W" * 300, trade_off="Bigger files.")  # fmt: skip
    with open_db(db_path) as conn:
        ensure_understand_tables(conn)
        for number, request_id in enumerate(requests):
            note = f"AV-1: kept csv for AC-1, suggested json (no rule), reason: reason {number}"
            record = RequestRecord(request_id=request_id, rulebook_version=1,
                                   advice_items=[item], advice_notes=[note])  # fmt: skip
            insert_confirmed_record(conn, record, "dev-0001", NOW)

    card = suggested_rules(db_path, _rulebook(db_path), NOW)[0]

    assert card.why == "W" * 200 and card.trade_off == "Bigger files."
    assert len(card.keep_reasons) == 3
    assert all(reason.startswith("reason ") for reason in card.keep_reasons)


def test_the_card_shows_in_the_queue_and_bulk_approve_skips_it(db_path):
    requests = _requests(db_path, 3)
    _events(db_path, requests, "advice_given", times=2)
    cards = suggested_rules(db_path, _rulebook(db_path), NOW)
    queue = {"rows": [], "advice_suggestions": cards}

    items, shown, total = review_items(queue, [], False, ReviewFilter(), [])

    assert (shown, total) == (1, 1)
    assert SUGGESTION_TITLE in str(items[0])
    # The card has no path, so no selection can reach it, and the bulk plan has nothing to approve.
    plan = bulk_plan([drafted_when("csv", "program")], [])
    assert (plan.pairs, plan.skipped) == ([], 0)
    assert filter_advice(cards, ReviewFilter(source=("ai",))) == []
    assert filter_advice(cards, ReviewFilter(search="nothing here")) == []
    assert filter_advice(cards, ReviewFilter(search="CSV")) == cards
