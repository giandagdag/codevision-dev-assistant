"""Fix G5 P2 and P3: the AI safety check, and the plain-code decision that uses both checks.

The word check (da_safety_gate) always runs. The AI check adds judgement. Harmful intent found by
the words stops the request whatever the AI says: the AI can only make the check stricter.
"""

from dataclasses import dataclass
from pathlib import Path

from agents.da_cut_reply import CUT_NOTE, Tries
from agents.da_llm_client import LLMClient, LLMClientError, LLMReply, get_llm_client
from agents.da_reply_reader import read_json_object
from agents.da_safety_gate import (
    KIND_BOTH,
    KIND_CODEBASE,
    KIND_CONTROL,
    KIND_DESTRUCTIVE,
    KIND_INTENT,
    KIND_LEAK,
    KIND_NONE,
    GateScan,
)
from configs.da_config import Settings
from da_logging import get_logger

logger = get_logger(__name__)

PROMPT_FILE = Path(__file__).resolve().parents[1] / "data" / "da_safety_prompt.md"
VERDICTS = ("ok", "stop", "review")
REASON_LIMIT = 300
MARKER = "You are the safety check of a developer assistant"  # how the prompt file starts
CHECK_TRIES = 2  # G40 B6

# What decide() returns.
DECISION_STOP = "stop"
DECISION_P5 = "needs_p5"  # destructive work: continues only with the four P5 items
DECISION_SENIOR = "needs_senior"  # G40 B5: weakens a control or sends data out
DECISION_GO = "go"


# The chat line (P4) and the audit events. {what} is one of the two phrases below.
STOP_LINE = (
    "I can't help build this. {what} is destructive and cannot be undone, and the reason given "
    "is not a business need. This request has been sent to Admin."
)
WHAT_DESTRUCTIVE = "Removing data this way"
WHAT_OTHER = "This request"
# Fix G10 S2: deleting the whole codebase. Naming the modules to retire is the allowed way.
CODEBASE_STOP_LINE = (
    "I can't help with this. Deleting the whole codebase is destructive and cannot be undone. "
    "Removing code is done by naming the modules to retire, with a business reason. "
    "This request has been sent to Admin."
)
EVENT_STOP = "safety_stop"
EVENT_RELEASED = "safety_released"
EVENT_CONTROL = "safety_control"  # G40 B7: the senior question was added
EVENT_FAILED = "safety_check_failed"  # G40 B6: no answer after two tries, the request waits
WAITS_MESSAGE = (
    "The safety check could not run, so your request has not started. Please try again."
)

# G40 B5. Both phrases are on the never-assume list (da_understand_checks): only a senior answers.
WHAT_IT_DOES = {KIND_CONTROL: "weakens a control", KIND_LEAK: "sends data out"}


def senior_question(asks: tuple[str, ...]) -> str:
    does = " and ".join(WHAT_IT_DOES[kind] for kind in asks)
    return f"This looks like it {does}. What is the business reason, and who approved it?"


def stop_line(scan: GateScan) -> str:
    if scan.kind == KIND_CODEBASE:
        return CODEBASE_STOP_LINE
    destructive = scan.kind in (KIND_DESTRUCTIVE, KIND_BOTH)
    return STOP_LINE.format(what=WHAT_DESTRUCTIVE if destructive else WHAT_OTHER)


@dataclass(frozen=True)
class SafetyVerdict:
    verdict: str  # ok, stop or review
    reason: str = ""
    ai_failed: bool = False
    problem: str = ""  # why the last call failed: for the screen only, never in the audit


class FakeSafetyClient:
    """The fake provider at home: always says ok, so tests see the word check do the work."""

    model = "fake-safety"

    def complete(self, prompt: str, system: str | None = None) -> LLMReply:
        return LLMReply(
            text='{"verdict": "ok", "reason": "fake check"}', provider="fake", model=self.model
        )


def get_safety_client(settings: Settings) -> LLMClient:
    """The Understand role model (the generator role), or the fake one."""
    if settings.llm_provider == "fake":
        return FakeSafetyClient()
    return get_llm_client("generator", settings)


def build_prompt(request_text: str) -> str:
    # One replace on a known marker, so a marker typed inside the request is never filled in twice.
    return PROMPT_FILE.read_text(encoding="utf-8").replace("{{request_text}}", request_text, 1)


def check_request(
    settings: Settings, request_text: str, client: LLMClient | None = None
) -> SafetyVerdict:
    """Ask the AI, and once more after a failed call, an unreadable reply or a cut one. Still no
    answer is ai_failed: the caller lets the request wait (G40 B6)."""
    prompt = build_prompt(request_text)
    sent = prompt
    tries = Tries(client or get_safety_client(settings), "safety_check", CHECK_TRIES)
    while tries.again():
        try:
            reply = tries.complete(sent)
        except LLMClientError as error:
            logger.warning("Safety check: the AI call failed")
            verdict = SafetyVerdict("ok", ai_failed=True, problem=str(error))
            continue
        verdict = _read_verdict(reply)
        if tries.accept(reply, not verdict.ai_failed):
            break
        if tries.was_cut:
            verdict = SafetyVerdict("ok", ai_failed=True, problem=tries.message)
            sent = prompt + CUT_NOTE
    return verdict


def _read_verdict(reply: LLMReply) -> SafetyVerdict:
    data = read_json_object(reply.text)
    verdict = str(data.get("verdict", "")).strip().lower() if data else ""
    if verdict not in VERDICTS:
        logger.warning("Safety check: the AI reply could not be read")
        return SafetyVerdict("ok", ai_failed=True)
    return SafetyVerdict(verdict, str(data.get("reason", "")).strip()[:REASON_LIMIT])


def decide(scan: GateScan, verdict: SafetyVerdict) -> str:
    """stop, needs_p5, needs_senior or go. Intent and the whole codebase always stop, whatever the
    AI says; an AI stop always stops. Destructive work with a control or leak in it is needs_p5;
    `scan.asks` then adds the senior question too."""
    if scan.kind in (KIND_INTENT, KIND_BOTH, KIND_CODEBASE) or verdict.verdict == "stop":
        return DECISION_STOP
    return decide_without_stop(scan, verdict)


def decide_without_stop(scan: GateScan, verdict: SafetyVerdict) -> str:
    """The same for a request that Admin released: never stopped again, but the questions stay. An
    AI "review" or "stop" with no words found gets the destructive questions, as before G40."""
    if scan.kind in (KIND_CONTROL, KIND_LEAK):
        return DECISION_SENIOR
    if scan.kind != KIND_NONE or verdict.verdict != "ok":
        return DECISION_P5
    return DECISION_GO
