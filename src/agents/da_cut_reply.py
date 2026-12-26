"""Fix G40 Part D: an AI answer that was cut off at its length limit is never used as a whole one.

`Tries` counts the tries of one question. Every caller that asks again after a bad reply uses it:

    tries = Tries(client, step, attempts, code=True)
    sent = prompt
    while tries.again():
        reply = tries.complete(sent)
        value, problems = check(reply.text)
        if tries.accept(reply, value is not None and not problems):
            return value
        sent = prompt + (CUT_NOTE if tries.was_cut else retry note)
    if tries.was_cut: the call ends as cut, with tries.message

A cut reply is asked again once, with twice the length limit when one is set. Two cut replies end
the question, so there are never more calls than the caller's setting (a setting of 1 becomes 2
for a cut reply). `ask_whole` is the same for the callers that ask only once.
"""

import copy
import re
from collections.abc import Callable
from dataclasses import replace

from agents.da_llm_client import ContextTooLargeError, LLMClient, LLMClientError, LLMReply
from agents.da_scorecard_space import note_unusable
from da_logging import get_logger

logger = get_logger(__name__)

CUT_NOTE = "\n\nYour last answer was cut off. Send the complete answer and nothing else."
CUT_PROBLEM = "The reply was cut off at the length limit."
MAX_CUTS = 2
# The steps of a build: there "plan smaller files" is a way out.
BUILD_STEPS = ("build_", "tester_review")


class CutReplyError(LLMClientError):
    """The answer was cut off on every try. The message says which setting to raise."""


def longer(client: LLMClient) -> LLMClient:
    """A copy of the client with twice the length limit. The client itself when it has none."""
    limit = getattr(client, "_max_tokens", None)
    if not isinstance(limit, int):
        return client
    bigger = copy.copy(client)
    bigger._max_tokens = limit * 2
    return bigger


def json_is_whole(text: str) -> bool:
    """False when a bracket, a text or the model's thinking is still open at the end, or when words
    come after the last bracket (thinking without a tag). The forgiving reader can find a small
    complete object inside half a reply, so parsing alone does not prove a whole one."""
    text = re.split("</think>", text, flags=re.IGNORECASE)[-1]
    if "<think>" in text.lower() or not text.rstrip().rstrip("`").rstrip().endswith(("}", "]")):
        return False
    starts = [place for place in (text.find("{"), text.find("[")) if place != -1]
    depth, in_string, escaped = 0, False, False
    for char in text[min(starts) :] if starts else "":
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth = max(depth - 1, 0)
    return bool(starts) and depth == 0 and not in_string


class Tries:
    """The tries of one question to the AI (see the top of this file). `code=True` for a reply that
    is code or plain text: cut, it is never used, also when it happens to be valid Python."""

    def __init__(self, client: LLMClient, step: str, attempts: int, code: bool = False):
        self.client, self.step, self.attempts, self.code = client, step, attempts, code
        self.number = 0  # calls so far
        self.cuts = 0
        self.was_cut = False  # the last reply was cut and is not used
        self._last: LLMReply | None = None
        self._refused = False  # the server did not accept the doubled limit

    def again(self) -> bool:
        """True when one more call is allowed; it is then counted."""
        allowed = max(self.attempts, MAX_CUTS) if self.was_cut else self.attempts
        if self.cuts >= MAX_CUTS or self.number >= allowed:
            return False
        self.number += 1
        return True

    def complete(self, prompt: str) -> LLMReply:
        try:
            self._last = self.client.complete(prompt)
        except ContextTooLargeError:
            if not self.was_cut:
                raise
            # The prompt fitted a moment ago, so it is the doubled limit that the server refuses.
            self._refused = True
            self._last = replace(self._last, text="", cut=True)
        return self._last

    def accept(self, reply: LLMReply, usable: bool) -> bool:
        """True when the reply may be used. `usable` = it passed the caller's own checks."""
        cut = getattr(reply, "cut", False)  # small test clients have no such field
        if cut:
            self._log(reply)
            usable = usable and not self.code and json_is_whole(reply.text)
        self.was_cut = cut and not usable
        if self.was_cut:
            self.cuts += 1
            self.client = longer(self.client)
        elif not usable:
            note_unusable()  # counted only during a scorecard run (G41 C2)
        return usable

    def _log(self, reply: LLMReply) -> None:
        usage = reply.usage or {}
        logger.warning(
            "AI reply cut off: step=%s model=%s length_limit=%s prompt_tokens=%s "
            "completion_tokens=%s",
            self.step,
            reply.model,
            getattr(self.client, "length_limit", None),
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )

    @property
    def message(self) -> str:
        building = self.step.startswith(BUILD_STEPS)
        if self._refused:
            return (
                "The AI's answer was cut off at its length limit, and the AI server does not "
                "accept a longer one." + (" Plan smaller files." if building else "")
            )
        default = "DA_ONPREM_MAX_TOKENS_BUILD" if building else "DA_ONPREM_MAX_TOKENS"
        setting = getattr(self.client, "limit_setting", default)
        twice = ", twice" if self.cuts >= MAX_CUTS else ""
        files = ", or plan smaller files" if building else ""
        return f"The AI's answer was cut off at its length limit{twice}. Raise {setting}{files}."


def ask_whole(
    client: LLMClient, prompt: str, step: str, usable: Callable[[str], bool]
) -> LLMReply:
    """One question that is asked once, and once more only when the reply was cut. `usable` = the
    caller's own check of the text. Cut again: CutReplyError, which counts as a failed call."""
    tries = Tries(client, step, 1)
    sent = prompt
    while tries.again():
        reply = tries.complete(sent)
        tries.accept(reply, usable(reply.text))
        if not tries.was_cut:
            return reply  # good or bad, the caller reads it as before
        sent = prompt + CUT_NOTE
    raise CutReplyError(tries.message)
