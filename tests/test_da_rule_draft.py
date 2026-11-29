from datetime import UTC, datetime

import pytest

from agents.da_admin_audit import read_admin_events
from agents.da_rule_draft import (
    CLOSED_DIR,
    DRAFT_NAME,
    STATE_DISCARDED,
    STATE_OPEN,
    DraftExistsError,
    discard_draft,
    draft_rulebook,
    has_open_draft,
    is_out_of_date,
    out_of_date_text,
    read_draft,
    set_report_state,
    write_draft,
)

ADMIN = "admin-0001"
WHEN = datetime(2026, 11, 29, 4, 30, tzinfo=UTC)


def make(db_path, rulebook, **more):
    return write_draft(db_path, rulebook, 1, "ui", "Change colour", ADMIN, now=WHEN, **more)


def test_write_then_read_round_trip(db_path, published_rulebook):
    rulebook = published_rulebook.rulebook
    draft = make(db_path, rulebook)

    again = read_draft(db_path)
    assert again == draft
    assert (again["base_version"], again["state"], again["report_id"]) == (1, STATE_OPEN, "")
    assert draft_rulebook(again) == rulebook
    assert has_open_draft(db_path)
    assert not list(db_path.parent.glob("*.new"))  # the temp file is gone


def test_a_second_draft_asks_and_replace_works(db_path, published_rulebook):
    first = make(db_path, published_rulebook.rulebook)

    with pytest.raises(DraftExistsError) as asked:
        make(db_path, published_rulebook.rulebook)
    # 04:30 UTC is 12:30 in Singapore
    assert str(asked.value) == f"Replace the draft by {ADMIN} from 29 Nov 2026 12:30?"
    assert read_draft(db_path)["draft_id"] == first["draft_id"]

    second = make(db_path, published_rulebook.rulebook, replace=True)
    assert second["draft_id"] != first["draft_id"]
    kept = db_path.parent / CLOSED_DIR / f"{first['draft_id']}.json"
    assert kept.exists()  # the replaced draft is kept, never deleted


def test_out_of_date_when_the_active_version_moves(db_path, published_rulebook):
    draft = make(db_path, published_rulebook.rulebook)

    assert not is_out_of_date(draft, 1)
    assert is_out_of_date(draft, 2)
    assert out_of_date_text(draft, 2) == (
        "v2 was published after this draft. Discard it and redo your change."
    )
    assert not is_out_of_date({}, 2)


def test_discard_keeps_the_file_and_audits(db_path, published_rulebook, tmp_path):
    draft = make(db_path, published_rulebook.rulebook)
    audit = tmp_path / "audit"

    assert discard_draft(db_path, ADMIN, audit_dir=audit)

    kept = read_draft(db_path)
    assert (kept["draft_id"], kept["state"]) == (draft["draft_id"], STATE_DISCARDED)
    assert (db_path.parent / DRAFT_NAME).exists()
    assert (db_path.parent / CLOSED_DIR / f"{draft['draft_id']}.json").exists()
    events = read_admin_events(audit)
    assert [e["kind"] for e in events] == ["rule_draft_discarded"]
    assert not has_open_draft(db_path)
    assert not discard_draft(db_path, ADMIN, audit_dir=audit)  # nothing open to discard
    make(db_path, published_rulebook.rulebook)  # a closed draft never asks


def test_a_damaged_file_reads_as_no_draft(db_path):
    (db_path.parent / DRAFT_NAME).write_text("{not json", encoding="utf-8")

    assert read_draft(db_path) == {}
    assert not has_open_draft(db_path)


def test_a_late_report_result_never_lands_on_a_replaced_draft(db_path, published_rulebook):
    first = make(db_path, published_rulebook.rulebook)
    second = make(db_path, published_rulebook.rulebook, replace=True)

    set_report_state(db_path, "ready", first["draft_id"], draft_id=first["draft_id"])

    assert read_draft(db_path).get("report_state") is None
    assert read_draft(db_path)["draft_id"] == second["draft_id"]
