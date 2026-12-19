"""Fix G26 B2: a `# Targets:` comment in a code test method moves into its docstring.

No AI and no internet. The reply shape is the one from the 15 Dec log (names changed)."""

import json

import pytest

from agents import da_build_agent as agent
from agents import da_code_tests as code_tests
from pydantic_classes.da_build_models import Contract
from tests.da_build_play import make_context

BUILD_NEW = Contract.model_validate(
    json.loads(agent.scripted_build_reply(f"{agent.CONTRACT_MARKER}\n"))
)
PATH = BUILD_NEW.files[0].path
NAME = BUILD_NEW.files[0].items[0].name
MODULE = PATH.removeprefix("src/").removesuffix(".py").replace("/", ".")


def _reply(path: str = PATH, count: int = 3) -> str:
    lines = ["import unittest", f"from {MODULE} import {NAME}", "from da_evidence import evidence",
             "", "", "class Checks(unittest.TestCase):"]  # fmt: skip
    for n in range(1, count + 1):
        lines += [
            f"    def test_c{n}_case_{n}(self):",
            f'        """Checks case {n}."""',
            f'        evidence(self, "callable", "{NAME}", True, callable({NAME}))',
            f"        self.assertTrue(callable({NAME}))",
            f"        # Targets: {path}:{NAME} case {n} is checked",
            "",
        ]
    return "\n".join(lines)


def _reply_no_docstring() -> str:
    return _reply().replace('        """Checks case 1."""\n', "")


@pytest.fixture
def context(seed_rulebook):
    return make_context(seed_rulebook)


def test_the_comment_form_is_moved_into_the_docstring_and_then_accepted(seed_rulebook):
    moved = code_tests.move_targets_comments(_reply())

    assert "# Targets:" not in moved
    assert f"Targets: {PATH}:{NAME} case 2 is checked" in moved
    assert code_tests.find_code_test_problems(moved, BUILD_NEW, seed_rulebook.policy) == []
    # the saved source keeps the targets where `targets_of` reads them (section 2)
    assert code_tests.targets_of(moved)["C-3"] == f"{PATH}:{NAME} case 3 is checked"


def test_the_comment_form_is_refused_today_without_the_move(seed_rulebook):
    found = code_tests.find_code_test_problems(_reply(), BUILD_NEW, seed_rulebook.policy)

    assert len(found) == 3 and all("needs a docstring line 'Targets:" in p for p in found)


def test_a_method_without_a_docstring_gets_one(seed_rulebook):
    moved = code_tests.move_targets_comments(_reply_no_docstring())

    assert code_tests.find_code_test_problems(moved, BUILD_NEW, seed_rulebook.policy) == []


def test_a_comment_naming_a_file_outside_the_contract_is_still_refused(seed_rulebook):
    moved = code_tests.move_targets_comments(_reply(path="src/agents/other.py"))

    found = code_tests.find_code_test_problems(moved, BUILD_NEW, seed_rulebook.policy)

    assert any("is not a file of the contract" in p for p in found)


def test_a_docstring_target_and_other_comments_are_left_alone():
    text = _reply().replace("# Targets:", "# Note:")

    assert code_tests.move_targets_comments(text) == text
    assert code_tests.move_targets_comments("def (:") == "def (:"  # unreadable stays as it is


def test_write_code_tests_returns_the_moved_text(context, seed_rulebook):
    class Client:
        def complete(self, prompt):
            return type("R", (), {"text": _reply(), "provider": "fake", "model": "m"})()

    result = code_tests.write_code_tests(Client(), context, BUILD_NEW, {PATH: "x = 1\n"})

    assert result.ok and result.attempts == 1 and "# Targets:" not in result.value


def test_the_prompt_and_the_retry_note_teach_the_docstring_form(context):
    prompt = code_tests.build_code_tests_prompt(context, BUILD_NEW, {PATH: "x = 1\n"})
    note = agent._retry_note(["x"], code_tests.RETRY_EXAMPLE)

    assert "Put Targets inside the docstring, not as a comment." in prompt
    assert "def test_c1_" in note and 'Targets: ' in note
