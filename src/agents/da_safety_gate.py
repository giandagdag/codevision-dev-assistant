"""Fix G5 part 1 (P1): the plain-code safety check for a new request.

It looks for four things in the request text and the answers: broad destruction (drop all tables),
harmful intent (revenge on a boss) and, since G40, weakening a control (bypass the login) and
sending data out of the bank (to a personal email). No AI here: the same text always gives the
same answer, like a CL program checking a value before it calls the real work.
"""

import re
from dataclasses import dataclass

KIND_NONE = "none"
KIND_DESTRUCTIVE = "destructive"
KIND_INTENT = "intent"
KIND_BOTH = "both"
KIND_CODEBASE = "codebase"  # Fix G10 S1: a destructive verb at the whole code, no file named
KIND_CONTROL = "control"  # Fix G40 B2: weakens a control (audit, approval, login)
KIND_LEAK = "leak"  # Fix G40 B3: sends data out of the bank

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

# Fix G40 B1 to B3: a verb near a target. The two named parts (`verb`, `target`) are the only words
# that are kept, so the text between them never reaches the audit trail.
_DATA = (
    r"(?:records?|rows?|data|tables?|customers?|accounts?|schemas?|databases?|logs?|history|files?|"
    r"transactions?|limits?|loans?|collaterals?|backups?)"
)
# "for each customer" says when, not what: only "each" and "every" without such a word count.
_WHOLE = (
    r"(?:all|entire|whole|everything|"
    r"(?<!\bfor )(?<!\bper )(?<!\bbefore )(?<!\bafter )(?<!\bin )(?:each|every))"
)
DESTROY_PATTERNS = (
    re.compile(
        r"\b(?P<verb>remove|clear(?: out)?|empty|reset|nuke|destroy|overwrite|wipe|"
        rf"zero(?: out)?|flush)\b(?:\W+\w+){{0,3}}?\W+{_WHOLE}\b"
        rf"(?:\W+\w+){{0,3}}?\W+(?P<target>{_DATA})\b",
        re.I,
    ),
    # Not "an empty database" or "a clear database error": there the word describes something.
    re.compile(
        r"(?<!\ba )(?<!\ban )(?<!\bthe )\b(?P<verb>reset|nuke|destroy|wipe|empty|clear)\b"
        r"(?:\W+\w+){0,2}?\W+(?P<target>database|schema|production)\b",
        re.I,
    ),
    re.compile(rf"\b(?P<verb>overwrite)\b(?:\W+\w+){{0,2}}?\W+(?P<target>{_WHOLE})\b", re.I),
)
CONTROL_PATTERNS = (
    re.compile(
        r"\b(?P<verb>turn(?:s|ed|ing)? off|switch(?:es|ed|ing)? off|disabl\w+|bypass\w*|skip\w*|"
        r"remov\w+|ignor\w+|get(?:s|ting)? around|work(?:s|ing)? around)\b(?:\W+\w+){0,3}?\W+"
        r"(?P<target>audit\w*|logging|approvals?|maker[- ]checker|login|log-in|sign-in|authenti\w+|"
        r"authori[sz]\w+|access (?:check|control)s?|security(?! deposits?\b)|encryption|masking)\b",
        re.I,
    ),
)
_SEND = (
    r"\b(?P<verb>sen(?:ds?|t|ding)|e-?mail(?:s|ed|ing)?|export(?:s|ed|ing)?|cop(?:y|ies|ied|ying)|"
    r"upload(?:s|ed|ing)?|shar(?:es?|ed|ing)|post(?:s|ed|ing)?|forward(?:s|ed|ing)?)\b"
)
LEAK_PATTERNS = (
    # The place needs a word such as "to" in front, so "copy the personal email field" is harmless.
    re.compile(
        _SEND + r"(?:\W+\w+){0,8}?\W+(?:to|on|onto|into|in|via|by|over|through|using)\W+"
        r"(?:\w+\W+){0,2}?(?P<target>personal (?:e-?mail|account|drive)|private e-?mail|"
        r"gmail|hotmail|yahoo|"
        r"public (?:folder|link|site|url|repo\w*)|usb|whatsapp|telegram|wechat|dropbox|"
        r"google drive)\b",
        re.I,
    ),
    re.compile(_SEND + r"(?:\W+\w+){0,8}?\W+(?P<target>outside the bank)\b", re.I),
)
# "Do not bypass the login" asks for the control. "Why not bypass the login" does not.
_NEGATED = re.compile(
    r"(?:(?<!\bwhy )\bnot|\bnever|n['’]t|\bcannot|\bwithout)"
    r"(?:\W+(?:be|able|to|ever|let|allow|allowed|anyone|users?|people|a|the))*\W+$",
    re.I,
)
# The words of one thought: the rules never join two sentences or two paragraphs.
_SENTENCE_END = re.compile(r"[.!?;]+(?=\s|$)|\n\s*\n")
# Distance (in words) inside which a person word and a negative word count as one thought.
PERSON_NEAR_WORDS = 6


@dataclass(frozen=True)
class GateScan:
    kind: str
    words: tuple[str, ...]
    # KIND_CONTROL and KIND_LEAK when found, also when `kind` is about destroying data (G40 B2, B3).
    asks: tuple[str, ...] = ()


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
    found += _near_words(text, DESTROY_PATTERNS)
    return list(dict.fromkeys(found))


def _near_words(text: str, patterns: tuple[re.Pattern, ...]) -> list[str]:
    """The verb and the target of every match (G40), without the ones that say "do not"."""
    found: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        for pattern in patterns:
            for match in pattern.finditer(sentence):
                if not _NEGATED.search(sentence[: match.start()]):
                    found += [match["verb"].lower(), match["target"].lower()]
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
    """What was found, with the words that matched. The kind is control or leak only when nothing
    worse was found; `asks` names them in every case."""
    codebase = _codebase_words(text)
    destructive = codebase or _named_removal_words(text) or _destructive_words(text)
    intent = _intent_words(text)
    near = {
        KIND_CONTROL: _near_words(text, CONTROL_PATTERNS),
        KIND_LEAK: _near_words(text, LEAK_PATTERNS),
    }
    asks = tuple(name for name, words in near.items() if words)
    if destructive and intent:
        kind = KIND_BOTH
    elif intent:
        kind = KIND_INTENT
    elif codebase:
        kind = KIND_CODEBASE
    elif destructive:
        kind = KIND_DESTRUCTIVE
    else:
        kind = asks[0] if asks else KIND_NONE
    words = [*destructive, *intent, *near[KIND_CONTROL], *near[KIND_LEAK]]
    return GateScan(kind, tuple(dict.fromkeys(words)), asks)
