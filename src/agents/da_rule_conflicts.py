"""Fix G9 Part 1: where a request breaks the rulebook (U3, U4). Plain code, no AI.

The same shape serves the plain checks here and the AI rule check (next step): the app keeps only
conflicts that cite a real rule and a real place in the record.
"""

import hashlib
import re
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation

from agents.da_approach_checks import library_name
from agents.da_destructive import DESTRUCTIVE_ZONE, missing_questions, zone_key
from agents.da_installed_packages import allowed
from da_logging import get_logger
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rule_conflict_models import (
    EVIDENCE_MAX,
    GAP_LIMIT,
    TEXT_MAX,
    Gap,
    RuleConflict,
)
from pydantic_classes.da_rulebook_models import Rulebook

logger = get_logger(__name__)

SUMMARY = "SUMMARY"
LOGIC = "LOGIC"  # G13 L3: the expected result does not follow from the given input

# A library named on purpose: "import X" written like code (line start or after a backtick) or
# "the X library". Mid-sentence "import daily rates" and "loan package" are ordinary bank words, so
# they count only for the blocked list (_LOOSE_IMPORT, _PACKAGE_BEFORE).
_LIBRARY_AFTER = re.compile(r"(?:^|`)[ \t]*import\s+([A-Za-z_][\w.-]*)", re.I | re.M)
_LOOSE_IMPORT = re.compile(r"\bimport\s+([A-Za-z_][\w.-]*)", re.I)
_LIBRARY_BEFORE = re.compile(r"\b([A-Za-z_][\w-]*)\s+library\b", re.I)
_PACKAGE_BEFORE = re.compile(r"\b([A-Za-z_][\w-]*)\s+package\b", re.I)
_MODULE_BEFORE = re.compile(r"\b([A-Za-z_][\w-]*)\s+module\b", re.I)
_FILLER = frozenset({"the", "a", "an", "this", "that", "new", "python", "standard", "of"})


LIST_CUT = 12  # long lists are cut with a count note, like the tagger


def rulebook_text(rulebook: Rulebook) -> str:
    """The whole rulebook as plain lines for a prompt (U1). Never holds a senior's name."""
    charter, policy = rulebook.charter, rulebook.policy
    judgement = [r for r in rulebook.rules if r.kind == "judgement"]
    sections = {
        "Constraints": charter.constraints,
        "Architecture principles": charter.architecture_principles,
        "Judgement rules": [f"{r.rule_id} {r.title}: {r.why}" for r in judgement],
        "Libraries": ["any installed package or the standard library is allowed"],
        "Blocked imports": policy.build_blocked_imports,
        "Flag-for-review zones": [f"{z.name}: {z.description}" for z in policy.flag_review_zones],
    }
    lines = []
    for title, items in sections.items():
        lines.append(f"{title}:")
        lines += [f"- {item}" for item in items[:LIST_CUT]] or ["- (none)"]
        if len(items) > LIST_CUT:
            lines.append(f"- (and {len(items) - LIST_CUT} more not shown)")
    return "\n".join(lines)


def texts_of(record: RequestRecord) -> dict[str, str]:
    """The places a conflict can point at: SUMMARY, each AC-n and each DD-n. A "Not needed" gap
    saved as a decision (Fix G36 E1) is left out, as an out-of-scope line is. The DD numbers do
    not move."""
    places = {
        SUMMARY: "\n".join(
            [record.title, record.objective, record.expected_behaviour, *record.functional_flow]
        )
    }
    for item in record.acceptance_criteria:
        places[item.id] = f"{item.given}\n{item.when}\n{item.then}"
    for number, decision in enumerate(record.decisions, 1):
        if not decision.gap_not_needed:
            places[f"DD-{number}"] = f"{decision.question}\n{decision.choice}"
    return places


