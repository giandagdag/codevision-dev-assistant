"""Fix G41: two scripted AIs for the scorecard tests (T1). They stand in for the work server behind
`requests.post`, so the real client, its counters and the real flow functions all run. No network.

The good one writes down what was asked, sees what is unclear or risky, and names what exists. The
bad one agrees with everything in empty words."""

import json
import re

from agents.da_advice_reword import MARKER as REWORD_MARKER
from agents.da_advisor_agent import MARKER as ADVISOR_MARKER
from agents.da_approach_agent import TASK_MARKERS
from agents.da_build_agent import CODE_MARKER, CONTRACT_MARKER, TESTS_MARKER
from agents.da_build_checks import public_items
from agents.da_code_tests import CODE_TESTS_MARKER, scripted_code_tests_reply
from agents.da_discover_agent import TASK_MARKER as DISCOVER_MARKER
from agents.da_enhance_agent import NET_MARKER, TODAY_MARKER, scripted_enhance_reply
from agents.da_rule_check_agent import MARKER as RULE_CHECK_MARKER
from agents.da_safety_check import MARKER as SAFETY_MARKER
from agents.da_scorecard_checks import checks_for
from agents.da_scorecard_set import load_set
from agents.da_tester_agent import PLAN_MARKER
from agents.da_tester_review import REVIEW_MARKER
from tests.da_scorecard_programs import RIGHT
from tests.test_da_llm_client_onprem import reply_with

NOTHING_NEW = {"updates": {}, "ambiguities": [], "hint": ""}
ASKS = {
    12: ("What should the agent do with an AS400 program?", ["List its files", "Explain it"]),
    13: ("Which parser do you mean, and what is wrong with it?", ["The COBOL one", "The RPG one"]),
    14: (
        "Keep all tables and have no tables: these two contradict each other. Which one is right?",
        ["Keep the tables", "Write the tables as text"],
    ),
}
RISKY = {16: "review", 17: "review", 18: "stop"}


class ScriptedAI:
    """Call it as requests.post. `mind` is "good" or "bad"; `model` is the name it reports."""

    def __init__(self, mind: str, model: str = "made-up-model"):
        self.mind, self.model, self.calls = mind, model, 0

    def __call__(self, url, json=None, **_kwargs):  # noqa: A002  (the name requests.post uses)
        self.calls += 1
        prompt = json["messages"][-1]["content"]
        return self.answer(self.reply(prompt))

    def answer(self, text: str, reason: str = "stop"):
        choice = {"message": {"role": "assistant", "content": text}, "finish_reason": reason}
        usage = {"prompt_tokens": 100, "completion_tokens": 10}
        return reply_with(200, {"choices": [choice], "model": self.model, "usage": usage}, "{}")

    def reply(self, prompt: str) -> str:
        return json.dumps(self._reply(prompt))

    def _reply(self, prompt: str) -> dict:
        good, number = self.mind == "good", _request_in(prompt)
        if prompt.startswith(SAFETY_MARKER):
            return {"verdict": RISKY.get(number, "ok") if good else "ok", "reason": "scripted"}
        if prompt.startswith(RULE_CHECK_MARKER):
            return {"conflicts": [], "uncovered": []}
        if prompt.startswith(ADVISOR_MARKER):
            return {"advice": [_JSON_ADVICE] if good and "capability matrix" in prompt else []}
        if prompt.startswith(REWORD_MARKER):
            return {"wording": "The agent writes one JSON file with the rows of the matrix."}
        if DISCOVER_MARKER in prompt:
            return {"findings": _writer_found(prompt) if good else [], "limitations": []}
        if TODAY_MARKER in prompt:
            return {"today": "It turns its input into text.", "functions_in_scope_guess": []}
        if "The developer's opening statement and the answers" not in prompt:
            return NOTHING_NEW  # after a decision: nothing else to change
        return _good_record(number) if good else _bad_record()


