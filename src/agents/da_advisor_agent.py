"""Fix G10 A3: the advisor. One AI call that says whether a better "how" exists for the request.

The app decides: the reply is only a list of suggestions (step 6 keeps the real ones). A call that
fails or cannot be read is "could not run", never "no advice" (same shape as RuleCheckResult).
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from agents.da_advisor_checks import HowMatch
from agents.da_cut_reply import ask_whole
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_rejected_reply_log import write_rejected_reply
from agents.da_reply_reader import read_json_object
from agents.da_rule_conflicts import texts_of
from agents.da_understand_agent import get_understand_client
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from pydantic_classes.da_advice_models import ADVICE_LIMIT, AdviceItem
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rulebook_models import Rulebook

logger = get_logger(__name__)

PROMPT_FILE = Path(__file__).resolve().parents[1] / "data" / "da_advisor_prompt.md"
STEP = "advisor"  # the fake script step
MARKER = "You are the design advisor of a developer assistant"  # the prompt's first words
COULD_NOT_RUN = "The design advice check could not run: Try again or Skip"
ITEM_KEYS = ("about", "asked", "suggest", "why", "trade_off", "rule")
NO_CONSUMER = "(not known)"


@dataclass(frozen=True)
class AdvisorResult:
    ran: bool
    advice: list[AdviceItem] = field(default_factory=list)


def build_prompt(record: RequestRecord, rulebook: Rulebook, matches: list[HowMatch]) -> str:
    # Only the rule's ID and plain fields go in: no senior names live on an ADV rule.
    rules = [
        f"{r.rule_id}: when {r.when}; suggest {r.suggest}; why {r.why}; trade-off {r.trade_off}"
        for r in rulebook.design_advice
    ]
    values = {
        "consumer": record.output_consumer or NO_CONSUMER,
        "matches": "\n".join(f"- {m.word} ({m.kind}) in {m.place}" for m in matches) or "(none)",
        "advice_rules": "\n".join(rules) or "(none)",
        "libraries": "any installed package or the standard library",
        "out_of_scope": "\n".join(f"- {line}" for line in record.left_out) or "(none)",
    }
    request = "\n\n".join(f"[{place}]\n{text}" for place, text in texts_of(record).items())
    values["request"] = request
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    # One pass over the template, so a marker typed inside any value stays text.
    return re.sub(r"\{\{(\w+)\}\}", lambda found: values.get(found[1], found[0]), prompt)


def run_advisor(
    settings: Settings,
    record: RequestRecord,
    rulebook: Rulebook,
    matches: list[HowMatch],
    client: LLMClient | None = None,
) -> AdvisorResult:
    """The AI's advice, cut to size. Not yet filtered: keep_real_advice does that (step 6)."""
    try:
        client = client or get_understand_client(settings, STEP)
        prompt = build_prompt(record, rulebook, matches)
        reply = ask_whole(client, prompt, STEP, lambda text: _advice_list(text) is not None)
    except (ConfigError, LLMClientError):
        logger.warning("Advisor: the AI call failed")
        return AdvisorResult(ran=False)
    asked = _advice_list(reply.text)
    if asked is None:
        logger.warning("Advisor: the AI reply could not be read")
        write_rejected_reply(
            record.request_id, 1, reply.provider, reply.model, ["not an advice list"],
            reply.text, step=STEP,
        )  # fmt: skip
        return AdvisorResult(ran=False)
    items = [_item(i, record.output_consumer) for i in asked if isinstance(i, dict)]
    return AdvisorResult(ran=True, advice=[i for i in items if i][:ADVICE_LIMIT])


def _advice_list(text: str) -> list | None:
    asked = (read_json_object(text) or {}).get("advice")
    return asked if isinstance(asked, list) else None


def _item(item: dict, consumer: str) -> AdviceItem | None:
    values = {key: str(item.get(key, "")).strip() for key in ITEM_KEYS}
    if not (values["about"] and values["asked"] and values["suggest"]):
        return None
    values["rule"] = values["rule"] or "none"
    return AdviceItem(**values, consumer=consumer).cut()