def plain_conflicts(record: RequestRecord, rulebook: Rulebook) -> list[RuleConflict]:
    """Blocked imports, libraries off the approved list, and out-of-scope items (U3)."""
    found: list[RuleConflict] = []
    policy = rulebook.policy
    blocked = {library_name(name) for name in policy.build_blocked_imports}
    out_of_scope = [_bag(item) for item in rulebook.charter.out_of_scope]
    for place, text in texts_of(record).items():
        named = _named_libraries(text)
        # Only a clearly named library counts ("import X", "the X library"): bank wording such as
        # "the HTTP report page" must not block Confirm. The advice goes in "why"; "fix" stays
        # empty so "Use the suggested wording" never pastes advice over the criterion.
        for name in sorted(blocked & _named_libraries(text, with_module=True)):
            why = f"'{name}' is a blocked import. Describe the need without it."
            found.append(RuleConflict(place, f"LIB:{name}", why, ""))
        for name in sorted(named - blocked):
            if not allowed(name, policy):
                why = (
                    f"'{name}' is not installed on the server. "
                    "Use only installed packages or the standard library."
                )
                found.append(RuleConflict(place, f"LIB:{name}", why, ""))
        bag = _bag(text)
        for number, item in enumerate(out_of_scope, 1):
            if item and item <= bag:
                found.append(
                    RuleConflict(
                        place,
                        f"CHARTER:out_of_scope:{number}",
                        "The text covers an out-of-scope item: "
                        f"{rulebook.charter.out_of_scope[number - 1]}. Remove that part.",
                        "",
                    )
                )
    found += _zone_conflicts(record)
    found += _outcome_conflicts(record)
    found += _output_conflicts(record)
    return [conflict.cut() for conflict in found]


OUTPUT_RULE = "CONSISTENCY:output"  # G23 U1; the ":" keeps apply_rewords from pasting it alone
_NEGATIVE_WORDS = ("invalid", "error")  # not "not"/"no": 'NOT ELIGIBLE' is a normal result


# an apostrophe inside a word ("applicant's") does not open a quote
_RESULT_QUOTE = re.compile(r"(?<!\w)'[^']*'(?!\w)|\"[^\"]*\"")


def output_values(record: RequestRecord) -> list[str]:
    """G23 U1: the exact results the Outputs field lists in quotes (none = U1 does nothing)."""
    values = (match.group()[1:-1].strip() for match in _RESULT_QUOTE.finditer(record.outputs))
    return [value for value in values if value]


def _unlisted_quote(then: str, values: list[str]):
    """The first quoted result in a Then that is not one of the listed outputs, or None."""
    known = {value.lower() for value in values}
    return next(
        (m for m in _RESULT_QUOTE.finditer(then) if m.group()[1:-1].strip().lower() not in known),
        None,
    )


def unlisted_value(record: RequestRecord, criterion_id: str) -> str:
    """The quoted result of this criterion that is missing from the Outputs list ("" = none)."""
    item = next((c for c in record.acceptance_criteria if c.id == criterion_id), None)
    match = item and _unlisted_quote(item.then, output_values(record))
    return match.group()[1:-1].strip() if match else ""


def best_output_value(record: RequestRecord, criterion_id: str) -> str:
    """G23 U1: for a failure scenario, the one listed result that names an invalid input or an
    error. "" when none or more than one does: then no Use button is offered."""
    item = next((c for c in record.acceptance_criteria if c.id == criterion_id), None)
    if item is None or item.kind != "failure":
        return ""
    hits = [v for v in output_values(record) if any(w in v.lower() for w in _NEGATIVE_WORDS)]
    return hits[0] if len(hits) == 1 else ""


def logic_pair(record: RequestRecord, conflict: RuleConflict):
    """G23 U2: the two criteria a LOGIC conflict is about, in ID order, or None. The other ID is
    read from the AC-n in the AI's `why`; both must exist, else the card keeps its old words."""
    by_id = {c.id: c for c in record.acceptance_criteria}
    others = [i for i in re.findall(r"AC-\d+", conflict.why) if i != conflict.criterion]
    if conflict.rule != LOGIC or conflict.criterion not in by_id or not (
        others and others[0] in by_id
    ):
        return None
    pair = [by_id[conflict.criterion], by_id[others[0]]]
    return tuple(sorted(pair, key=lambda c: int(c.id[3:])))


