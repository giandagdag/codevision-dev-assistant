"""Fix G10 Part 3 (R1 to R3, R5): suggest a new design advice rule when the AI keeps giving the same
no-rule advice. Plain code, no AI call, read-only.

It counts the `advice_given` audit events of the last 30 days for advice with `rule: none`, grouped
by (asked, suggest, output_consumer). A key that reaches the Admin thresholds becomes one card in
the review queue. AS400 picture: a nightly job that counts the same message in the job log and
tells the operator "this one keeps coming, make it a rule".
"""

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from agents.da_admin_audit import read_admin_events
from agents.da_advisor_rules import NO_RULE, covers_key
from db_table_functions.da_db import open_db, to_db_time
from db_table_functions.db_tbl_da_audit import ensure_audit_table
from db_table_functions.db_tbl_da_metrics import event_rows
from db_table_functions.db_tbl_da_refine import read_all_records
from db_table_functions.db_tbl_da_understand import ensure_understand_tables, read_session
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rulebook_models import Rulebook

WINDOW_DAYS = 30
TEXT_MAX = 200  # why and trade-off on the card (R3)
KEEP_REASONS_SHOWN = 3
DISMISS_DAYS = 90  # R4: a dismissed key makes no card for this long
GIVEN, SWITCHED, KEPT = "advice_given", "advice_switched", "advice_kept"
DISMISSED = "advice_suggestion_dismissed"
SUGGESTION_TITLE = "Suggested design advice rule"
# Only these readers can be written into a rule's `when` (the fixed form of Step 6).
RULE_CONSUMERS = ("ai_search", "program", "person", "mixed")
_KEEP_REASON = re.compile(r"^AV-\d+: kept (?P<asked>.+?) for \S+, suggested (?P<suggest>.+?) "
                          r"\(no rule\), reason: (?P<reason>.*)$")  # fmt: skip


@dataclass(frozen=True)
class AdviceSuggestion:
    """One card: the drafted rule and how developers reacted."""

    asked: str
    suggest: str
    consumer: str
    given: int
    requests: int
    switched: int
    kept: int
    when: str
    why: str = ""
    trade_off: str = ""
    keep_reasons: tuple[str, ...] = ()

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.asked, self.suggest, self.consumer)

    @property
    def text(self) -> str:  # what the card search looks at
        return f"{self.asked} {self.suggest} {self.consumer} {self.why} {self.trade_off}"


def drafted_when(asked: str, consumer: str) -> str:
    """The fixed readable form that plain code backs (Step 6)."""
    return f"output read by {consumer.replace('_', ' ')} and {asked} is asked"


def advice_key(details: dict) -> tuple[str, str, str]:
    return tuple(str(details.get(name, "")).strip().lower()  # type: ignore[return-value]
                 for name in ("asked", "suggest", "output_consumer"))  # fmt: skip


def _item_key(item) -> tuple[str, str, str]:
    return advice_key(
        {"asked": item.asked, "suggest": item.suggest, "output_consumer": item.consumer}
    )


@dataclass
class _Count:
    given: int = 0
    switched: int = 0
    kept: int = 0
    requests: list[str] = field(default_factory=list)  # in the order the advice was given

    def add_request(self, request_id: str) -> None:
        if request_id in self.requests:
            self.requests.remove(request_id)  # the newest request goes last
        self.requests.append(request_id)


def count_keys(rows) -> dict[tuple[str, str, str], _Count]:
    """R1: the three advice events of no-rule advice, counted per key."""
    counts: dict[tuple[str, str, str], _Count] = {}
    for row in rows:
        details = json.loads(row["details"])
        if str(details.get("rule", NO_RULE)).lower() != NO_RULE:
            continue
        count = counts.setdefault(advice_key(details), _Count())
        if row["event_type"] == GIVEN:
            count.given += 1
            count.add_request(row["request_id"])
        elif row["event_type"] == SWITCHED:
            count.switched += 1
        elif row["event_type"] == KEPT:
            count.kept += 1
    return counts


def _record_of(conn, request_id: str) -> RequestRecord | None:
    """The working record while Understand is open, else the last confirmed one."""
    session = read_session(conn, request_id)
    if session is not None:
        return session.record
    records = read_all_records(conn, request_id)
    return records[-1] if records else None


def _words(text: str) -> str:
    return " ".join(text.split())[:TEXT_MAX]


def _from_records(conn, key: tuple[str, str, str], request_ids: list[str]):
    """R3: why and trade-off of the newest advice of this key, and the latest 3 keep reasons."""
    why = trade_off = ""
    reasons: list[str] = []
    for request_id in reversed(request_ids):  # newest request first
        record = _record_of(conn, request_id)
        if record is None:
            continue
        if not why:
            items = [i for i in record.advice_items if _item_key(i) == key]
            if items:
                why, trade_off = _words(items[-1].why), _words(items[-1].trade_off)
        for line in reversed(record.advice_notes):
            found = _KEEP_REASON.match(line)
            if found and (found["asked"].lower(), found["suggest"].lower()) == key[:2]:
                reasons.append(_words(found["reason"]))
    return why, trade_off, tuple(reasons[:KEEP_REASONS_SHOWN])


def dismissed_keys(now: datetime, directory: Path | None = None) -> set:
    """Keys dismissed in the last 90 days. A damaged entry is skipped, never a crash."""
    since = now - timedelta(days=DISMISS_DAYS)
    keys = set()
    for event in read_admin_events(directory):
        if event.get("kind") != DISMISSED:
            continue
        try:
            at = datetime.fromisoformat(event["at"]).astimezone(UTC)  # a naive time is local
            if at >= since:
                keys.add(tuple(json.loads(event["text"])["key"]))
        except (KeyError, ValueError, TypeError):
            continue
    return keys


def suggested_rules(
    db_path: Path, rulebook: Rulebook, now: datetime | None = None, directory: Path | None = None
) -> list[AdviceSuggestion]:
    """R2 and R5: one card per key that reached the thresholds and has no rule yet, most given
    first. Counted again each time the queue opens. `directory` holds the Admin audit file."""
    now = now or datetime.now(UTC)
    since = to_db_time(now - timedelta(days=WINDOW_DAYS))
    hidden = dismissed_keys(now, directory)
    policy = rulebook.policy
    with open_db(db_path) as conn:
        ensure_audit_table(conn)
        ensure_understand_tables(conn)
        counts = count_keys(event_rows(conn, (GIVEN, SWITCHED, KEPT), since))
        cards = []
        for key, count in counts.items():
            asked, suggest, consumer = key
            if consumer not in RULE_CONSUMERS or not asked or not suggest or key in hidden:
                continue
            if count.given < policy.advice_suggest_times:
                continue
            if len(count.requests) < policy.advice_suggest_requests:
                continue
            if any(covers_key(rule, asked, suggest, consumer) for rule in rulebook.design_advice):
                continue
            why, trade_off, reasons = _from_records(conn, key, count.requests)
            cards.append(
                AdviceSuggestion(
                    asked, suggest, consumer, count.given, len(count.requests), count.switched,
                    count.kept, drafted_when(asked, consumer), why, trade_off, reasons,
                )
            )  # fmt: skip
    return sorted(cards, key=lambda c: (-c.given, c.key))
