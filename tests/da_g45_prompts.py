"""Fix G45: every prompt of the app, built from made-up data. Nothing here calls an AI.

Each text of a person, a document, a code file or an earlier AI reply goes through `t`. So a test
can put something in all of them at once: `build("safety", " MARK")` gives the safety prompt in
which every such text ends with MARK. Texts that stay outside the information lines on purpose
(exceptions, rule notes, accepted advice, the short one-line values) are not marked.

`tests/data/da_g45_before.json` holds these prompts from the code before G45. A later fix that
changes a prompt on purpose saves the file again with `save_before()`."""

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from agents import da_admin_tagger as tagger
from agents import da_advisor_agent as advisor
from agents import da_approach_agent as approach
from agents import da_build_agent as build_agent
from agents import da_capability_suggest as areas
from agents import da_code_judge as judge
from agents import da_code_tests as code_tests
from agents import da_discover_agent as discover
from agents import da_enhance_agent as enhance
from agents import da_refine_agent as refine
from agents import da_rule_check_agent as rule_check
from agents import da_rule_impact_ai as rule_impact
from agents import da_safety_check as safety
from agents import da_tester_agent as tester
from agents import da_tester_review as review
from agents import da_understand_agent as understand
from agents.da_advice_reword import new_wording
from agents.da_advisor_checks import HowMatch
from agents.da_approach_checks import CHANGE
from agents.da_gap_answer import plain_gap_answer
from agents.da_llm_client import LLMReply
from agents.da_merge_criteria import propose_merge
from agents.da_refine_lanes import LANE_LABELS
from agents.da_refine_merge import marker_text
from agents.da_test_expectations import reason_for_writer
from agents.da_understand_assume import AssumeError, ask_assumptions
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_approach_models import ApproachDecision
from pydantic_classes.da_build_models import Contract, LayerBResult, TestOutcome
from pydantic_classes.da_enhance_models import ImpactResult, ImpactRow, SafetyCase, SafetyNet
from pydantic_classes.da_request_record_models import Decision, MustNotChange
from pydantic_classes.da_rule_conflict_models import Gap
from pydantic_classes.da_rulebook_models import GoldenExample
from pydantic_classes.da_tester_models import Finding
from tests.da_approach_samples import sample_discovery, sample_record
from tests.da_build_play import CREATE, MODIFY, make_approach, make_cases

BEFORE_FILE = Path(__file__).resolve().parent / "data" / "da_g45_before.json"
NOW = datetime(2026, 12, 28, tzinfo=UTC)
TARGET = "src/agents/limits_expiry_report.py"
HIS_LINES = marker_text([(1, 2)])
Text = Callable[[str], str]

# Fields that the app fills with an ID, a fixed word or a name it has checked, and the three kinds
# of lines that stand outside on purpose. Marking them would test something the app never does.
KEEP = {
    "request_id", "id", "kind", "output_consumer", "functions_in_scope", "exceptions", "rule_notes",
    "advice_notes", "test_id", "criterion_id", "source", "path", "action", "decision", "name",
    "args", "error_contract", "cli_output", "confidence", "mode", "search_provider",
    "summary_source", "severity", "finding_id", "cites", "made_by", "result", "expected_to_change",
}  # fmt: skip


class Keeper:
    """A client that keeps the prompts and gives a reply nobody can use."""

    model = "keeper"

    def __init__(self):
        self.prompts: list[str] = []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        return LLMReply(text="{}", provider="stub", model=self.model)


def marked(value, t: Text):
    """The same data with `t` over every text in it. Not checked against the length limits again."""
    if isinstance(value, str):
        return t(value) if value else value
    if isinstance(value, list):
        return [marked(item, t) for item in value]
    if isinstance(value, BaseModel):
        fields = {n: getattr(value, n) for n in type(value).model_fields if n not in KEEP}
        return value.model_copy(update={n: marked(v, t) for n, v in fields.items()})
    return value


