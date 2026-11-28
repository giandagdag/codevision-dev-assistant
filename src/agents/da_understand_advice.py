"""Fix G10 A6/A8: what the design advice means for the Understand screen. Plain code, no AI.

The flow (da_understand_flow) runs the advisor and saves its result on the session. This module only
reads that result: the lines that block Confirm and the buttons. Same shape as da_understand_rules.
"""

import hashlib

from agents.da_advisor_agent import COULD_NOT_RUN, AdvisorResult, run_advisor
from agents.da_advisor_checks import how_matches
from agents.da_advisor_rules import final_advice
from agents.da_llm_client import LLMClient
from agents.da_purpose import with_consumer
from agents.da_rule_conflicts import record_fingerprint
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
    fingerprint = advice_fingerprint(record)
    matches = how_matches(record)
    if not matches:
        return AdvisorResult(ran=True), fingerprint
    rulebook = get_rulebook_for_request(settings.db_path, session.request_id).rulebook
    result = run_advisor(settings, record, rulebook, matches, client)
    if result.ran:
        result = AdvisorResult(True, final_advice(result.advice, record, rulebook, matches))
    return result, fingerprint


def blocks(session: UnderstandSession, result: AdvisorResult | None) -> bool:
    """True when advice is open or the check failed, so the rule check waits (order A8)."""
    if result is not None:
        return not result.ran or bool(result.advice)
    return bool(gate_lines(session))


def advice_line(item: AdviceItem) -> str:
    """The A6 line, from constants: the AI's words fill only why and trade-off."""
    who = READERS.get(item.consumer, NO_READER)
    tag = RULE_TAG.format(rule=item.rule) if item.rule != "none" else AI_TAG
    return (
        f"You asked for {item.asked} ({item.about}). Since {who}, I suggest {item.suggest}: "
        f"{item.why.rstrip('. ')}. Trade-off: {item.trade_off.rstrip('. ')}. {tag}"
    )


def gate_lines(session: UnderstandSession) -> list[str]:
    """The lines that stop Confirm: each open advice, or the could-not-run line."""
    lines = [advice_line(item) for item in open_advice(session)]
    if check_failed(session):
        lines.append(COULD_NOT_RUN)
    return lines


def buttons(session: UnderstandSession) -> list[str]:
    """After a failure: try again or skip (advice never blocks a request for good). The
    Switch and Keep buttons for open advice come in the next step."""
    return [TRY_AGAIN_ADVICE, SKIP_ADVICE] if check_failed(session) else []