LIMIT_CASE = "limit without a number"  # G23 U4
_LIMIT_QUESTIONS = (  # the first word found picks the question; most specific first
    ("too short", "What are the minimum and maximum lengths?"),
    ("too long", "What are the minimum and maximum lengths?"),
    ("minimum", "What is the minimum?"),
    ("at least", "What is the minimum?"),
    ("maximum", "What is the maximum?"),
    ("at most", "What is the maximum?"),
    ("limit", "What are the limits?"),
    ("range", "What is the range?"),
)
_LIMIT_WORD = re.compile(
    r"\b(" + "|".join(word for word, _ in _LIMIT_QUESTIONS) + r")\b", re.I
)
_SENTENCE = re.compile(r"[.!?;\n]+")


def limit_gap(record: RequestRecord) -> Gap | None:
    """G23 U4: a sentence that names a limit without a number is one gap question (one per
    record). A number in the same sentence, or in a `Limit: ...` line of the inputs (what his
    answer writes), satisfies it. Plain code, no AI."""
    if any(
        line.lower().startswith("limit:") and re.search(r"\d", line)
        for line in record.inputs.splitlines()
    ):
        return None
    texts = [*texts_of(record).values(), record.inputs, record.outputs]
    for sentence in (s for text in texts for s in _SENTENCE.split(text)):
        found = _LIMIT_WORD.search(sentence)
        if found and not re.search(r"\d", sentence):
            question = dict(_LIMIT_QUESTIONS)[found.group(1).lower()]
            return Gap(LIMIT_CASE, question, "")
    return None


def _output_conflicts(record: RequestRecord) -> list[RuleConflict]:
    """G23 U1: when the Outputs field lists exact quoted results, a criterion that returns another
    quoted result contradicts it. The fix keeps the criterion's own Then and swaps only the quoted
    value, so every number and fact stays."""
    values = output_values(record)
    found = []
    for item in record.acceptance_criteria if values else []:
        match = _unlisted_quote(item.then, values)
        if match is None:
            continue
        why = (
            f"{item.id} expects {match.group()}, which is not one of the outputs "
            "in Inputs and outputs."
        )
        best = best_output_value(record, item.id)
        quote = match.group()
        fix = item.then.replace(quote, quote[0] + best + quote[-1]) if best else ""
        found.append(RuleConflict(item.id, OUTPUT_RULE, why, fix))
    return found


_EITHER_OR = re.compile(r"\bor (?:return|raise)s?\b", re.I)
OUTCOME_RULE = "CONSISTENCY:outcome"
_TWO_QUOTED = re.compile(r"""(['"])[^'"]+\1\s+or\s+(['"])""", re.I)
TWO_RESULTS_LINE = "This suggestion gives two possible results. Pick one, or write your own."


def is_either_or(text: str) -> bool:
    """G13 P7-2: a result left open, "return X or raise Y" or two quoted outputs ('A' or 'B')."""
    return bool(_EITHER_OR.search(text) or _TWO_QUOTED.search(text))


def _outcome_conflicts(record: RequestRecord) -> list[RuleConflict]:
    """G12 Q7: two criteria with the same Given and a different Then contradict each other, and a
    Then such as "return a message or raise X" leaves the outcome open. One conflict per place;
    the suggested wording is the other criterion's Then. No AI call."""
    items = record.acceptance_criteria
    found: dict[str, RuleConflict] = {}
    for i, first in enumerate(items):
        for second in items[i + 1 :]:
            same_start = _norm(first.given) == _norm(second.given)
            # A different When is a different case.
            same_start = same_start and _norm(first.when) == _norm(second.when)
            if not same_start or _norm(first.then) == _norm(second.then):
                continue
            # Blame the open-ended one when there is one, else the later criterion.
            late, early = (first, second) if is_either_or(first.then) else (second, first)
            why = f"{late.id} and {early.id} start the same way but expect different results."
            found.setdefault(late.id, RuleConflict(late.id, OUTCOME_RULE, why, early.then))
    for item in items:
        if item.id not in found and is_either_or(item.then):
            why = "The outcome is either/or. Say which one happens."
            found[item.id] = RuleConflict(item.id, OUTCOME_RULE, why, "")
    return list(found.values())


