"""Fix G10 A1: does the request name a "how" (a format, a storage, a library, a technique)?

Plain code, no AI. The advisor (an AI call) runs only when this finds something, so a request that
names no "how" costs no call and gets no advice. Like a CL program testing a parameter before it
calls the heavy job. All word lists live here, in one place.
"""

import re
from dataclasses import dataclass

from agents.da_rule_conflicts import _named_libraries as named_libraries
from agents.da_rule_conflicts import texts_of
from pydantic_classes.da_request_record_models import RequestRecord

KIND_FORMAT = "format"
KIND_STORAGE = "storage"
KIND_TECHNIQUE = "technique"
KIND_LIBRARY = "library"

FORMAT_WORDS = (
    "markdown", "md", "json", "csv", "xml", "yaml", "excel", "xlsx", "pdf", "html", "txt",
)  # fmt: skip
STORAGE_WORDS = ("sqlite", "pickle", "flat file", "in memory")
TECHNIQUE_WORDS = (
    "regex", "recursion", "threads", "polling", "hard-coded", "hard coded", "hardcoded",
    "global variable",
)  # fmt: skip
WORD_LISTS = {
    KIND_FORMAT: FORMAT_WORDS,
    KIND_STORAGE: STORAGE_WORDS,
    KIND_TECHNIQUE: TECHNIQUE_WORDS,
}


@dataclass(frozen=True)
class HowMatch:
    word: str  # lower case, as in the list (a library keeps its name)
    kind: str
    place: str  # SUMMARY, AC-n or DD-n


def _has_word(text: str, word: str) -> bool:
    # Whole words only, so "md" does not match "command" and "csv" does not match "csvs".
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def how_matches(record: RequestRecord) -> list[HowMatch]:
    """Every "how" the request names, with where. An empty list means: no advisor call."""
    found: list[HowMatch] = []
    for place, text in texts_of(record).items():
        lower = text.lower()
        for kind, words in WORD_LISTS.items():
            found += [HowMatch(w, kind, place) for w in words if _has_word(lower, w)]
        found += [HowMatch(name, KIND_LIBRARY, place) for name in sorted(named_libraries(text))]
    return found
