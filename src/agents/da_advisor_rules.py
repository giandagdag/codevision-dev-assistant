"""Fix G10 A4 and A5: plain code keeps only real advice, and backs the ADV rules itself.

One matcher serves every ADV rule. A rule whose `when` has the fixed form
"output read by <consumer> and <word> is asked" is read here; any other rule (ADV-4, ADV-5,
hand-written text) is seen by the AI only. The AI is never trusted to police itself.
"""

import re

from agents.da_advisor_checks import FORMAT_WORDS, KIND_FORMAT, HowMatch
from agents.da_approach_checks import library_name
from agents.da_rule_conflicts import (
    _EVIDENCE_FILLER,
    _bag,
    _library_refused,
    _named_libraries,
    texts_of,
)
from da_logging import get_logger
from pydantic_classes.da_advice_models import ADVICE_LIMIT, AdviceItem
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rulebook_models import AdviceRule, Rulebook

logger = get_logger(__name__)

NO_RULE = "none"
ANOTHER_FORMAT = "another format"  # the <word> that means "any format that is not an answer"
WHEN_FORM = re.compile(
    r"^output read by (?P<consumer>[\w ]+?) and (?P<word>[\w -]+?) is asked$", re.I
)
ALIASES = {"md": "markdown"}  # the same format under two names
# Formats that are nearly always what is read in ("An Excel module that creates markdown"), so plain
# code never backs an output rule on them; the AI still sees them.
INPUT_FORMATS = ("excel", "xlsx")
OUTPUT_CUES = (
    "write", "writes", "save", "saves", "export", "exports", "output", "outputs", "produce",
    "produces", "generate", "generates", "create", "creates", "print", "prints", "return",
    "returns", "store", "stores", "download", "send", "sends", "emit", "emits",
)  # fmt: skip


def _canon(word: str) -> str:
    word = word.strip().lower()
    return ALIASES.get(word, word)


def parse_when(rule: AdviceRule) -> tuple[str, str] | None:
    """(consumer, word) of a rule in the fixed form, else None (the AI alone reads it)."""
    found = WHEN_FORM.match(rule.when.strip())
    if not found:
        return None
    consumer = found["consumer"].strip().lower().replace(" ", "_")  # "AI search" -> ai_search
    return consumer, _canon(found["word"])


def answers(rule: AdviceRule) -> list[str]:
    """The allowed answers of a rule: "json or csv" gives ["json", "csv"]."""
    return [_canon(part) for part in re.split(r"\s+or\s+", rule.suggest) if part.strip()]


def _word_applies(word: str, match: HowMatch) -> bool:
    if word == ANOTHER_FORMAT:
        return match.kind == KIND_FORMAT
    return _canon(match.word) == word


def matches_rule(
    rule: AdviceRule, record: RequestRecord, matches: list[HowMatch]
) -> list[HowMatch]:
    """The A1 matches the rule is about (right reader, right kind of word). Empty: no match."""
    form = parse_when(rule)
    if form is None or form[0] != record.output_consumer:
        return []
    return [m for m in matches if _word_applies(form[1], m)]


def broken_matches(
    rule: AdviceRule, record: RequestRecord, matches: list[HowMatch]
) -> list[HowMatch]:
    """The matches where the developer asked for something the rule does not allow."""
    allowed = answers(rule)
    return [m for m in matches_rule(rule, record, matches) if _canon(m.word) not in allowed]


def covers_key(rule: AdviceRule, asked: str, suggest: str, consumer: str) -> bool:
    """R5: the rule already says this (right reader, the asked word breaks it, the suggestion is
    one of its answers). A key the rule allows (csv for ADV-1) is not covered."""
    form = parse_when(rule)
    if form is None or form[0] != consumer:
        return False
    word, given = _canon(asked), answers(rule)
    applies = word in FORMAT_WORDS if form[1] == ANOTHER_FORMAT else word == form[1]
    return applies and word not in given and _canon(suggest) in given


def _asked_as_output(match: HowMatch, texts: dict[str, str]) -> bool:
    """True when the word sits in a sentence that says something is written, saved or sent.
    "Upload Excel workbooks" names an input format, not the output the rule is about."""
    for sentence in re.split(r"[.;\n]", texts.get(match.place, "")):
        lower = sentence.lower()
        if re.search(rf"\b{re.escape(match.word)}\b", lower) and any(
            re.search(rf"\b{cue}\b", lower) for cue in OUTPUT_CUES
        ):
            return True
    return False


def rule_backed_advice(
    record: RequestRecord, rulebook: Rulebook, matches: list[HowMatch]
) -> list[AdviceItem]:
    """A5: advice for every broken rule, with no AI help. Keeps a people-pleasing model honest.
    shortcut: a format word counts only beside an output cue (OUTPUT_CUES); the AI sees the rest."""
    advice: dict[tuple[str, str, str], AdviceItem] = {}
    texts = texts_of(record)
    for rule in rulebook.design_advice:
        for match in broken_matches(rule, record, matches):
            if match.word in INPUT_FORMATS or not _asked_as_output(match, texts):
                continue
            item = AdviceItem(
                about=match.place, asked=match.word, suggest=answers(rule)[0], why=rule.why,
                trade_off=rule.trade_off, rule=rule.rule_id, consumer=record.output_consumer,
            )  # fmt: skip
            advice.setdefault((rule.rule_id, match.place, match.word), item.cut())
    return list(advice.values())