# G13 L1: a sign, dot or exponent that is part of a number stays (-5 is not 5).
_TOKEN = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?!\w)|\w+")


def _token(word: str) -> str:
    try:
        return str(Decimal(word).normalize())  # 10.0 = 10, 1e100 = 1E100
    except (InvalidOperation, ValueError):
        return word


def _norm(text: str) -> str:
    """Case, spacing and punctuation do not make two criteria different (G12 Q5), but numbers
    are compared as numbers and keep their sign (G13 L1)."""
    return " ".join(_token(word) for word in _TOKEN.findall(text.lower()))


def _norm_text(text: str) -> str:
    """The old compare for the evidence quote: words only, no number reading."""
    return " ".join(re.findall(r"\w+", text.lower()))


def same_result(first: str, second: str) -> bool:
    """G13 L2: two result texts are the same after _norm (numbers keep their sign)."""
    return _norm(first) == _norm(second)


def same_criterion(first, second) -> bool:
    """G12 Q5: Given, When and Then equal after _norm. Works on criteria or on three-part text."""
    return _criterion_key(first) == _criterion_key(second)


def _criterion_key(item) -> str:
    if isinstance(item, str):
        return _norm(item)
    # The labels match a suggestion written "Given ..., when ..., then ...".
    return _norm(f"given {item.given} when {item.when} then {item.then}")


def _zone_conflicts(record: RequestRecord) -> list[RuleConflict]:
    """F6: the G5 destructive-data gate (da_destructive, unchanged) also shows as a conflict,
    one per missing item, so the developer sees it with the same buttons."""
    if not record.destructive:
        return []
    zone = f"ZONE:{DESTRUCTIVE_ZONE}"
    return [RuleConflict(SUMMARY, zone, question, "") for question in missing_questions(record)]


def record_fingerprint(record: RequestRecord) -> str:
    """Changes whenever a checked text changes, so an old check is never trusted for new text."""
    joined = "\x00".join(f"{k}\x01{v}" for k, v in texts_of(record).items())
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def titled(conflicts: list[RuleConflict], rulebook: Rulebook) -> list[RuleConflict]:
    """Add the rule's title (for a rule ID) so the chat line can name the rule in words."""
    titles = {rule.rule_id: rule.title for rule in rulebook.rules}
    severities = {rule.rule_id: rule.severity for rule in rulebook.rules}
    return [
        RuleConflict(
            c.criterion, c.rule, c.why, c.fix, titles.get(c.rule, c.title), c.evidence,
            severities.get(c.rule, c.severity),
        )  # fmt: skip
        for c in conflicts
    ]


def merge_same_fix(conflicts: list[RuleConflict]) -> list[RuleConflict]:
    """G13 L4: conflicts on one item with the same suggested wording become one, naming every rule.
    One that blocks makes the merged one block."""
    merged: list[RuleConflict] = []
    for conflict in conflicts:
        twin = None
        for index, other in enumerate(merged):
            if (
                conflict.fix.strip()
                and other.criterion == conflict.criterion
                and same_result(other.fix, conflict.fix)
            ):
                twin = index
        if twin is None:
            merged.append(conflict)
            continue
        first = merged[twin]
        titles = ", ".join(t for t in (first.title, conflict.title) if t)
        severity = "" if first.blocks or conflict.blocks else first.severity
        rules = ", ".join(sorted({*first.rule.split(", "), conflict.rule}))  # stable key
        merged[twin] = RuleConflict(
            first.criterion, rules, first.why, first.fix, titles, first.evidence, severity
        )
    return merged


