"""Fix G5 R1 and G33: one reader for AI replies that should hold a JSON object.

Models wrap the JSON in words, plain reasoning, code fences or a <think> block. reply_candidates
lists the texts worth trying, pick_json takes the first that parses and passes the caller's shape
check, and read_json_object is the forgiving reader (last object first) for the small AI helpers.
"""

import json
import re

from pydantic import ValidationError

from agents.da_understand_agent import _FENCED_REPLY, strip_think_block
from da_logging import get_logger

logger = get_logger(__name__)

_THINK_ANYWHERE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

# Returned by pick_json when no candidate parses (a cut-off or text-only reply).
NOT_JSON = object()


def reply_candidates(text: str) -> list[str]:
    """The texts to try as the reply's JSON, best first, duplicates dropped: the whole reply, the
    reply after a leading think block, then the complete top-level objects, last to first."""
    return [candidate for candidate, _ in _tagged_candidates(text)]


def pick_json(text: str, check=None, step: str = "", request_id: str = ""):
    """The data of the first candidate that parses and for which check(data) does not raise
    ValidationError. When none passes, the data to report on: the last object if it parsed,
    else the first candidate that parsed (the caller then says "wrong shape"), else NOT_JSON."""
    text = text or ""
    first_parsed = NOT_JSON
    last_object = NOT_JSON
    for candidate, is_object in _tagged_candidates(text):
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if first_parsed is NOT_JSON:
            first_parsed = data
        if is_object and last_object is NOT_JSON:
            last_object = data  # objects come last to first, so this is the last one
        if check is not None:
            try:
                check(data)
            except ValidationError:
                continue
        if is_object:
            # Counts the characters, never the words, so no reply text reaches the log.
            logger.info(
                "%s: request %s: read the JSON after %d characters of other text",
                step,
                request_id,
                len(text) - len(candidate),
            )
        return data
    return last_object if last_object is not NOT_JSON else first_parsed


def read_json_object(text: str) -> dict | None:
    """The last JSON object in the text, or None. Never raises."""
    cleaned = strip_think_block(_THINK_ANYWHERE.sub("", text or ""))
    for candidate in reply_candidates(cleaned):
        data = _parse(candidate)
        if isinstance(data, dict):
            return data
    # Safety net: the G5 scan from the first brace to the last, so nothing that parsed before
    # G33 stops parsing (an unbalanced brace in front of the real object, an object in a list).
    start = cleaned.find("{")
    while start != -1:
        end = _balanced_end(cleaned, start)
        if end is not None:
            data = _parse(cleaned[start:end])
            if isinstance(data, dict):
                return data
        start = cleaned.find("{", start + 1)
    return None


def _parse(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _tagged_candidates(text: str) -> list[tuple[str, bool]]:
    """(candidate, came_from_the_object_scan) pairs in order, duplicates dropped."""
    text = text or ""
    found = [(_unfenced(text), False), (_unfenced(strip_think_block(text)), False)]
    found += [(obj, True) for obj in reversed(_top_level_objects(text))]
    seen: set[str] = set()
    unique = []
    for candidate, is_object in found:
        if candidate not in seen:
            seen.add(candidate)
            unique.append((candidate, is_object))
    return unique


def _unfenced(text: str) -> str:
    text = text.strip()
    fenced = _FENCED_REPLY.match(text)
    return fenced.group(1) if fenced else text


def _top_level_objects(text: str) -> list[str]:
    """The balanced {...} slices that parse as an object and sit outside any other object, left
    to right. A balanced slice that is not an object is jumped over; an unbalanced brace (a
    cut-off reply) ends the scan."""
    objects = []
    start = text.find("{")
    while start != -1:
        end = _balanced_end(text, start)
        if end is None:
            break
        if isinstance(_parse(text[start:end]), dict):
            objects.append(text[start:end])
        start = text.find("{", end)
    return objects


def _balanced_end(text: str, start: int) -> int | None:
    """Index just after the brace that closes the one at start (braces in strings are skipped)."""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return None
