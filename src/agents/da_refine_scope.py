"""G24 V3: at the Refine checkpoint only what the edit touches is asked about. Plain code, no AI.

The rule check reads the whole new record, so it can also report old conflicts and gaps on criteria
the developer never changed. This module keeps the ones that belong to the change: a changed
criterion (or a changed summary line), and any item that names one.
"""

import re

from agents.da_rule_conflicts import SUMMARY, _stems, texts_of
from agents.da_understand_rules import rule_note_lines
from pydantic_classes.da_refine_models import RecordDiff
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict

SUMMARY_FIELDS = ("title", "objective", "expected_behaviour", "functional_flow")
SHARED_WORDS = 2  # a gap and a changed text share this many word stems: the gap is about it
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")


def changed_places(diff: RecordDiff) -> set[str]:
    """The ids of the changed or added criteria, plus SUMMARY when a summary line changed."""
    found = {item.id for item in diff.criteria if item.change != "removed"}
    if any(item.field in SUMMARY_FIELDS for item in diff.fields):
        found.add(SUMMARY)
    return found


def keep_changed_conflicts(
    conflicts: list[RuleConflict], places: set[str]
) -> list[RuleConflict]:
    """A conflict stays when its place changed, or its `why` names a changed criterion."""
    return [
        c
        for c in conflicts
        if c.criterion in places or places & set(re.findall(r"AC-\d+", c.why))
    ]


def _changed_text(record: RequestRecord, places: set[str]) -> str:
    texts = texts_of(record)
    return "\n".join(texts[p] for p in places if p in texts)


def _long(text: str) -> set[str]:
    """Word stems of 4+ letters: "the", "is" and "it" would make every gap look related."""
    return {w for w in _stems(text) if len(w) >= 4}


def keep_changed_gaps(gaps: list[Gap], record: RequestRecord, places: set[str]) -> list[Gap]:
    """A gap stays when it shares a number, or two word stems, with the changed text."""
    changed = _changed_text(record, places)
    numbers, stems = set(_NUMBER.findall(changed)), _long(changed)
    kept = []
    for gap in gaps:
        text = f"{gap.case} {gap.question} {gap.suggested_criterion}"
        if set(_NUMBER.findall(text)) & numbers or len(_long(text) & stems) >= SHARED_WORDS:
            kept.append(gap)
    return kept


def merged_notes(
    record: RequestRecord, places: set[str], conflicts: list[RuleConflict]
) -> list[str]:
    """G24 V2 and S2: the notes of the changed places are replaced by the new check's notes; the
    notes of unchanged places stay, so nothing is written twice."""
    kept = [n for n in record.rule_notes if n.split(":", 1)[0] not in places]
    return kept + rule_note_lines(conflicts)