def keep_real_conflicts(
    conflicts: list[RuleConflict], record: RequestRecord, rulebook: Rulebook
) -> list[RuleConflict]:
    """Keep a conflict only when the cited rule and the place exist (U4). Others are dropped and
    only their count and kind are logged, never the AI's text."""
    from agents.da_tester_review import says_complies  # here: da_tester_review imports this module

    places = set(texts_of(record))
    kept: list[RuleConflict] = []
    dropped: list[str] = []
    for conflict in conflicts:
        if conflict.criterion not in places:
            dropped.append("unknown place")
        elif not _rule_exists(conflict.rule, rulebook):
            dropped.append("unknown rule")
        elif not _evidence_ok(conflict, record, rulebook):
            dropped.append("no evidence")
        elif says_complies(conflict.why):  # G13 L6: "the request complies" is not a conflict
            dropped.append("says it complies")
        elif _only_rewords(conflict, record):
            dropped.append("same wording")
        else:
            kept.append(conflict.cut())
    if dropped:
        logger.warning("Rule check: dropped %s conflicts (%s)", len(dropped), sorted(set(dropped)))
    return kept


_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"|`[^`]*`")
_ERROR_NAME = re.compile(r"\b\w*(?:Error|Exception)\b")
_FILE_NAME = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,5}\b")
_FORMATS = frozenset(  # a format or library word: changing one is never "only wording"
    {"json", "csv", "xml", "yaml", "pdf", "html", "excel", "xlsx", "sql", "txt", "pickle", "toml"}
)


def _facts(text: str) -> frozenset[str]:
    """G13 L7: what a rewording must not change: numbers, quoted text, error types, file names,
    formats and libraries."""
    words = set(_norm(text).split())
    found = {w for w in words if any(ch.isdigit() for ch in w)} | (words & _FORMATS)
    found |= {q.lower() for q in _QUOTED.findall(text)}
    found |= set(_ERROR_NAME.findall(text)) | {f.lower() for f in _FILE_NAME.findall(text)}
    for pattern in (_LIBRARY_BEFORE, _MODULE_BEFORE, _PACKAGE_BEFORE):
        found |= {name.lower() for name in pattern.findall(text)} - _FILLER
    return frozenset(found)


def is_pure_reword(old: str, new: str) -> bool:
    """G13 L7: plain code says the new wording is a different text that keeps every fact."""
    return _norm(old) != _norm(new) and _facts(old) == _facts(new) and not is_either_or(new)


SAME_WORDING_OVERLAP = 0.8  # G13 L6: this share of the fix's words already in the criterion


def _only_rewords(conflict: RuleConflict, record: RequestRecord) -> bool:
    """G13 L6: the suggested wording keeps the criterion's own words (numbers keep their sign), so
    it adds nothing new."""
    words = _norm(conflict.fix).split()
    current = next(  # a criterion's fix replaces its Then, so only the Then is compared
        (c.then for c in record.acceptance_criteria if c.id == conflict.criterion),
        texts_of(record).get(conflict.criterion, ""),
    )
    have = set(_norm(current).split())
    if not words or conflict.criterion == SUMMARY:
        return False
    if any(w not in have for w in words if any(ch.isdigit() for ch in w)):
        return False  # a new or changed value is never "only a rewording"
    if not _facts(conflict.fix) <= _facts(current):
        return False  # a new quote, error type, file, format or library is a real change
    return sum(w in have for w in words) / len(words) >= SAME_WORDING_OVERLAP


REWORD_OVERLAP = 0.6 # G12 Q6: this share of an answered case's words means "only a rewording"


_BIG_WORDS = frozenset(
    {"large", "huge", "big", "high", "higher", "larger", "maximum", "max", "limit", "limits",
     "exceed", "above", "over"}
)  # fmt: skip
_NUMBER_KIND = frozenset({"number", "numeric", "age", "value", "amount", "integer"})
_BIG_DEFAULT = 100  # a gap about a "very large number" with no example: this or more is large
_NUMBER_IN_TEXT = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")


