"""Fix G36 C3: the AI joins a missing case with a criterion that is already in the full list.

One call with the Understand model, checked by plain code, retried once with the reason. It only
proposes: nothing is saved here (there is no database handle), the developer reads the text on the
card and presses Next.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from agents.da_cut_reply import CUT_NOTE, CUT_PROBLEM, Tries
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_problem_kinds import problem_kinds
from agents.da_rejected_reply_log import write_rejected_reply
from agents.da_reply_reader import read_json_object
from agents.da_rule_conflicts import values_in
from agents.da_understand_agent import MAX_ATTEMPTS, _retry_note, get_understand_client
from agents.da_understand_rules import criterion_text_problem
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from pydantic_classes.da_request_record_models import LIST_ITEM_LIMIT, AcceptanceCriterion
from pydantic_classes.da_rule_conflict_models import Gap

logger = get_logger(__name__)

PROMPT_FILE = Path(__file__).resolve().parents[1] / "data" / "da_merge_criteria_prompt.md"
STEP = "merge_criteria"  # the fake script step
MARKER = "You are the criteria helper of a developer assistant"  # the prompt's first words
NO_MATCH_MESSAGE = "None of the criteria fits a merge. Replace one, or choose Not needed."
FAILED_MESSAGE = (
    "The AI could not merge these. Edit the text yourself, or choose another answer."
)
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


@dataclass(frozen=True)
class MergeProposal:
    """What the card shows: the criterion, the text for the box, and a message ("" = it worked)."""

    criterion: str
    text: str
    message: str = ""


def criterion_text(item: AcceptanceCriterion) -> str:
    return f"Given {item.given}, when {item.when}, then {item.then}"


def failed_merge(criteria: Sequence[AcceptanceCriterion], pick: str = "") -> MergeProposal:
    """C3c: the box holds the picked criterion, or the first one, so he can edit it himself."""
    item = next((c for c in criteria if c.id == pick), criteria[0])
    return MergeProposal(item.id, criterion_text(item), FAILED_MESSAGE)


def propose_merge(
    settings: Settings,
    request_id: str,
    gap: Gap,
    criteria: Sequence[AcceptanceCriterion],
    pick: str = "",
    client: LLMClient | None = None,
) -> MergeProposal:
    """Ask the AI to join the gap with one of `criteria`: the one it finds best, or `pick`."""
    offered = [c for c in criteria if c.id == pick] or list(criteria)
    prompt = _build_prompt(gap, offered)
    try:
        client = client or get_understand_client(settings, STEP)
        sent = prompt
        tries = Tries(client, STEP, MAX_ATTEMPTS)
        while tries.again():
            attempt = tries.number
            reply = tries.complete(sent)
            data = read_json_object(reply.text) or {}
            no_match = data.get("no_match") is True
            problems = [] if no_match else _problems(data, gap, offered, criteria)
            if tries.accept(reply, not problems):
                if no_match:
                    return MergeProposal(pick, "", NO_MATCH_MESSAGE)
                return MergeProposal(data["criterion"], data["text"].strip())
            if tries.was_cut:
                problems = [CUT_PROBLEM]
            logger.warning("Merge reply %s was not usable: %s", attempt, problem_kinds(problems))
            write_rejected_reply(
                request_id, attempt, reply.provider, reply.model, problems, reply.text, step=STEP
            )
            sent = prompt + (CUT_NOTE if tries.was_cut else _retry_note(problems))
    except (ConfigError, LLMClientError):
        logger.warning("Merge: the AI call failed")
    return failed_merge(criteria, pick)


def _gap_text(gap: Gap) -> str:
    """The suggested criterion, or for a gap without one its case and question."""
    return gap.suggested_criterion.strip() or f"{gap.case}: {gap.question}"


def _build_prompt(gap: Gap, offered: Sequence[AcceptanceCriterion]) -> str:
    values = {
        "gap": _gap_text(gap),
        "criteria": "\n".join(f"{c.id}: {criterion_text(c)}" for c in offered),
        "limit": str(LIST_ITEM_LIMIT),
    }
    template = PROMPT_FILE.read_text(encoding="utf-8")
    # one pass, so request text that looks like a {{placeholder}} is never filled in
    return _PLACEHOLDER.sub(lambda match: values[match.group(1)], template)


def _problems(
    data: dict,
    gap: Gap,
    offered: Sequence[AcceptanceCriterion],
    criteria: Sequence[AcceptanceCriterion],
) -> list[str]:
    """C3a: why this reply cannot be shown, in words the AI can act on. Empty = it can."""
    chosen, text = data.get("criterion"), data.get("text")
    if not isinstance(chosen, str) or not isinstance(text, str):
        return ['Reply with one JSON object with "criterion" and "text", or {"no_match": true}.']
    old = next((c for c in offered if c.id == chosen), None)
    if old is None:
        known = ", ".join(c.id for c in offered)
        return [f'"{chosen}" is not one of the criteria. Use one of these: {known}.']
    problem = criterion_text_problem(criteria, text)
    problems = [problem] if problem else []
    lost = values_in(f"{_gap_text(gap)}\n{criterion_text(old)}") - values_in(text)
    if lost:
        problems.append(f"The text lost these values: {', '.join(sorted(lost))}. Keep them all.")
    return problems