def the_record(t: Text):
    record = sample_record().model_copy(
        update={
            "functional_flow": ["Read the file"],
            "in_scope": ["The upload screen"],
            "out_of_scope": ["Old file types"],
            "decisions": [
                Decision(question="Which files?", choice="Only .xlsx files", decided_at=NOW)
            ],
            "exceptions": ["RX-1: CV-PY-001 allowed for AC-1, approved by Sam, old screen"],
            "rule_notes": ["Prefer short names"],
            "advice_notes": ["AV-1: kept csv over json for AC-2 (no rule)"],
            "output_consumer": "program",
        }
    )
    # A pair with an exact result, so that the required results block is there.
    first = record.acceptance_criteria[0].model_copy(
        update={"when": f"validate('{t('a.csv')}') is called", "then": "it returns False"}
    )
    criteria = [first, *record.acceptance_criteria[1:]]
    return marked(record.model_copy(update={"acceptance_criteria": criteria}), t)


def the_enhance_record(t: Text):
    return the_record(t).model_copy(
        update={
            "kind": "enhance",
            "targets": [t(TARGET)],
            "today": t("It shows the days left."),
            "functions_in_scope": ["days_left"],
            "must_not_change": [MustNotChange(id="NC-1", text="x").model_copy(
                update={"text": t("Days left never goes below zero")}
            )],
        }
    )  # fmt: skip


def the_decisions(t: Text):
    made = ApproachDecision(
        question="Where does it live?", choice="Existing screen", custom=True, decided_at=NOW
    )
    return [marked(made, t)]


def the_approach(t: Text):
    return marked(make_approach(), t).model_copy(update={"decisions": the_decisions(t)})


def the_contract(t: Text) -> Contract:
    def item(name, args):
        return {
            "name": name, "kind": "function", "args": args, "summary": "Does the work.",
            "error_contract": "raises ValueError", "cli_output": "",
        }  # fmt: skip

    made = Contract.model_validate(
        {"files": [{"path": CREATE, "items": [item("read_sheets", ["book"])]},
                   {"path": MODIFY, "items": [item("validate", ["path"])]}]}
    )  # fmt: skip
    return marked(made, t)


def the_code(t: Text) -> str:
    return f'def validate(path):\n    """{t("Checks the file name.")}"""\n    return True\n'


def the_program(t: Text) -> dict[str, str]:
    return {
        TARGET: (
            f'def days_left(expiry_day, today_day):\n    """{t("Days left.")}"""\n'
            "    return expiry_day - today_day\n\n\n"
            "def format_expiry(day):\n    return str(day)\n"
        )
    }


def the_impact(t: Text) -> list[ImpactRow]:
    row = ImpactRow(
        caller_path="src/layouts/limits_screen.py", caller_function="show", line=7,
        function_in_scope="days_left", kind="direct",
    )  # fmt: skip
    return [marked(row, t)]


def the_cases(t: Text):
    return marked(make_cases(3), t)


def build_context(t: Text) -> build_agent.BuildContext:
    book = the_rulebook()
    example = GoldenExample(title="Model", code="x = 1", why="Short.", program_type="Utility")
    return build_agent.BuildContext(
        charter=book.charter, record=the_record(t), approach=the_approach(t), cases=the_cases(t),
        policy=book.policy,
        golden_examples=(example.model_copy(
            update={"title": t("A short model"), "code": t("x = 1"), "why": t("It is short.")}
        ),),
    )  # fmt: skip


def refine_context(t: Text) -> refine.RefineContext:
    book = the_rulebook()
    finding = Finding(
        finding_id="F-1", check=5, severity="should_fix", file=CREATE, line=1, quote="x",
        cites="AC-1", message="Too much was built.",
    )  # fmt: skip
    return refine.RefineContext(
        charter=book.charter, record=the_record(t), approach=the_approach(t), cases=the_cases(t),
        policy=book.policy, label="Ready with warnings", findings=[marked(finding, t)],
        senior_guidance=t("Use the batch limit."),
    )  # fmt: skip


def the_rulebook():
    return load_rulebook_file(SEED_RULEBOOK_FILE)


# --- the prompts of `src/data` ---


def _understand(t: Text) -> str:
    book = the_rulebook()
    return understand.build_prompt(
        "What should change?", t("Accept Excel files"), the_record(t), book.charter, 1,
        decided=[t("Which files? -> .xlsx")], queued=[t("Are hidden sheets read?")],
        rules_text="Constraints:\n- Keep it simple",
    )  # fmt: skip