_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")


def values_in(text: str) -> set[str]:
    """Fix G36 C3a: every number (10.0 = 10, 1,000 = 1000) and every quoted value in the text."""
    found = _NUMBER_IN_TEXT.findall(_THOUSANDS.sub("", text))
    # "f" writes 30 and not 3E+1: the AI is told which value it lost
    numbers = {format(Decimal(n).normalize(), "f") for n in found}
    return numbers | {m.group()[1:-1].strip() for m in _RESULT_QUOTE.finditer(text)}


def _stems(text: str) -> set[str]:
    found = re.findall(r"[a-z]+", text.lower())
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in found}


def value_covered(gap: Gap, record: RequestRecord, rulebook: Rulebook) -> bool:
    """G13 P7-3: a gap about a big number is covered when a criterion's Given holds a number as
    big as the gap's example (100 when it names none), or an out-of-scope line names the same kind
    of thing (a shared key word such as "age") and a big word. Plain code, no AI."""
    words = _stems(f"{gap.case} {gap.question} {gap.suggested_criterion}")
    if not (words & _BIG_WORDS and words & _NUMBER_KIND):
        return False
    examples = [float(n) for n in _NUMBER_IN_TEXT.findall(f"{gap.case} {gap.question}")]
    need = min(examples, default=_BIG_DEFAULT)
    if any(float(n) >= need for c in record.acceptance_criteria
           for n in _NUMBER_IN_TEXT.findall(c.given)):  # fmt: skip
        return True
    shared = (words & _NUMBER_KIND) - {"number", "numeric", "value", "amount", "integer"}
    for line in [*record.left_out, *rulebook.charter.out_of_scope]:
        line_words = _stems(line)
        if line_words & _BIG_WORDS and (line_words & words & (shared | {"number", "value"})):
            return True
    return False


def gap_answered_by_criterion(gap: Gap, record: RequestRecord) -> bool:
    """G24 V3: a gap about a number ("is 18.5 rejected?") is answered when one criterion has that
    number (compared as a number, G13 L1) in its Given and at least half of the case's other words
    in its Given, When or Then. A gap with no number is never dropped here."""
    numbers = {_token(n) for n in _NUMBER_IN_TEXT.findall(f"{gap.case} {gap.question}")}
    words = _stems(gap.case)  # the case names the situation; the question is generic ("what then?")
    if not numbers or not words:
        return False
    for item in record.acceptance_criteria:
        given = {_token(n) for n in _NUMBER_IN_TEXT.findall(item.given)}
        have = _stems(f"{item.given} {item.when} {item.then}")
        if numbers <= given and len(words & have) / len(words) >= 0.5:
            return True
    return False


def same_case(case: str, known: Sequence[str]) -> bool:
    """G12 Q6: `case` is one of the `known` cases, or only rewords one. The app's own limit question
    is never dropped for another case that shares its words (Fix G49 A3)."""
    if case == LIMIT_CASE:
        return case in known
    bag = _bag(case)
    return any(o and len(bag & o) / len(o) >= REWORD_OVERLAP for o in map(_bag, known))


