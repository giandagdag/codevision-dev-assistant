"""G13 P7-1: a gap answered in plain words becomes one criterion, or "Not needed".

Like a clerk reading a free-text note on a form: if it already reads Given/when/then it is used
as it is; otherwise one AI call turns it into one criterion, or says the answer wants no check.
An unreadable or failed reply never refuses the answer: it is kept as a "Not needed" reason.
"""

from agents.da_cut_reply import ask_whole
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_prompt_fill import INFORMATION_RULE, information
from agents.da_reply_reader import read_json_object
from agents.da_understand_agent import get_understand_client
from agents.da_understand_rules import criterion_parts, is_given_when_then
from configs.da_config import ConfigError, Settings
from da_logging import get_logger

logger = get_logger(__name__)

STEP = "gap_answer"  # the fake script step (not in the script: an empty reply, kept as a reason)
UNREADABLE_LINE = (
    "I could not turn one of your own answers into a criterion, so I kept it as a Not needed "
    "reason."
)
PROMPT = (
    "You are the wording helper of a developer assistant. A developer answered a question about a "
    "missing case in plain words. If the answer wants a check or a result, reply with JSON "
    '{"criterion": "Given ..., when ..., then ..."} with ONE exact result. If the answer says no '
    'check or no change is wanted, reply {"not_needed": true}.\n\n'
    f"{INFORMATION_RULE}\n\n"
)


def plain_gap_answer(
    settings: Settings, gap_case: str, question: str, text: str, client: LLMClient | None = None
) -> tuple[str, str]:
    """("criterion", the Given/when/then text), ("not_needed", ""), or ("unreadable", "")."""
    if is_given_when_then(text):
        return "criterion", text
    told = f"Case: {gap_case}\nQuestion: {question}\nAnswer: {text}"
    prompt = PROMPT + information("answer", told)
    try:
        client = client or get_understand_client(settings, STEP)
        reply = ask_whole(client, prompt, STEP, lambda text: _read(text)[0] != "unreadable")
    except (ConfigError, LLMClientError):
        logger.warning("Gap answer: the AI call failed")
        return "unreadable", ""
    answer = _read(reply.text)
    if answer[0] == "unreadable":
        logger.warning("Gap answer: the AI reply could not be read")
    return answer


def _read(text: str) -> tuple[str, str]:
    data = read_json_object(text) or {}
    criterion = data.get("criterion")
    # Fix G36: a part that is empty or too long counts as unreadable, so Finish never refuses it
    if isinstance(criterion, str) and criterion_parts(criterion):
        return "criterion", criterion.strip()
    return ("not_needed", "") if data.get("not_needed") is True else ("unreadable", "")