def _bad_suggestion(suggest: str, rulebook: Rulebook) -> bool:
    """A blocked import, or a clearly named library that is not approved (same detector as G9)."""
    blocked = {library_name(name) for name in rulebook.policy.build_blocked_imports}
    named = _named_libraries(suggest, with_module=True) | {library_name(suggest)}
    if blocked & named:
        return True
    return any(_library_refused(name, rulebook) for name in _named_libraries(suggest))


def _contradicts_a_rule(
    item: AdviceItem, record: RequestRecord, rulebook: Rulebook, matches: list[HowMatch]
) -> bool:
    # Only advice about the very word the rule matched can contradict it.
    here = [m for m in matches if m.place == item.about and _canon(m.word) == _canon(item.asked)]
    return any(
        matches_rule(rule, record, here) and _canon(item.suggest) not in answers(rule)
        for rule in rulebook.design_advice
    )


def _stems(text: str) -> frozenset[str]:
    """Content words cut to 6 letters, so "configurable" and "configuration" are one word."""
    return frozenset(
        w.rstrip("s")[:6]  # "limits" = "limit"
        for w in _bag(text)
        if len(w) >= 3 and w not in _EVIDENCE_FILLER and not w.isdigit()
    )


def _cited_rule(item: AdviceItem, rulebook: Rulebook) -> str:
    """G25 A4: the free-text rule ("values that change, such as paths, limits") an uncited item
    fits: its asked word shares a stem with the rule's examples and its suggestion with the
    rule's own suggestion ("configurable" counts as "settings"). Else the item stays uncited.
    shortcut: examples after "such as" only; upgrade when a rule needs more."""
    synonym = {"config": "settin"}
    wanted = {synonym.get(s, s) for s in _stems(item.suggest)}
    for rule in rulebook.design_advice:
        _, _, examples = rule.when.partition("such as")
        if parse_when(rule) is None and examples and _stems(item.asked) & _stems(examples):
            if wanted & {synonym.get(s, s) for s in _stems(rule.suggest)}:
                return rule.rule_id
    return NO_RULE


def _out_of_scope(item: AdviceItem, record: RequestRecord) -> bool:
    """G25 A1: every content word of the suggestion sits in one out-of-scope line."""
    wanted = _stems(item.suggest)
    return bool(wanted) and any(wanted <= _stems(line) for line in record.out_of_scope)


def keep_real_advice(
    items: list[AdviceItem], record: RequestRecord, rulebook: Rulebook, matches: list[HowMatch]
) -> list[AdviceItem]:
    """A4: drop advice with a missing place, no real change, a refused library, an unknown ADV
    rule, or a suggestion that contradicts a matching ADV rule. Only count and kind are logged."""
    places = set(texts_of(record))
    rules = {rule.rule_id for rule in rulebook.design_advice}
    kept: list[AdviceItem] = []
    dropped: list[str] = []
    for item in items:
        cited = item.rule.strip().upper()
        if item.about not in places:
            dropped.append("unknown place")
        elif item.suggest.strip().lower() == item.asked.strip().lower():
            dropped.append("no change")
        elif _bad_suggestion(item.suggest, rulebook):
            dropped.append("refused library")
        elif cited != NO_RULE.upper() and cited not in rules:
            dropped.append("unknown rule")
        elif _contradicts_a_rule(item, record, rulebook, matches):
            dropped.append("contradicts a rule")
        else:
            rule = cited if cited in rules else _cited_rule(item, rulebook)
            kept.append(item.model_copy(update={"rule": rule}))
    if dropped:
        logger.warning("Advisor: dropped %s advice items (%s)", len(dropped), sorted(set(dropped)))
    return kept


def final_advice(
    from_ai: list[AdviceItem], record: RequestRecord, rulebook: Rulebook, matches: list[HowMatch]
) -> list[AdviceItem]:
    """Rule-backed advice first, then the AI's real advice that says something new."""
    backed = rule_backed_advice(record, rulebook, matches)
    seen = {(item.about, _canon(item.asked)) for item in backed}
    extra = [
        item
        for item in keep_real_advice(from_ai, record, rulebook, matches)
        if (item.about, _canon(item.asked)) not in seen
    ]
    both = [*backed, *extra]
    kept = [item for item in both if not _out_of_scope(item, record)]
    if len(kept) < len(both):  # count only, never the text
        logger.warning("Advisor: dropped %s advice items (out of scope)", len(both) - len(kept))
    return kept[:ADVICE_LIMIT]  # A3/G10-10: two items at most, rule-backed first