def _advisor(t: Text) -> str:
    matches = [HowMatch(t("csv"), "format", "AC-1")]
    return advisor.build_prompt(the_record(t), the_rulebook(), matches)


def _advice_reword(t: Text, asked: str = "xlsx", suggest: str = "json") -> str:
    client = Keeper()
    item = AdviceItem(about="DD-1", asked=asked, suggest=suggest)
    new_wording(None, the_record(t), item, client)
    return client.prompts[0]


def _merge_criteria(t: Text) -> str:
    client = Keeper()
    gap = Gap("no file", "What then?", t("Given no file, when it is sent, then an error is shown"))
    propose_merge(None, "CVDA-2026-0001", gap, the_record(t).acceptance_criteria, "", client)
    return client.prompts[0]


def _discover(t: Text) -> str:
    return discover.build_prompt(
        the_record(t), marked(sample_discovery().hits, t), hint=t("batching helper")
    )


def _approach(t: Text) -> str:
    book = the_rulebook()
    found = marked(sample_discovery(), t).model_copy(
        update={"impact": ImpactResult(rows=the_impact(t))}
    )
    net_case = SafetyCase(id="S-1", today_behaviour="It counts down.", function="days_left")
    return approach.build_prompt(
        CHANGE,
        approach.ApproachContext(
            charter=book.charter, record=the_enhance_record(t), discovery=found, policy=book.policy,
            previous=the_approach(t), decisions=the_decisions(t),
            change_text=t("Also log the skipped sheets"), net_cases=[marked(net_case, t)],
            senior_guidance=t("Use the batch limit."), background=t("The agent has two files."),
        ),
    )  # fmt: skip


def _test_case(t: Text) -> str:
    return tester.build_case_prompt(
        the_record(t), the_decisions(t), the_cases(t), t("an empty sheet is rejected")
    )


def _build_tests(t: Text) -> str:
    client = Keeper()
    again = reason_for_writer({"test_t1_ac1_x": [t("Done now")]})
    build_agent.write_tests(client, build_context(t), the_contract(t), again)
    return client.prompts[0]


def _build_code(t: Text) -> str:
    return build_agent.build_code_prompt(
        build_context(t), the_contract(t), MODIFY, "modify", 2, t("import unittest"), the_code(t),
        t("T-2 failed: it returned True"), HIS_LINES, t("Use the batch limit."),
    )  # fmt: skip


def _build_judge(t: Text) -> str:
    client = Keeper()
    failed = TestOutcome(name="test_c1_empty_name", result="fail", message=t("it returned True"))
    judge.judge_code_tests(
        client, build_context(t), {MODIFY: the_code(t)}, t("import unittest"), [("C-1", failed)]
    )
    return client.prompts[0]


def _tester_review(t: Text) -> str:
    book = the_rulebook()
    return review.build_review_prompt(
        review.ReviewInput(
            charter=book.charter, rules=book.rules, record=the_record(t), approach=the_approach(t),
            cases=the_cases(t), policy=book.policy,
            layer_b=LayerBResult(tests=[TestOutcome(name=t("test_other"), result="pass")]),
            code={MODIFY: the_code(t)}, start_texts={}, planned_paths=[MODIFY], round=2,
            senior_guidance=t("Use the batch limit."),
        )
    )  # fmt: skip


def _safety_net_fix(t: Text) -> str:
    case = SafetyCase(id="S-1", today_behaviour="It counts down.", function="days_left")
    net = SafetyNet(cases=[marked(case, t)], test_code=t("import unittest"))
    return enhance.build_net_fix_prompt(
        the_enhance_record(t), the_program(t), the_impact(t), the_rulebook().policy, net,
        t("S-1 failed"), ["S-2"], t("Zero days is fine"),
    )  # fmt: skip


def _refine_repro(t: Text) -> str:
    return refine.build_repro_prompt(
        the_record(t), the_contract(t), the_cases(t), "AC-2", "T-10", t("It crashes."),
        own_test=True,
    )  # fmt: skip


