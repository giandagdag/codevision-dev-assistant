"""G11 step 13 (F9, G11-15): "Evidence from the code" and "AI says" apart on the cards."""

from agents.da_admin_tag_cards import AiCard, ai_cards
from agents.da_admin_tag_store import save_store
from agents.da_find_related import evidence_lines, write_find_cards
from layouts.da_admin_catalog_tab import AI_SAYS_LABEL, EVIDENCE_LABEL, _ai_card
from tests.da_find_samples import CAPS, GRAPH, TAGS


def _text(component) -> str:
    parts, stack = [], [component]
    while stack:
        part = stack.pop()
        if isinstance(part, str):
            parts.append(part)
        elif isinstance(part, (list, tuple)):
            stack.extend(part)
        elif part is not None:  # a None child ends the walk (it has no children of its own)
            stack.append(getattr(part, "children", None))
    return " ".join(parts)


def test_evidence_line_names_linked_programs_and_words():
    card = AiCard("agents/md_utils.py", "Markdown", "medium", "", "AI reason")
    lines = evidence_lines(GRAPH, TAGS, [card], CAPS)
    assert lines == {"agents/md_utils.py": (
        "Linked to 1 Markdown program: agents/md_writer.py. "
        "Words: markdown, export (function names).")}


def test_no_links_and_no_words_says_so():
    card = AiCard("agents/lim_helper.py", "Markdown", "low", "", "x")
    assert evidence_lines(GRAPH, TAGS, [card], CAPS)["agents/lim_helper.py"] == (
        "No links to Markdown programs, no matching words.")


def test_g11_15_an_ai_tag_card_shows_ai_says_and_evidence_separately():
    card = AiCard("agents/md_utils.py", "Markdown", "medium", "s", "The AI reason", "", False,
                  "Linked to 1 Markdown program: x.", "The AI reason")
    text = _text(_ai_card(card, ["Markdown"], False))
    assert f"{EVIDENCE_LABEL}: " in text and "Linked to 1 Markdown program: x." in text
    assert f"{AI_SAYS_LABEL}: " in text and "The AI reason" in text


def test_a_find_card_keeps_the_ai_reason_under_ai_says(tmp_path):
    ai = {"state": "proposed", "proposed_capability": "Markdown", "summary": "s",
          "reason": "AI idea"}
    save_store({"modules": {**TAGS, "agents/md_utils.py": ai}, "runs": []}, tmp_path)
    write_find_cards(GRAPH, "Markdown", CAPS, "admin", tmp_path)
    card = next(c for c in ai_cards(tmp_path) if c.path == "agents/md_utils.py")
    assert card.ai_reason == "AI idea" and card.evidence.startswith("1 step from md_writer")


def test_an_old_card_with_one_reason_still_shows_it():
    card = AiCard("a.py", "Markdown", "high", "s", "Only reason")
    assert "Only reason" in _text(_ai_card(card, ["Markdown"], False))
