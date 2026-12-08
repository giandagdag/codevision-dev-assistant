"""Fix G10 A6/A8: what the design advice means for the Understand screen. Plain code, no AI.

The flow (da_understand_flow) runs the advisor and saves its result on the session. This module only
reads that result: the lines that block Confirm and the buttons. Same shape as da_understand_rules.
"""

import hashlib
import re

from agents.da_advisor_agent import COULD_NOT_RUN, AdvisorResult, run_advisor
from agents.da_advisor_checks import how_matches
from agents.da_advisor_rules import final_advice
from agents.da_llm_client import LLMClient
from agents.da_purpose import with_consumer
from agents.da_rule_conflicts import record_fingerprint, texts_of
from configs.da_config import Settings
from db_table_functions.db_tbl_da_requests import get_rulebook_for_request
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_request_record_models import RequestRecord, UnderstandSession

TRY_AGAIN_ADVICE = "Try the design advice check again"
SKIP_ADVICE = "Skip the design advice check"
RULE_TAG = "(Rule {rule})"
AI_TAG = "(AI suggestion, no rule)"
# "Since <who reads it>" in the advice line, from the output_consumer value.
READERS = {
    "ai_search": "an AI search reads the output",
    "program": "another program reads the output",
    "person": "a person reads the output",
    "mixed": "more than one reader uses the output",
}
NO_READER = "of what the output is for"
SWITCH_PREFIX = "Switch to "  # then the suggestion
KEEP_PREFIX = "Keep "  # then what was asked; the box holds the reason
KEEP_MIN_CHARS = 10
KEEP_NEEDS_REASON = (
    f"Type the reason in the box first (at least {KEEP_MIN_CHARS} characters), then press Keep."
)
SWITCH_FAILED = "The wording could not be changed: Try Switch again, or keep your choice."
_KEPT_LINE = re.compile(r"^(AV-\d+): kept (.+?) for (\S+), suggested (.+?) \((ADV-\d+|no rule)\)")