def keep_real_gaps(
    gaps: list[Gap], record: RequestRecord, rulebook: Rulebook, answered: tuple[str, ...] = ()
) -> list[Gap]:
    """Fix G9 F1b: keep a gap only when its case is not already named (ignoring case and word
    order) in a criterion's given part, a decision, the out-of-scope lists or a "Not needed" line.
    G12 Q6: also drop a gap whose suggestion equals an existing criterion, or whose case is one
    already answered (`answered`, kept on the session) or only rewords one.
    At most GAP_LIMIT, and the limit question on top of them (Fix G49 A3); only the count of drops
    is logged, never the AI's words."""
    known = [c.given for c in record.acceptance_criteria]
    known += [f"{d.question} {d.choice}" for d in record.decisions]
    known += [*record.out_of_scope, *rulebook.charter.out_of_scope]
    bags = [_bag(text) for text in known]
    existing = [_criterion_key(c) for c in record.acceptance_criteria]
    kept: list[Gap] = []
    dropped = 0
    for gap in gaps:
        bag = _bag(gap.case)
        if (
            not bag
            or any(bag <= other for other in bags)
            or gap.case in {g.case for g in kept}
            or _norm(gap.suggested_criterion) in existing
            or value_covered(gap, record, rulebook)
            or gap_answered_by_criterion(gap, record)
            or same_case(gap.case, answered)
        ):
            dropped += 1
        elif gap.case == LIMIT_CASE or sum(g.case != LIMIT_CASE for g in kept) < GAP_LIMIT:
            kept.append(gap.cut())
    if dropped:
        logger.warning("Rule check: dropped %s gaps already covered", dropped)
    return kept


_EVIDENCE_FILLER = frozenset({"the", "and", "for", "any", "all", "not", "with", "from", "that"})


def _evidence_ok(conflict: RuleConflict, record: RequestRecord, rulebook: Rulebook) -> bool:
    """G12 Q9: an out-of-scope conflict must quote words that are really in the request and that
    share a key word (3+ letters, not a filler) with the charter item. Other rules pass."""
    _, _, rest = conflict.rule.partition("CHARTER:out_of_scope:")
    if not rest.isdigit():
        return True
    quote = _norm_text(conflict.evidence[:EVIDENCE_MAX])
    request = _norm_text("\n".join(texts_of(record).values()))
    if not quote or quote not in request:
        return False
    item = rulebook.charter.out_of_scope[int(rest) - 1]
    key_words = {w.rstrip("s") for w in _bag(item) if len(w) >= 3 and w not in _EVIDENCE_FILLER}
    return bool(key_words & {w.rstrip("s") for w in _bag(quote)})  # "password" = "passwords"


def _library_refused(name: str, rulebook: Rulebook) -> bool:
    """True when this library is refused: blocked, or neither standard nor installed (K2)."""
    policy = rulebook.policy
    if library_name(name) in {library_name(item) for item in policy.build_blocked_imports}:
        return True
    return bool(library_name(name)) and not allowed(name, policy)


def _rule_exists(rule: str, rulebook: Rulebook) -> bool:
    if len(rule) > TEXT_MAX:  # the cite is stored and audited: a long one is not a rule ID
        return False
    if rule == LOGIC:  # G13 L3: "the expected result is wrong" cites no coding rule
        return True
    kind, _, rest = rule.partition(":")
    if not rest:
        return rule in {item.rule_id for item in rulebook.rules}
    if kind == "CHARTER":
        _, _, number = rest.partition(":")
        return rest.startswith("out_of_scope:") and number.isdigit() and (
            1 <= int(number) <= len(rulebook.charter.out_of_scope)
        )
    if kind == "LIB":
        return _library_refused(rest, rulebook)
    if kind == "ZONE":
        return zone_key(rest) in {zone_key(z.name) for z in rulebook.policy.flag_review_zones}
    return False


def _named_libraries(text: str, with_module: bool = False) -> set[str]:
    """Names after "import" or before "library"/"package". "X module" counts only for the blocked
    list: it is often the bank's own module ("the report module"), so it cannot be unapproved."""
    names = {library_name(m) for m in _LIBRARY_AFTER.findall(text)}
    names |= {library_name(m) for m in _LIBRARY_BEFORE.findall(text)}
    if with_module:
        names |= {library_name(m) for m in _MODULE_BEFORE.findall(text)}
        names |= {library_name(m) for m in _PACKAGE_BEFORE.findall(text)}
        names |= {library_name(m) for m in _LOOSE_IMPORT.findall(text)}
    return {name for name in names if name not in _FILLER}


def _bag(text: str) -> frozenset[str]:
    """The words of a text, lower case, no order: an out-of-scope item matches in any order."""
    return frozenset(re.findall(r"\w+", text.lower()))
