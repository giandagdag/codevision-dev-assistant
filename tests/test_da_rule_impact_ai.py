import json

from agents.da_llm_client import LLMClientError, LLMReply
from agents.da_rule_impact_ai import (
    AI_SHORTLIST,
    COULD_NOT_CHECK,
    HOW_AI,
    MODULE_TEXT_LIMIT,
    NO_INDEX_NOTE,
    ai_check_rule,
    build_prompt,
    coverage_line,
    read_answer,
)
from agents.da_search_index import IndexNotBuiltError
from pydantic_classes.da_discovery_models import SearchHit

RULE = {
    "rule_id": "CV-PY-099", "title": "No raw SQL", "why": "Injection risk.",
    "bad_example": "cursor.execute(a + b)", "good_example": "cursor.execute(q, args)",
}


class StubIndex:
    """Gives back the same modules in a fixed order, as a meaning search would."""

    def __init__(self, paths):
        self.paths = paths
        self.queries = []

    def search(self, query, mode, filters, top_k):
        self.queries.append((query, mode, top_k))
        return [
            SearchHit(source_path=p, kind="code", score=0.5, mode="meaning") for p in self.paths
        ]


class ScriptedClient:
    """One reply per call, in order; an Exception in the list is raised."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return LLMReply(text=reply, provider="fake", model="fake-tester")


def yes(*lines):
    return json.dumps({"breaks": "yes", "lines": list(lines), "why": "x"})


def test_h8_two_yes_and_one_failed_call_never_becomes_no(make_settings):
    modules = {"a.py": "x\ny\n", "b.py": "x\n", "c.py": "x\n", "d.py": "x\n"}
    client = ScriptedClient([yes(2), LLMClientError("down"), yes(1), '{"breaks": "no"}'])

    result = ai_check_rule(
        make_settings(), RULE, modules, StubIndex(list(modules)), client=client
    )

    assert [(m["module"], m["lines"]) for m in result["modules"]] == [("a.py", [2]), ("c.py", [1])]
    assert result["could_not_check"] == ["b.py"]
    assert result["how"] == HOW_AI and COULD_NOT_CHECK == "Could not check"
    assert result["checked"] == 4 and result["total"] == 4


def test_an_unreadable_reply_is_could_not_check(make_settings):
    result = ai_check_rule(
        make_settings(), RULE, {"a.py": "x\n"}, StubIndex(["a.py"]),
        client=ScriptedClient(["not json at all"]),
    )

    assert result["could_not_check"] == ["a.py"] and result["modules"] == []


def test_the_shortlist_is_capped_and_skips_unread_modules(make_settings):
    modules = {f"m{n}.py": "x\n" for n in range(40)}
    index = StubIndex(["gone.py", *modules])
    client = ScriptedClient(['{"breaks": "no"}'] * 40)

    result = ai_check_rule(make_settings(), RULE, modules, index, client=client)

    assert result["checked"] == AI_SHORTLIST == len(client.prompts)
    assert result["total"] == 40
    assert index.queries[0][1] == "meaning"
    assert "No raw SQL" in index.queries[0][0]
    assert coverage_line(25, 40) == (
        "AI checked the 25 most likely of 40 modules; the others were not checked."
    )


def test_the_prompt_numbers_lines_cuts_the_text_and_keeps_markers_as_text():
    text = "{{rule_id}}\n" + "y = 1\n" * 5000

    prompt = build_prompt(RULE, text)

    assert "1: {{rule_id}}" in prompt  # a marker inside the code is not filled in
    assert "CV-PY-099 No raw SQL" in prompt
    assert len(prompt) < MODULE_TEXT_LIMIT + 2000


def test_stop_ends_the_check_cleanly(make_settings):
    modules = {"a.py": "x\n", "b.py": "x\n"}
    client = ScriptedClient([yes(1), yes(1)])

    result = ai_check_rule(
        make_settings(), RULE, modules, StubIndex(list(modules)), client=client,
        stop=lambda: len(client.prompts) >= 1,
    )

    assert result["checked"] == 1


def test_no_index_gives_a_note_and_no_rows(make_settings):
    class Broken:
        def search(self, *args):
            raise IndexNotBuiltError("build it")

    result = ai_check_rule(
        make_settings(), RULE, {"a.py": "x\n"}, Broken(), client=ScriptedClient([])
    )

    assert result["note"] == NO_INDEX_NOTE and result["checked"] == 0


def test_read_answer_keeps_only_real_line_numbers():
    answer = read_answer('Sure: {"breaks": "unsure", "lines": [3, "x", -1, 3, 7]}')

    assert answer == {"breaks": "unsure", "lines": [3, 7]}
    assert read_answer('{"breaks": "maybe"}') is None


def test_a_missing_index_gives_the_note(make_settings):
    result = ai_check_rule(make_settings(), RULE, {"a.py": "x"}, None, client=ScriptedClient([]))

    assert result["note"] == NO_INDEX_NOTE and result["checked"] == 0