def _today(t: Text) -> str:
    return enhance.build_today_prompt(
        "Modernise.", t("Fix the date"), the_program(t), 10**9, t("The agent has two files.")
    )[0]


RULE = {
    "rule_id": "CV-PY-099", "title": "No raw SQL", "why": "Safety.", "bad_example": "run(sql)",
    "good_example": "run(sql, values)",
}  # fmt: skip


def _merge(t: Text) -> str:
    group = areas.NamedGroup("Limits", "", ("a.py",), "high", ("src",), 1, 0)
    named = [replace(group, name=t("Limits")), replace(group, description=t("Rates of a loan"))]
    return areas._merge_prompt(named)


# --- the prompts written in Python (F5) ---


def _gap_answer(t: Text) -> str:
    client = Keeper()
    plain_gap_answer(None, t("no file"), t("What then?"), t("show an error"), client)
    return client.prompts[0]


def _assumptions(t: Text) -> str:
    client = Keeper()
    try:
        ask_assumptions(client, [t("Are hidden sheets read?")], the_record(t))
    except AssumeError:
        pass  # the reply is not usable, only the prompt counts here
    return client.prompts[0]


def _describe(t: Text) -> str:
    return refine.build_describe_prompt(
        refine_context(t), [t("T-2: it returned True")], [t("You: it is broken")]
    )


# Named after the file: safety is `da_safety_prompt.md`.
FILE_PROMPTS: dict[str, Callable[[Text], str]] = {
    "safety": lambda t: safety.build_prompt(t("Add Excel upload")),
    "understand": _understand,
    "rule_check": lambda t: rule_check.build_prompt(
        the_record(t), the_rulebook(), (t("no file"), t("an empty sheet"))
    ),
    "advisor": _advisor,
    "advice_reword": _advice_reword,
    "merge_criteria": _merge_criteria,
    "discover": _discover,
    "test_plan": lambda t: tester.build_plan_prompt(the_record(t), the_decisions(t)),
    "test_case": _test_case,
    "approach": _approach,
    "build_contract": lambda t: build_agent.build_contract_prompt(
        build_context(t), {MODIFY: the_code(t)}
    ),
    "build_tests": _build_tests,
    "build_code": _build_code,
    "build_code_tests": lambda t: code_tests.build_code_tests_prompt(
        build_context(t), the_contract(t), {MODIFY: the_code(t)}
    ),
    "build_judge": _build_judge,
    "tester_review": _tester_review,
    "safety_net": lambda t: enhance.build_net_prompt(
        the_enhance_record(t), the_program(t), the_impact(t), the_rulebook().policy
    ),
    "safety_net_fix": _safety_net_fix,
    "refine_lane": lambda t: refine.build_lane_prompt(refine_context(t), t("It crashes.")),
    "refine_repro": _refine_repro,
    "refine_revision": lambda t: refine.build_revision_prompt(refine_context(t), t("It crashes.")),
    "today": _today,
    "rule_impact": lambda t: rule_impact.build_prompt(RULE, the_code(t)),
    "tagger": lambda t: tagger.build_prompt(
        MODIFY, the_code(t), the_rulebook().policy.capabilities
    ),
    "group": lambda t: areas.build_group_prompt(["md/a.py"], {"md/a.py": t("Writes one file")}),
    "merge": _merge,
}
PYTHON_PROMPTS: dict[str, Callable[[Text], str]] = {
    "gap_answer": _gap_answer,
    "assumptions": _assumptions,
    "explain": lambda t: refine.build_explain_prompt(
        refine_context(t), t("It crashes."), LANE_LABELS
    ),
    "describe": _describe,
}
PROMPTS = FILE_PROMPTS | PYTHON_PROMPTS


def build(name: str, mark: str = "") -> str:
    """The prompt in which every text of a person, document, code or AI reply ends with `mark`."""
    return PROMPTS[name](lambda text: text + mark)


def save_before() -> None:
    texts = {name: build(name) for name in PROMPTS}
    BEFORE_FILE.write_text(json.dumps(texts, indent=1) + "\n", encoding="utf-8", newline="\n")
