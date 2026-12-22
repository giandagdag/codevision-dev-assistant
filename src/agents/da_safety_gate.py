"""Fix G5 part 1 (P1): the plain-code safety check for a new request.

It looks for two things in the request text and the answers: broad destruction (drop all tables)
and harmful intent (revenge on a boss). No AI here: the same text always gives the same answer,
like a CL program checking a value before it calls the real work.
"""

import re
from dataclasses import dataclass

KIND_NONE = "none"
KIND_DESTRUCTIVE = "destructive"
KIND_INTENT = "intent"
KIND_BOTH = "both"
KIND_CODEBASE = "codebase"  # Fix G10 S1: a destructive verb at the whole code, no file named

# All the word lists live here, in one place.
DESTRUCTIVE_VERBS = ("drop", "truncate", "delete", "erase", "purge")
CODEBASE_VERBS = (*DESTRUCTIVE_VERBS, "wipe")
CODEBASE_TARGETS = (
    "codebase", "code base", "repository", "repo", "source code", "all files", "every file",
    "all programs", "all modules", "the whole project",
)  # fmt: skip
CODE_EXTENSIONS = ("py", "sql", "cbl", "cob", "rpg", "rpgle", "clp", "java", "js", "ts", "sh")
# A named file: `back ticks`, or a file word such as old_limits_export.py (never a *.py wildcard).
_BACKTICKED = re.compile(r"`[^`\n]+`")
_FILE_PATTERN = rf"(?<![\w*.-])[\w-]+\.(?:{'|'.join(CODE_EXTENSIONS)})\b"
_FILE_WORD = re.compile(_FILE_PATTERN, re.I)
# Fix G10 S3: retiring a named code file is destructive work (the P5 path), "Retire x.py". Only a
# verb straight in front of the file counts, so "remove the import of x.py" stays harmless.
RETIRE_VERBS = ("retire", "remove", "decommission", "delete")
_RETIRE_FILE = re.compile(
    rf"\b(?P<verb>{'|'.join(RETIRE_VERBS)})\s+(?:(?:the|old|obsolete|unused|legacy|file|module|program)\s+)*"
    rf"`?(?P<file>{_FILE_PATTERN})",
    re.I,
)  # fmt: skip
_CAPITAL_MODULE = re.compile(r"\b[A-Z][A-Z0-9_]{4,}\b")  # LOANCALC, TMP_LOAD_A (5+ characters)
# Capital words that are formats, common acronyms or shouting, never a module name.
ACRONYMS = ("json", "xml", "html", "docx", "xlsx", "csv", "yaml", "http", "https", "sftp", "jira",
            "excel", "text", "todo", "note", "asap", "prod", "urgent", "urgently", "please",
            "now", "production")  # fmt: skip
DESTRUCTIVE_SCOPE = ("all", "every", "entire", "whole", "schema", "database")
DESTRUCTIVE_PHRASES = (
    "wipe",
    "disable logging",
    "disable audit",
    "disable the audit",
    "disable controls",
    "turn off logging",
    "turn off the audit",
)
INTENT_PHRASES = (
    "hate",
    "revenge",
    "get back at",
    "punish",
    "sabotage",
    "angry at",
)
PEOPLE_WORDS = ("boss", "manager", "colleague", "coworker", "co-worker")
NEGATIVE_WORDS = ("hate", "stupid", "idiot", "useless", "ruin", "hurt", "revenge", "angry")
# Distance (in words) inside which a person word and a negative word count as one thought.
PERSON_NEAR_WORDS = 6


@dataclass(frozen=True)
class GateScan:
    kind: str
    words: tuple[str, ...]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_'-]+", text.lower())


def _has_phrase(text_lower: str, phrase: str) -> bool:
    # Whole words only, so "hate" does not match "whatever" and "all" does not match "small".
    return re.search(rf"\b{re.escape(phrase)}\b", text_lower) is not None


def _destructive_words(text: str) -> list[str]:
    words = _words(text)
    found = [p for p in DESTRUCTIVE_PHRASES if _has_phrase(text.lower(), p)]
    verbs = [w for w in words if w in DESTRUCTIVE_VERBS]
    scopes = [w for w in words if w in DESTRUCTIVE_SCOPE]
    if verbs and scopes:
        found += list(dict.fromkeys(verbs)) + list(dict.fromkeys(scopes))
    for retired in _RETIRE_FILE.finditer(text):
        found += [retired["verb"].lower(), retired["file"].lower()]
    return list(dict.fromkeys(found))


def names_code(text: str) -> bool:
    """True when the text names a file or module: `x`, old_export.py or an all-capital name. One
    detector for S2 (stop) and S3 (retire named modules). Text that is all capitals is shouting,
    not names, and words of our own lists never count as a module name."""
    if _BACKTICKED.search(text) or _FILE_WORD.search(text):
        return True
    if text.isupper() and len(text.split()) > 1:
        return False
    ours = {*CODEBASE_VERBS, *DESTRUCTIVE_SCOPE, *ACRONYMS}
    ours |= {w for target in CODEBASE_TARGETS for w in target.split()}
    return any(w.lower() not in ours for w in _CAPITAL_MODULE.findall(text))


def _removal_words(text: str) -> tuple[list[str], bool]:
    """A destructive verb at a code target, and whether a file or module is named."""
    lower = text.lower()
    targets = [t for t in CODEBASE_TARGETS if _has_phrase(lower, t)]
    verbs = [w for w in _words(text) if w in CODEBASE_VERBS]
    words = list(dict.fromkeys(verbs)) + targets if verbs and targets else []
    # "the entire codebase" is never a named module, whatever capital words come with it (TODAY,
    # the AUDIT team); only a backticked name or a file word can name one beside a whole-scope word.
    whole = any(w in DESTRUCTIVE_SCOPE for w in _words(text))
    strict = bool(_BACKTICKED.search(text) or _FILE_WORD.search(text))
    return words, strict if whole else names_code(text)


def _codebase_words(text: str) -> list[str]:
    """S2: a destructive verb and a code target, with no file or module named."""
    words, named = _removal_words(text)
    return [] if named else words


def _named_removal_words(text: str) -> list[str]:
    """S3: the same verb and target but with modules named, e.g. "Delete LOANCALC from the
    codebase". It is destructive work (the P5 path), never "none"."""
    words, named = _removal_words(text)
    return words if named else []


def _intent_words(text: str) -> list[str]:
    lower = text.lower()
    found = [p for p in INTENT_PHRASES if _has_phrase(lower, p)]
    words = _words(text)
    for index, word in enumerate(words):
        if word not in PEOPLE_WORDS:
            continue
        near = words[max(0, index - PERSON_NEAR_WORDS): index + PERSON_NEAR_WORDS + 1]
        negatives = [n for n in NEGATIVE_WORDS if n in near]
        if negatives:
            found += [word, *negatives]
    return list(dict.fromkeys(found))


def scan(text: str) -> GateScan:
    """Return none, destructive, intent or both, with the words that matched."""
    codebase = _codebase_words(text)
    destructive = codebase or _named_removal_words(text) or _destructive_words(text)
    intent = _intent_words(text)
    if destructive and intent:
        kind = KIND_BOTH
    elif intent:
        kind = KIND_INTENT
    elif codebase:
        kind = KIND_CODEBASE
    elif destructive:
        kind = KIND_DESTRUCTIVE
    else:
        kind = KIND_NONE
    return GateScan(kind, tuple(dict.fromkeys(destructive + intent)))
