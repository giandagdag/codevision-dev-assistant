"""Upgrade I step 10 (B3, B4, UI-8, UI-9): architecture warnings in Layer A, the Tester report, the
label and the Handoff summary. Warnings never fail a round and never use a repair round."""

import json

import pytest

from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents.da_arch_demo import DEMO_RULES
from agents.da_arch_scan import architecture_warnings, scan_key
from agents.da_handoff_summary import build_summary
from agents.da_llm_client import LLMReply
from agents.da_tester_flow import get_tester_view
from agents.da_tester_review import ARCH_HEADING, ARCH_PREFIX, compute_label
from db_table_functions.db_tbl_da_rulebook import publish_first_version
from layouts import da_tester_panel
from layouts.da_build_panel import ARCH_PASSED_TEXT, _layer_a_state
from pydantic_classes.da_build_models import (
    LABEL_READY,
    LABEL_WITH_WARNINGS,
    LayerAProblem,
    LayerAResult,
)
from pydantic_classes.da_handoff_models import SummaryFacts
from pydantic_classes.da_rulebook_models import ArchGatewayRule, ArchRules
from tests.conftest import SEED_PUBLISHED_AT
from tests.da_build_play import RecordingFactory, ready_with_workspace, rounds_of

CREATED = "src/agents/excel_processor.py"
WARNING = "line 1 uses json directly. Calls to json only through Loan store."

# --- the scan, as plain functions ---


def _rules(**changes) -> ArchRules:
    return DEMO_RULES.model_copy(update=changes)


def test_a_gateway_break_names_the_line_and_the_rule():
    files = {"services/pay.py": "import requests\n"}
    got = architecture_warnings(files, {}, DEMO_RULES, {"services/pay.py"})
    assert got == [
        ("W2", "services/pay.py", "line 1 uses requests directly. Calls to requests only "
         "through Partner link.")
    ]


def test_the_gateway_component_itself_may_call_it():
    files = {"links/pay.py": "import requests\n"}
    assert architecture_warnings(files, {}, DEMO_RULES, {"links/pay.py"}) == []


def test_a_layer_break_and_an_allowed_call():
    files = {
        "screens/a.py": "import data.store\n",
        "services/b.py": "import data.store\n",
        "data/store.py": "X = 1\n",
    }
    got = architecture_warnings(files, {}, DEMO_RULES, set(files))
    assert got == [
        ("W1", "screens/a.py", "line 1 calls Loan store, but L0 to L2 is not an allowed call.")
    ]


def test_a_chosen_component_beats_the_path_pattern():
    files = {"misc/a.py": "import requests\n"}
    assert architecture_warnings(files, {}, DEMO_RULES, {"misc/a.py"})  # Not placed: a break
    chosen = {"misc/a.py": "Partner link"}
    assert architecture_warnings(files, chosen, DEMO_RULES, {"misc/a.py"}) == []


def test_only_the_named_files_are_reported_and_no_rules_gives_none():
    files = {"services/a.py": "import requests\n", "services/b.py": "import requests\n"}
    got = architecture_warnings(files, {}, DEMO_RULES, {"services/b.py"})
    assert [key for _, key, _ in got] == ["services/b.py"]
    assert architecture_warnings(files, {}, ArchRules(), set(files)) == []


def test_a_src_planned_file_importing_a_reference_module_is_resolved():
    assert scan_key("src/agents/x.py") == "agents/x.py"
    files = {"screens/a.py": "import data.store\n", "data/store.py": "X = 1\n"}
    chosen = {scan_key("src/screens/a.py"): "Loan screen"}
    files[scan_key("src/screens/a.py")] = "import data.store\n"
    got = architecture_warnings(files, chosen, DEMO_RULES, {"screens/a.py"})
    assert got and got[0][1] == "screens/a.py"


# --- the models, the label and the screens ---


def test_a_layer_a_result_with_warnings_is_still_ok_and_old_data_loads():
    result = LayerAResult(warnings=[LayerAProblem(code="W2", path="a.py", text="x")])
    assert result.ok and len(result.warnings) == 1
    assert LayerAResult.model_validate({"problems": []}).warnings == []


