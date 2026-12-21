"""Fix G10 step 13: Accept and Dismiss on the Suggested design advice rule card (R4, G10-14,
G10-15). Made-up audit rows; no AI."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from agents import da_advice_decisions as decisions
from agents.da_admin_audit import read_admin_events
from agents.da_admin_review import ReviewFilter
from agents.da_advice_suggestions import dismissed_keys, suggested_rules
from agents.da_advisor_checks import how_matches
from agents.da_advisor_rules import rule_backed_advice
from callbacks.screen_callbacks.da_admin_page_callbacks import run_queue_action
from configs.da_config import DEFAULT_DEVELOPER_ID
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import ensure_audit_table, insert_audit_event
from db_table_functions.db_tbl_da_requests import create_request
from db_table_functions.db_tbl_da_rulebook import get_active_version, list_versions
from layouts.da_admin_catalog_tab import review_items
from layouts.da_admin_queue_ids import Q_ADV_ACCEPT, Q_ADV_DISMISS, queue_button_id
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord

pytestmark = pytest.mark.usefixtures("published_rulebook")

KEY = ("csv", "json", "program")
UID = decisions.card_id(KEY)
EDITS = {"why": "Edited why.", "trade_off": "Bigger files."}  # the card has no record text


@pytest.fixture
def card_db(db_path, make_settings):
    """Five advice given in three requests (the G10-13 key) and the settings to act on it."""
    now = datetime.now(UTC)
    ids = [create_request(db_path, f"Change {n}", "dev-0001", now=now).request_id for n in range(3)]
    with open_db(db_path) as conn:
        ensure_audit_table(conn)
        for request_id, times in zip(ids, (3, 1, 1), strict=True):
            for _ in range(times):
                insert_audit_event(
                    conn, request_id, "system", "advice_given",
                    {"about": "AC-1", "rule": "none", "asked": "csv", "suggest": "json",
                     "output_consumer": "program"},
                    now - timedelta(days=1),
                )  # fmt: skip
    return make_settings(admin_ids=(DEFAULT_DEVELOPER_ID,))  # G29 S-2: queue actions are Admin's


def _cards(settings, directory):
    book = get_active_version(settings.db_path).rulebook
    return suggested_rules(settings.db_path, book, directory=directory)


def test_g10_14_accept_makes_adv_6_a_new_version_and_the_card_is_gone(
    card_db, tmp_path, seed_rulebook
):
    before = len(seed_rulebook.design_advice)
    assert before == 5  # the seed has ADV-1 to ADV-5
    result = decisions.accept_suggestion(card_db, KEY, EDITS, "admin-0001", 1, tmp_path)

    assert result.kind == "saved" and result.message == "ADV-6"
    active = get_active_version(card_db.db_path)
    rule = active.rulebook.design_advice[-1]
    assert (rule.rule_id, rule.source, rule.why) == ("ADV-6", "accepted suggestion", "Edited why.")
    assert rule.when == "output read by program and csv is asked"
    note = max(list_versions(card_db.db_path), key=lambda v: v.version_number).change_note
    assert "Accepted from suggestion (csv -> json, program, given 5 times)" in note
    assert _cards(card_db, tmp_path) == []
    event = read_admin_events(tmp_path)[-1]
    assert event["kind"] == "advice_rule_accepted"
    assert json.loads(event["text"])["edited"] == ["why", "trade_off"]  # names only, never the text
    assert "Edited why." not in event["text"]


def test_g10_14_the_next_request_gets_adv_6_advice_with_no_ai(card_db, tmp_path):
    decisions.accept_suggestion(card_db, KEY, EDITS, "admin-0001", 1, tmp_path)
    book = get_active_version(card_db.db_path).rulebook
    criterion = AcceptanceCriterion(
        id="AC-1", kind="success", given="A report exists", when="The tool runs",
        then="It writes the report as csv",
    )
    record = RequestRecord(request_id="CVDA-2026-0009", rulebook_version=2,
                           output_consumer="program", acceptance_criteria=[criterion])  # fmt: skip

    advice = rule_backed_advice(record, book, how_matches(record))

    assert [(a.rule, a.asked, a.suggest) for a in advice] == [("ADV-6", "csv", "json")]


def test_an_empty_why_is_named_and_a_card_that_is_gone_is_refused(card_db, tmp_path):
    empty = decisions.accept_suggestion(card_db, KEY, {}, "admin-0001", 1, tmp_path)
    ok = decisions.accept_suggestion(card_db, KEY, EDITS, "admin-0001", 1, tmp_path)
    again = decisions.accept_suggestion(card_db, KEY, EDITS, "admin-0001", 2, tmp_path)

    assert empty.problems == ["Fill in: trade_off, why."]
    assert ok.kind == "saved"
    assert again.kind == "problems" and again.problems == [decisions.GONE]


def test_g10_15_dismiss_hides_the_key_for_90_days_and_is_audited(card_db, tmp_path):
    assert len(_cards(card_db, tmp_path)) == 1

    assert decisions.dismiss_suggestion(card_db, KEY, "Not useful", "admin-0001", tmp_path)

    assert _cards(card_db, tmp_path) == []
    event = read_admin_events(tmp_path)[-1]
    assert event["kind"] == "advice_suggestion_dismissed"
    assert json.loads(event["text"]) == {"key": list(KEY), "reason": "Not useful"}
    book = get_active_version(card_db.db_path).rulebook
    day_89 = datetime.now(UTC) + timedelta(days=89)
    day_91 = datetime.now(UTC) + timedelta(days=91)
    assert KEY in dismissed_keys(day_89, tmp_path)
    assert KEY not in dismissed_keys(day_91, tmp_path)
    assert book.design_advice[-1].rule_id == "ADV-5"  # a dismissal changes no rule
    assert not decisions.dismiss_suggestion(card_db, KEY, "", "admin-0001", tmp_path)


def test_the_card_has_editable_fields_and_both_buttons(card_db, tmp_path):
    queue = {"rows": [], "advice_suggestions": _cards(card_db, tmp_path)}

    items, _, _ = review_items(queue, [], False, ReviewFilter(), [])
    text = str(items[0])

    assert queue_button_id(Q_ADV_ACCEPT, UID)["uid"] == UID
    for name in ("when", "suggest", "why", "trade_off", "reason"):
        assert f"{UID}|{name}" in text
    assert "'Accept'" in text and "'Dismiss'" in text


def test_clicking_accept_and_dismiss_in_the_queue(card_db, monkeypatch, tmp_path):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))
    action = {"action": Q_ADV_DISMISS, "uid": UID, "cap": "", "state": ""}

    shown = run_queue_action(card_db, action, {}, {f"{UID}|reason": "No"}, 1)

    assert "Dismissed" in str(shown)
    assert decisions.key_of(UID) == KEY
    assert read_admin_events(tmp_path)[-1]["kind"] == "advice_suggestion_dismissed"
    assert _cards(card_db, tmp_path) == []
    # a second click is answered, not a crash
    run_queue_action(card_db, {**action, "action": Q_ADV_ACCEPT}, {}, {}, 1)
    assert len(read_admin_events(tmp_path)) == 1  # nothing more was written