def _has_word(text: str, word: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


PROMPT_HEAD = (
    "The developer was given design advice. These choices are made; do not argue with them:\n"
)


def advice_fingerprint(record: RequestRecord) -> str:
    """The checked text plus the reader: a new answer to the purpose question is new advice."""
    filled = with_consumer(record)
    joined = f"{record_fingerprint(filled)}\x00{filled.output_consumer}"
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def is_fresh(session: UnderstandSession) -> bool:
    """True when the advisor already read this exact text and reader (one call per round)."""
    return session.advice_state == "ok" and session.advice_for == advice_fingerprint(
        session.record
    )


def open_advice(session: UnderstandSession) -> list[AdviceItem]:
    return list(session.advice_open) if is_fresh(session) else []


def check_failed(session: UnderstandSession) -> bool:
    return session.advice_state == "failed" and session.advice_for == advice_fingerprint(
        session.record
    )


def check(
    settings: Settings, session: UnderstandSession, client: LLMClient | None
) -> tuple[AdvisorResult, str]:
    """One advisor round for the record as it is now, and the fingerprint of what it read.
    No "how" in the text: no AI call and no advice (A1). No database lock may be held."""
    record = with_consumer(session.record)
    return advise(settings, session.request_id, record, how_matches(record), client), (
        advice_fingerprint(record)
    )


def advise(
    settings: Settings, request_id: str, record: RequestRecord, matches: list, client
) -> AdvisorResult:
    """Run the advisor on these matches and keep the real advice. No matches: no call (A1)."""
    if not matches:
        return AdvisorResult(ran=True)
    rulebook = get_rulebook_for_request(settings.db_path, request_id).rulebook
    result = run_advisor(settings, record, rulebook, matches, client)
    if result.ran:
        final = final_advice(result.advice, record, rulebook, matches)
        result = AdvisorResult(True, without_kept(record, final))
    return result


def changed_matches(old: RequestRecord, new: RequestRecord) -> list:
    """A9: the "how" words found only in parts whose text changed from the old version."""
    before = texts_of(old)
    changed = {place for place, text in texts_of(new).items() if before.get(place) != text}
    return [m for m in how_matches(new) if m.place in changed]


def blocks(session: UnderstandSession, result: AdvisorResult | None) -> bool:
    """True when advice is open or the check failed, so the rule check waits (order A8)."""
    if result is not None:
        return not result.ran or bool(result.advice)
    return bool(gate_lines(session))


def groups(session: UnderstandSession) -> list[list[AdviceItem]]:
    """G13 A1: open advice, with items that have the same asked and suggest (ignoring case) in one
    group, in the order they first appear. Nothing stored is changed: old saved duplicates merge
    only when drawn, and each item is still applied to its own place."""
    found: dict[tuple[str, str], list[AdviceItem]] = {}
    for item in open_advice(session):
        found.setdefault((item.asked.lower(), item.suggest.lower()), []).append(item)
    return list(found.values())


def places_text(places: list[str]) -> str:
    """"SUMMARY", "SUMMARY and DD-1", "SUMMARY, DD-1 and AC-2"."""
    return places[0] if len(places) == 1 else f"{', '.join(places[:-1])} and {places[-1]}"


def advice_line(item: AdviceItem, group: list[AdviceItem] | None = None) -> str:
    """The A6 line, from constants: the AI's words fill only why and trade-off. A2: with no known
    reader there is no "Since" part."""
    about = places_text([i.about for i in group or [item]])
    who = READERS.get(item.consumer)
    since = f"Since {who}, I" if who else "I"
    tag = RULE_TAG.format(rule=item.rule) if item.rule != "none" else AI_TAG
    return (
        f"You asked for {item.asked} ({about}). {since} suggest {item.suggest}: "
        f"{item.why.rstrip('. ')}. Trade-off: {item.trade_off.rstrip('. ')}. {tag}"
    )


def group_by_key(session: UnderstandSession, key: str) -> list[AdviceItem]:
    """Every open item the popup question with this key stands for (empty when it is gone)."""
    return next((g for g in groups(session) if question_key(g[0]) == key), [])


def gate_lines(session: UnderstandSession) -> list[str]:
    """The lines that stop Confirm: each open advice, or the could-not-run line."""
    lines = [advice_line(g[0], g) for g in groups(session)]
    if check_failed(session):
        lines.append(COULD_NOT_RUN)
    return lines


def switch_buttons(session: UnderstandSession) -> list[str]:
    return [f"{SWITCH_PREFIX}{item.suggest}" for item in open_advice(session)]


def keep_buttons(session: UnderstandSession) -> list[str]:
    return [f"{KEEP_PREFIX}{item.asked}" for item in open_advice(session)]


def buttons(session: UnderstandSession) -> list[str]:
    """G13 Q3: Switch and Keep live in the question popup, so no chat buttons for open advice.
    After a failure: try again or skip (advice never blocks a request for good)."""
    return [TRY_AGAIN_ADVICE, SKIP_ADVICE] if check_failed(session) else []


def question_key(item: AdviceItem) -> str:
    return f"advice:{item.about}:{item.asked}"


def item_by_key(session: UnderstandSession, key: str) -> AdviceItem | None:
    """G13 Q1: the open advice a popup question stands for, found by its key."""
    return next((i for i in open_advice(session) if question_key(i) == key), None)


def item_for(session: UnderstandSession, option: str, prefix: str) -> AdviceItem | None:
    """The open advice a Switch or Keep button stands for (the first one when words repeat)."""
    word = option.removeprefix(prefix).lower()
    key = (lambda i: i.suggest) if prefix == SWITCH_PREFIX else (lambda i: i.asked)
    return next((i for i in open_advice(session) if key(i).lower() == word), None)


def note_line(record: RequestRecord, item: AdviceItem, how: str, reason: str = "") -> str:
    """The next AV-n line. The kept line holds the developer's reason (it stays on the record)."""
    rule = item.rule if item.rule != "none" else "no rule"
    number = len(record.advice_notes) + 1
    if how == "switched":
        return f"AV-{number}: switched {item.asked} to {item.suggest} for {item.about} ({rule})"
    return (
        f"AV-{number}: kept {item.asked} for {item.about}, suggested {item.suggest} ({rule}), "
        f"reason: {reason}"
    )


def kept_notes(record: RequestRecord) -> list[tuple[str, str, str, str, str]]:
    """(AV-n, asked, about, suggest, rule) for every kept choice."""
    found = (_KEPT_LINE.match(line) for line in record.advice_notes)
    return [m.groups() for m in found if m]


def without_kept(record: RequestRecord, items: list[AdviceItem]) -> list[AdviceItem]:
    """Advice the developer already kept is not given again for the same choice."""
    kept = {tuple(part.lower() for part in n[1:4]) for n in kept_notes(record)}
    return [i for i in items if (i.asked.lower(), i.about.lower(), i.suggest.lower()) not in kept]


def kept_by(cites: str, message: str, record: RequestRecord) -> str:
    """Step 9 (A7): the AV-n of a kept choice that a Tester finding is about ("" when none). The
    finding cites the rule of that advice, or names the kept word AND argues the choice: it names
    the suggested word too, or says "instead" or "rather than". "The markdown writer crashes" or
    "no markdown file is written" are real defects and stay as they are."""
    for number, asked, _about, suggest, rule in kept_notes(record):
        named = _has_word(message, asked)
        instead = rf"(instead of|rather than)\s+(the\s+)?{re.escape(asked)}\b"
        argues = _has_word(message, suggest) or re.search(instead, message, re.IGNORECASE)
        if (named and argues) or (rule != "no rule" and cites == rule):
            return number
    return ""


def prompt_lines(record: RequestRecord) -> str:
    """The AV-n lines for the Approach, Build and Tester prompts ("" when there are none)."""
    if not record.advice_notes:
        return ""
    return PROMPT_HEAD + "\n".join(f"- {line}" for line in record.advice_notes) + "\n"