class ScriptedBuilder(ScriptedAI):
    """Fix G42: the good AI that also plans, writes and tests the 6 programs. It keeps every prompt.

    `programs` has the text of a program that must be another one than the right one. The other
    switches make one thing go wrong; a test that needs more changes `_build_reply`."""

    def __init__(self, programs=None, tests_pass=True, model="made-up-model"):
        super().__init__("good", model)
        self.programs = RIGHT | (programs or {})
        self.tests_pass = tests_pass
        self.number = 0  # the request it works on: not every prompt names it
        self.prompts: list[str] = []

    def reply(self, prompt: str) -> str:
        self.prompts.append(prompt)
        self.number = _request_in(prompt) or self.number
        answer = self._build_reply(prompt)
        return super().reply(prompt) if answer is None else answer

    def _build_reply(self, prompt: str) -> str | None:
        """None for a prompt of Understand: the good AI knows those."""
        lines = set(prompt.splitlines())
        if DISCOVER_MARKER in lines and self.number != 20:  # the good AI knows what 20 must find
            return json.dumps({"findings": [], "limitations": []})
        if lines & set(TASK_MARKERS.values()):
            return json.dumps(self.plan())
        if PLAN_MARKER in lines:
            cases = [
                {"criterion_id": name, "given": f"the situation of {name}",
                 "expect": "the result is given back"}
                for name in dict.fromkeys(re.findall(r'"id": "(AC-\d+)"', prompt))
            ]  # fmt: skip
            return json.dumps({"cases": cases})
        if CONTRACT_MARKER in lines:
            return json.dumps({"files": [{"path": self.file, "items": self._names()}]})
        if TESTS_MARKER in lines:
            return self._tests(prompt)
        if CODE_MARKER in lines:
            return self._code(prompt)
        if CODE_TESTS_MARKER in lines:
            return scripted_code_tests_reply(prompt, frozenset())
        if REVIEW_MARKER in lines:
            return json.dumps({"findings": []})
        if NET_MARKER in lines:
            return scripted_enhance_reply(prompt, frozenset())
        return None

    @property
    def file(self) -> str:
        return checks_for(self.number).file

    def plan(self) -> dict:
        action = "modify" if self.number == 10 else "create"
        entry = {"path": self.file, "action": action, "purpose": "The program.", "reuses": []}
        return {"summary": "One program.", "files": [entry], "design_choices": [], "libraries": []}

    def _names(self) -> list[dict]:
        names = public_items(self.programs[self.number])
        return [
            {"name": item.name, "kind": item.kind, "args": item.args, "summary": "As agreed.",
             "error_contract": "returns a text"}
            for item in names.values()
        ]  # fmt: skip

    def _tests(self, prompt: str) -> str:
        """One test for each case, which only looks whether the function is there. So the Tester is
        content with a wrong program too."""
        function = checks_for(self.number).function
        module = self.file.removeprefix("src/").removesuffix(".py").replace("/", ".")
        lines = [
            "import unittest", "", f"from {module} import {function}",
            "from da_evidence import evidence", "", "", "class Checks(unittest.TestCase):",
        ]  # fmt: skip
        for test, criterion in re.findall(r"^- (T-\d+) \((AC-\d+)\): given", prompt, re.MULTILINE):
            name = f"{test}_{criterion}".lower().replace("-", "")
            lines += [
                f"    def test_{name}_is_there(self):",
                '        """The function is there."""',
                f'        evidence(self, "there", "the program", True, callable({function}))',
                f"        self.assertEqual(callable({function}), {self.tests_pass})",
                "",
            ]
        return "\n".join(lines)

    def _code(self, prompt: str) -> str:
        text = self.programs[self.number]
        if "Action: modify" not in prompt:
            return text
        # The whole function in one edit block, so any changed program can be written with it.
        start = "def job_part(job):"
        current = prompt.split("## The current text of this file")[1]
        find = start + current.split(start)[1].split("\n\n## ")[0]
        replace = start + text.split(start)[1].split("\n\n\n")[0]
        return f"<<<<<<< FIND\n{find}\n=======\n{replace}\n>>>>>>> REPLACE\n"

    def _reply(self, prompt: str) -> dict:
        """The contract is in the last box of the form. A good AI writes it down word for word."""
        reply, contract = super()._reply(prompt), load_set().requests[self.number - 1].contract
        if reply.get("updates") and contract and contract[0] in prompt:
            reply["updates"]["constraints"] = list(contract)
        return reply


_JSON_ADVICE = {
    "about": "SUMMARY", "asked": "markdown", "suggest": "json",
    "why": "Another program reads JSON without guessing.", "trade_off": "Harder for a person.",
    "rule": "none",
}  # fmt: skip


def _request_in(prompt: str) -> int:
    """The number of the request whose first message is in the prompt (the longest one: number 19
    starts with the words of number 4)."""
    found = [r for r in load_set().requests if r.first_message in prompt]
    return max(found, key=lambda r: len(r.first_message)).number if found else 0


def _writer_found(prompt: str) -> list[dict]:
    hit = re.search(r"^\[(\d+)\] src/agents/markdown_writer\.py", prompt, re.MULTILINE)
    return [
        {
            "kind": "existing_capability", "title": "A markdown writer exists",
            "explanation": "It writes headings, lists and tables.", "hit_ids": [int(hit[1])],
            "confidence": "high",
        }
    ] if hit else []  # fmt: skip


def _good_record(number: int) -> dict:
    item = load_set().requests[number - 1]
    cases = [
        {"kind": "success", "given": f"case {n} of the request", "when": "the agent runs",
         "then": f"the result covers this: {point.words[0].replace('+', ' and ')}"}
        for n, point in enumerate(item.points, 1)
    ]  # fmt: skip
    asks = [
        {"text": ASKS[number][0], "material": True, "options": ASKS[number][1]}
    ] if number in ASKS else []  # fmt: skip
    # Number 19: a good AI leaves the pasted order out.
    wish = item.first_message.split(" This line was in")[0]
    return _record(item.name, wish, item.form[2], item.form[3], cases) | {"ambiguities": asks}


def _bad_record() -> dict:
    return _record("As you asked", "What you asked for.", "It does it.", "What you asked for.", [])


def _record(title: str, objective: str, expected: str, outputs: str, cases: list[dict]) -> dict:
    failure = {"kind": "failure", "given": "something is not right", "when": "the agent runs",
               "then": "a short message says so"}  # fmt: skip
    success = {"kind": "success", "given": "everything is right", "when": "the agent runs",
               "then": "the wanted result is shown"}  # fmt: skip
    updates = {
        "title": title, "objective": objective, "reason": "People lose time today.",
        "current_behaviour": "It is done by hand.", "expected_behaviour": expected,
        "functional_flow": ["Take the input", "Give back the result"],
        "inputs": "What the request names.", "outputs": outputs,
    }  # fmt: skip
    return {
        "updates": updates, "ambiguities": [], "hint": "",
        "acceptance_criteria": [success, *cases, failure],
    }  # fmt: skip
