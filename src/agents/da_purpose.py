"""Fix G10 P1 and P3: who reads the output of a request. Plain code, no AI.

Markdown or JSON only makes sense once we know what reads the file (an AI search, another
program, a person). Like an RPG output file whose layout depends on the next job in the chain.
Word lists live here, in one place.
"""

import re

from pydantic_classes.da_request_record_models import OUTPUT_CONSUMERS, RequestRecord

OUTPUT_CONSUMER_FIELD = "output_consumer"

AI_SEARCH_WORDS = (
    "knowledge base", "ai search", "rag", "search index", "semantic search", "embeddings",
)  # fmt: skip
PROGRAM_WORDS = (
    "feed into", "feeds into", "load into", "loaded by", "loaded into", "another program",
    "downstream", "api", "consumed by", "import into",
)  # fmt: skip
PERSON_WORDS = (
    "for the user", "user to download", "download", "on screen", "on the screen",
    "for people to read", "printed",
)  # fmt: skip
CONSUMER_WORDS = {"ai_search": AI_SEARCH_WORDS, "program": PROGRAM_WORDS, "person": PERSON_WORDS}
# Words that say the request writes something out (a request that only checks says none of these).
OUTPUT_VERBS = ("create", "creates", "generate", "generates", "produce", "produces", "export",
                "exports", "write", "writes", "save", "saves")  # fmt: skip


# P2: the open decision. Button label -> field value (the "none" answer is for requests that
# produce no output, which are never asked).
PURPOSE_QUESTION = "Who or what reads the output of this request?"
PURPOSE_REASON = (
    "This decides the file's format, for example JSON for another program "
    "or markdown for a person."
)
FILE_WORDS = (
    "file", "files", "folder", "document", "documents", "format", "markdown", "json", "csv",
    "excel", "xlsx", "pdf", "txt", "report file",
)  # fmt: skip
PURPOSE_CHOICES = {
    "An AI search or the knowledge base": "ai_search",
    "Another program": "program",
    "A person reads it": "person",
    "More than one of these": "mixed",
}


def accepted_consumer(value: object) -> str:
    """The AI's proposal, kept only when it is one of the five values (P3)."""
    text = str(value).strip().lower() if isinstance(value, str) else ""
    return text if text in OUTPUT_CONSUMERS else ""


def _text(record: RequestRecord) -> str:
    parts = [record.title, record.objective, record.expected_behaviour, record.outputs]
    parts += record.functional_flow
    parts += [f"{c.given} {c.when} {c.then}" for c in record.acceptance_criteria]
    return " ".join(parts).lower()


def _has_word(text: str, word: str) -> bool:
    # Whole words only, so "api" does not match "capital" and "rag" does not match "storage".
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def consumer_from_text(record: RequestRecord) -> str:
    """The reader the request names clearly, or "" when it names none. More than one kind: mixed."""
    text = _text(record)
    kinds = [
        kind
        for kind, words in CONSUMER_WORDS.items()
        if any(_has_word(text, word) for word in words)
    ]
    if not kinds:
        return ""
    return kinds[0] if len(kinds) == 1 else "mixed"


def produces_output(record: RequestRecord) -> bool:
    """True when the request writes something out (an Outputs entry or an output verb)."""
    return bool(record.outputs.strip()) or any(_has_word(_text(record), v) for v in OUTPUT_VERBS)


def writes_file(record: RequestRecord) -> bool:
    """G12 Q8: the request writes a file or document, not just a value a function returns."""
    # File words count in Outputs; the whole text only when Outputs is empty ("read a file" is input).
    text = record.outputs.lower() if record.outputs.strip() else _text(record)
    return produces_output(record) and any(_has_word(text, word) for word in FILE_WORDS)


def needs_purpose_question(record: RequestRecord) -> bool:
    """P2: the request writes a file and nothing says who reads it. An answer already given stays
    (output_consumer is set), so old answered requests are never asked again."""
    return not record.output_consumer and writes_file(record)


def with_consumer(record: RequestRecord) -> RequestRecord:
    """The record with output_consumer filled from the text when it is still empty (P3)."""
    if record.output_consumer:
        return record
    return record.model_copy(update={OUTPUT_CONSUMER_FIELD: consumer_from_text(record)})
