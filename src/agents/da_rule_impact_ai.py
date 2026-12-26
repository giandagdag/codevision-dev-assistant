"""Rule impact report, AI check for a rule without a find pattern (Upgrade H, C3). An ESTIMATE.

A meaning search picks the most likely modules, then one AI call per module (the Tester model of
the draft) says yes, no or unsure. A call that fails or cannot be read is "Could not check", never
"no" (H-8). The AI's reason text is not kept: the report shows line numbers, never code (P5).
Code is only read here, never written (H-23).
"""

from collections.abc import Callable
from pathlib import Path

from agents.da_cut_reply import ask_whole
from agents.da_llm_client import LLMClient, LLMClientError
from agents.da_reply_reader import read_json_object
from agents.da_search_index import (
    IndexFormatError,
    SearchIndex,
    SearchNotConfiguredError,
    search_safely,
)
from agents.da_tester_agent import get_tester_client
from configs.da_config import ConfigError, Settings
from da_logging import get_logger
from pydantic_classes.da_discovery_models import SearchFilters

logger = get_logger(__name__)

AI_SHORTLIST = 25
MODULE_TEXT_LIMIT = 12000
STEP = "rule_impact"  # the fake script step name; tests pass their own client
PROMPT_FILE = Path(__file__).resolve().parents[1] / "data" / "da_rule_impact_prompt.md"
HOW_AI = "AI estimate"
COULD_NOT_CHECK = "Could not check"
NO_INDEX_NOTE = "The code index is not available, so the AI check did not run for this rule."
MAX_LINES = 50
_ANSWERS = ("yes", "no", "unsure")


def coverage_line(checked: int, total: int) -> str:
    return f"AI checked the {checked} most likely of {total} modules; the others were not checked."


def shortlist(index: SearchIndex, rule: dict, modules: dict[str, str]) -> list[str]:
    """The best AI_SHORTLIST module paths for the rule (meaning search on its title, why and bad
    example). Only modules the report has read; each module once, best match first."""
    query = " ".join(filter(None, (rule["title"], rule["why"], rule["bad_example"])))
    hits, _ = search_safely(
        index, query, "meaning", SearchFilters(), AI_SHORTLIST * 4
    )
    chosen: list[str] = []
    for hit in hits:
        if hit.source_path in modules and hit.source_path not in chosen:
            chosen.append(hit.source_path)
    return chosen[:AI_SHORTLIST]


def build_prompt(rule: dict, text: str) -> str:
    """Module text goes in last, so a marker typed inside the code stays plain text."""
    numbered = "\n".join(f"{n}: {line}" for n, line in enumerate(text.splitlines(), start=1))
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    for name in ("rule_id", "title", "why", "bad_example", "good_example"):
        prompt = prompt.replace("{{" + name + "}}", str(rule[name]), 1)
    return prompt.replace("{{module}}", numbered[:MODULE_TEXT_LIMIT], 1)


def read_answer(reply_text: str) -> dict | None:
    """{"breaks", "lines"} from the reply, or None when it cannot be read."""
    data = read_json_object(reply_text)
    if not data or data.get("breaks") not in _ANSWERS:
        return None
    lines = data.get("lines")
    numbers = [n for n in lines if isinstance(n, int) and n > 0] if isinstance(lines, list) else []
    return {"breaks": data["breaks"], "lines": sorted(set(numbers))[:MAX_LINES]}


def ai_check_rule(
    settings: Settings,
    rule: dict,
    modules: dict[str, str],
    index: SearchIndex,
    tester_model: str = "",
    client: LLMClient | None = None,
    progress: Callable[[int], None] | None = None,
    stop: Callable[[], bool] | None = None,
) -> dict:
    """One rule, many modules. Result: rule_id, how, total, checked, modules (yes and unsure),
    could_not_check (paths), note ("" or a reason the check did not run)."""
    result: dict = {
        "rule_id": rule["rule_id"], "how": HOW_AI, "total": len(modules), "checked": 0,
        "modules": [], "could_not_check": [], "note": "",
    }
    try:
        if index is None:
            raise SearchNotConfiguredError("no index")
        paths = shortlist(index, rule, modules)
        client = client or get_tester_client(settings, STEP, tester_model)
    except (
        SearchNotConfiguredError, IndexFormatError, ConfigError, LLMClientError, KeyError, OSError,
    ):
        logger.warning("Rule impact: the AI check could not start")
        result["note"] = NO_INDEX_NOTE
        return result
    for path in paths:
        if stop is not None and stop():
            break
        answer = _ask(client, rule, modules[path])
        result["checked"] += 1
        if answer is None:
            result["could_not_check"].append(path)
        elif answer["breaks"] != "no":
            result["modules"].append({"module": path, **answer})
        if progress is not None:
            progress(result["checked"])
    return result


def _ask(client: LLMClient, rule: dict, text: str) -> dict | None:
    try:
        reply = ask_whole(
            client, build_prompt(rule, text), STEP, lambda answer: read_answer(answer) is not None
        )
    except (LLMClientError, ConfigError, OSError):
        logger.warning("Rule impact: one AI call failed")
        return None
    return read_answer(reply.text)
