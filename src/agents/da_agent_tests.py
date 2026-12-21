"""G30 Part 5: what the Tester is told about agent tests (T1) and the fake-model check (T2)."""

import re
from pathlib import Path

from agents.da_approach_checks import matches_any, normalise_path
from pydantic_classes.da_rulebook_models import Policy

GUIDE_FILE = Path(__file__).resolve().parent.parent / "data" / "da_agent_test_guide.md"


def has_agent_file(policy: Policy, paths: list[str]) -> bool:
    """True when the standard is on and the plan holds a workflow or step file."""
    patterns = [*policy.agent_workflow_files, *policy.agent_step_files]
    return policy.agent_standard_on and any(
        matches_any(normalise_path(p).lower(), patterns) for p in paths
    )


def agent_test_guide(policy: Policy, paths: list[str]) -> str:
    """The "Agent tests" section for the Tester prompts; "" when it does not apply."""
    if not has_agent_file(policy, paths):
        return ""
    values = {
        "result_keys": ", ".join(policy.agent_result_keys),
        "reserved_keys": ", ".join(policy.agent_reserved_keys),
        "llm_call": policy.agent_llm_call,
        "run_method": policy.agent_run_method,
        "synthesizer": policy.agent_synthesizer,
    }
    text = GUIDE_FILE.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"<<{key}>>", value)
    return "\n" + text


def fake_call_problems(text: str, llm_call: str) -> list[str]:
    """T2: the test file must `patch` the model call (`patch("a.b")` or `patch.object(a, "b")`)."""
    if not llm_call:
        return []
    name = llm_call.rpartition(".")[2]
    if re.search(rf"patch[\w.]*\s*\([^)]*{re.escape(name)}", text):
        return []
    return [f"Agent tests must fake {llm_call}, so tests never reach the real model."]