def test_the_layer_a_box_says_passed_with_warnings_in_yellow():
    warn = LayerAProblem(code="W2", path="a.py", text="x")
    assert _layer_a_state(LayerAResult(warnings=[warn])) == (
        ARCH_PASSED_TEXT.format(count=1),
        "yellow",
    )
    assert _layer_a_state(LayerAResult()) == ("Passed", "green")


def test_an_architecture_line_makes_the_label_ready_with_warnings_never_worse():
    line = f"{ARCH_PREFIX}a.py: x"
    assert compute_label([], [line], "done", 1, []) == LABEL_WITH_WARNINGS
    assert compute_label([], [], "done", 1, []) == LABEL_READY


def _facts(**changes) -> SummaryFacts:
    return SummaryFacts(
        request_id="CVDA-2026-0001", summary="Add a limit", tester_label="Ready", **changes
    )


def test_the_handoff_summary_lists_architecture_warnings_only_when_there_are_some():
    without = build_summary(_facts(), 4000)
    assert "Architecture warnings" not in without
    with_one = build_summary(_facts(architecture_warnings=["a.py: x"]), 4000)
    assert "Architecture warnings (accepted risks):\n- a.py: x" in with_one


# --- UI-8 end to end: a gateway break, no repair round, Layer B runs ---


@pytest.fixture
def settings(make_settings):
    return make_settings()


class _AddsAnImport:
    """The scripted Generator, except the new file starts with `import json` (the break)."""

    def __init__(self):
        self.factory = RecordingFactory()

    def __call__(self, settings, role):
        real = self.factory(settings, role)

        class Wrapped:
            model = real.model

            def complete(self, prompt, system=None):
                reply = real.complete(prompt, system)
                if reply.text.startswith('"""Read the sheets'):
                    text = "import json\n" + reply.text
                    return LLMReply(text=text, provider="fake", model=real.model)
                return reply

        return Wrapped()


def _publish(settings, seed_rulebook, rules):
    charter = seed_rulebook.charter.model_copy(update={"arch_rules": rules})
    publish_first_version(
        settings.db_path,
        seed_rulebook.model_copy(update={"charter": charter}),
        "admin-0001",
        "v1",
        now=SEED_PUBLISHED_AT,
    )


def _run(settings, monkeypatch, factory, placed):
    request_id, _ = ready_with_workspace(settings)
    if placed:
        monkeypatch.setattr(
            loop, "resolved_placements",
            lambda approach, state, rules, policy, new: dict.fromkeys(
                [i.path for i in approach.plan.files], "Loan service"
            ),
        )
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id, factory) == "done"
    return request_id


def test_ui_8_a_gateway_break_warns_without_a_repair_round(settings, seed_rulebook, monkeypatch):
    rules = _rules(gateway_rules=[ArchGatewayRule(external="json", component="Loan store")])
    _publish(settings, seed_rulebook, rules)
    request_id = _run(settings, monkeypatch, _AddsAnImport(), placed=True)

    rounds = rounds_of(settings, request_id)
    assert rounds and all(r.layer_a.ok for r in rounds)  # a warning never fails Layer A
    assert all(r.layer_b is not None for r in rounds)  # Layer B ran every round
    last = rounds[-1].layer_a.warnings
    assert [(w.code, w.path, w.text) for w in last] == [("W2", CREATED, WARNING)]

    view = get_tester_view(settings, request_id)
    assert f"{ARCH_PREFIX}{CREATED}: {WARNING}" in view.review.zone_warnings
    assert view.label in (LABEL_WITH_WARNINGS,)
    blocks = da_tester_panel.tester_report(view, False)
    text = json.dumps([b.to_plotly_json() for b in blocks], default=str)
    assert ARCH_HEADING in text and WARNING in text
    assert f"{ARCH_PREFIX}" not in text  # the heading carries it, not the loose prefix


def test_ui_9_the_same_build_with_no_rules_has_no_warnings_and_the_same_rounds(
    settings, seed_rulebook, monkeypatch
):
    _publish(settings, seed_rulebook, ArchRules())
    request_id = _run(settings, monkeypatch, _AddsAnImport(), placed=False)
    rounds = rounds_of(settings, request_id)
    assert all(not r.layer_a.warnings for r in rounds)
    view = get_tester_view(settings, request_id)
    assert not [w for w in view.review.zone_warnings if w.startswith(ARCH_PREFIX)]
