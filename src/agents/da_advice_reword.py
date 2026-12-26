"""Fix G10 A6: Switch. One AI call rewords the sentence the advice is about; plain code puts it in.

A failed or unreadable call is "could not run" (the advice stays open), never a silent change.
The fake provider's script gives no wording, so plain code swaps the asked word for the suggestion.
"""

import re
from pathlib import Path

from agents.da_cut_reply import ask_whole
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_rejected_reply_log import write_rejected_reply
from agents.da_reply_reader import read_json_object
from agents.da_rule_conflicts import SUMMARY
from agents.da_understand_agent import get_understand_client
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_approach_text import cut_text
from pydantic_classes.da_request_record_models import LIST_ITEM_LIMIT, RequestRecord

logger = get_logger(__name__)

PROMPT_FILE = Path(__file__).resolve().parents[1] / "data" / "da_advice_reword_prompt.md"
STEP = "advice_reword"  # the fake script step
MARKER = "You are the wording helper of a developer assistant"  # the prompt's first words


def field_text(record: RequestRecord, about: str) -> str:
    """The sentence Switch rewrites: the summary's behaviour, a criterion's "then" or a choice."""
    if about == SUMMARY:
        return record.expected_behaviour
    if about.startswith("DD-") and about[3:].isdigit() and 0 < int(about[3:]) <= len(
        record.decisions
    ):
        return record.decisions[int(about[3:]) - 1].choice
    return next((c.then for c in record.acceptance_criteria if c.id == about), "")


def _swap(text: str, item: AdviceItem) -> str:
    return re.sub(re.escape(item.asked), item.suggest, text, flags=re.IGNORECASE)


def _read_wording(text: str) -> str | None:
    """The wording ("" when the reply has none), or None when the reply cannot be read."""
    data = read_json_object(text)
    wording = data.get("wording", "") if data is not None else None
    return wording.strip() if isinstance(wording, str) else None


def new_wording(
    settings: Settings, record: RequestRecord, item: AdviceItem, client: LLMClient | None = None
) -> str:
    """The reworded sentence, or "" when the call failed or the sentence is gone."""
    text = field_text(record, item.about)
    if not text.strip():
        return ""
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    values = {"asked": item.asked, "suggest": item.suggest, "text": text}
    for name, value in values.items():  # the request text goes in last
        prompt = prompt.replace("{{" + name + "}}", value, 1)
    try:
        client = client or get_understand_client(settings, STEP)
        reply = ask_whole(client, prompt, STEP, lambda text: _read_wording(text) is not None)
    except (ConfigError, LLMClientError):
        logger.warning("Advice reword: the AI call failed")
        return ""
    wording = _read_wording(reply.text)
    if wording is None:
        logger.warning("Advice reword: the AI reply could not be read")
        write_rejected_reply(
            record.request_id, 1, reply.provider, reply.model, ["no wording"], reply.text,
            step=STEP,
        )  # fmt: skip
        return ""
    wording = wording or _swap(text, item)
    if wording == text and item.about.startswith("DD-"):
        # G25 A2: a decision is the developer's own words, so the advisor's phrase is often not in
        # it. Put the suggestion first and keep the old choice, so details such as "10 MB" stay.
        wording = cut_text(f"{item.suggest} (was: {text})", LIST_ITEM_LIMIT)
    return "" if wording == text else wording
