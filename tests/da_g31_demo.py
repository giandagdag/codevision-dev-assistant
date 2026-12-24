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
# Fix G38: the same list with descriptions, a step file in two agents' hands and one agent off.
G38_ENTRIES = {"harbour_agents": {
    "RATE_LOOKUP": {"enabled": True, "module": "harbour_flows.rate.flow_lookup",
                    "description": "Reads the made-up rate table\nand returns the rate.\n"},
    "RATE_CHECK": {"enabled": True, "module": "harbour_flows.rate.flow_check",
                   "description": "Checks a quoted rate against the table.",
                   "needs": ["ANSWER_WRITER"]},
    "ANSWER_WRITER": {"enabled": False, "module": "harbour_flows.answer.flow_writer",
                      "Description": "Writes the final answer."},
    "OLD_FAULTY": {"enabled": True, "module": "harbour_flows.rate.flow_old"},
}}  # fmt: skip


def demo_texts() -> dict[str, str]:
    """The workflow and step files of the demo by path, and the list file (its text is not read).
    `step_check.py` is also imported by ANSWER_WRITER here, so it belongs to two agents."""
    names = [*DEMO.glob("src/harbour_flows/*/flow_*.py"), *DEMO.glob("src/harbour_steps/*/*.py")]
    texts = {p.relative_to(DEMO).as_posix(): p.read_text(encoding="utf-8") for p in names}
    texts["src/harbour_flows/answer/flow_writer.py"] += (
        "\nfrom harbour_steps.rate import step_check\n")
    return texts | {LIST_FILE: "made up"}


CATALOG = [
    Capability(name="Rates", description="Made-up rates", named_senior="Lead",
               path_patterns=["harbour_flows/rate/*"]),
    Capability(name="Answers", description="Made-up answers", named_senior="Lead",
               path_patterns=["harbour_flows/answer/*"]),
]  # fmt: skip
