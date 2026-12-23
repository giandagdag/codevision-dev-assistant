"""Shared by the G31 tests: the made-up Harbour Loans folder, its agent list and its catalog.

PyYAML is not installed at home, so `ENTRIES` stands in for what the demo list file holds."""

from pathlib import Path

from pydantic_classes.da_rulebook_models import Capability

DEMO = Path(__file__).parent / "fixtures" / "harbour_agents"
DEMO_SRC = DEMO / "src"
LIST_FILE = "src/configs/harbour_agents.yaml"
ENTRIES = {"harbour_agents": {
    "RATE_LOOKUP": {"enabled": True, "module": "harbour_flows.rate.flow_lookup"},
    "RATE_CHECK": {"enabled": True, "module": "harbour_flows.rate.flow_check",
                   "needs": ["RATE_LOOKUP"]},
    "ANSWER_WRITER": {"enabled": True, "module": "harbour_flows.answer.flow_writer"},
    "OLD_FAULTY": {"enabled": True, "module": "harbour_flows.rate.flow_old"},
}}  # fmt: skip
CATALOG = [
    Capability(name="Rates", description="Made-up rates", named_senior="Lead",
               path_patterns=["harbour_flows/rate/*"]),
    Capability(name="Answers", description="Made-up answers", named_senior="Lead",
               path_patterns=["harbour_flows/answer/*"]),
]  # fmt: skip
