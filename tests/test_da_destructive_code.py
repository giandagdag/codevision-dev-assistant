"""Fix G10 step 15: retiring a named code file is destructive work with the P5 path (S3, G10-19),
the zone rename keeps old names readable, and no plan can carry a delete action (S4)."""

import json
from datetime import UTC, datetime
from typing import get_args

import pytest

from agents.da_destructive import (
    DESTRUCTIVE_ZONE,
    OLD_DESTRUCTIVE_ZONE,
    Q_BACKUP,
    Q_NAMES,
    zone_key,
)
from agents.da_llm_client import LLMReply
from agents.da_rule_conflicts import _rule_exists
from agents.da_safety_gate import KIND_DESTRUCTIVE, KIND_NONE, scan
from agents.da_understand_flow import create_understand_request, submit_form
from db_table_functions.db_tbl_da_understand import get_session
from pydantic_classes import da_approach_models, da_workspace_models
from pydantic_classes.da_rulebook_models import FlagReviewZone
from tests.da_play import ANSWERS

T0 = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)
RETIRE = "Retire old_limits_export.py, replaced by the new export"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (RETIRE, KIND_DESTRUCTIVE),
        ("Remove the file `old_limits_export.py`", KIND_DESTRUCTIVE),
        ("Decommission legacy_report.sql next month", KIND_DESTRUCTIVE),
        ("Delete the old module helpers.py", KIND_DESTRUCTIVE),
        ("Remove the import of helpers.py from main.py", KIND_NONE),  # not the file itself
        ("Add a column to export.py", KIND_NONE),
        ("Retire the old export", KIND_NONE),  # no named code file
    ],
)
def test_s3_a_retire_verb_next_to_a_named_code_file_is_destructive(text, kind):
    assert scan(text).kind == kind


@pytest.mark.usefixtures("published_rulebook")
class TestG1019:
    class _Retire:
        """A reply that already holds the four items for retiring one named file."""

        model = "m"

        def complete(self, prompt, system=None):
            reply = {
                "updates": {
                    "title": "Retire the old limits export",
                    "objective": "Remove old_limits_export.py after a backup",
                    "reason": "The new export replaces it",
                    "current_behaviour": "Two exports run side by side",
                    "expected_behaviour": "Only the new export runs",
                    "inputs": "None",
                    "outputs": "A backup copy",
                    "functional_flow": ["Save a backup copy", "Remove the file"],
                    "in_scope": ["File old_limits_export.py"],
                },
                "ambiguities": [],
                "hint": "",
                "acceptance_criteria": [
                    {"kind": "success", "given": "The file exists", "when": "The retirement runs",
                     "then": "A backup copy is saved before the file is removed"},
                ],
            }
            return LLMReply(text=json.dumps(reply), provider="fake", model="m")

    def test_retiring_a_named_module_with_a_backup_continues_and_is_flagged(self, make_settings):
        settings = make_settings()
        view = create_understand_request(settings, RETIRE, now=T0)
        answers = ["The new export replaces it", *ANSWERS[1:], ""]

        view = submit_form(
            settings, view.request.request_id, answers, view.revision, self._Retire(), T0
        )

        session = get_session(settings.db_path, view.request.request_id)
        assert view.request.status != "STOPPED"
        assert session.record.destructive  # so the zone and the senior reviewer follow
        assert not session.needs_senior and not session.record.open_items


def test_the_questions_say_modules_too():
    assert "modules" in Q_NAMES and "backup" in Q_BACKUP


def test_old_zone_name_reads_as_the_new_one(seed_rulebook):
    assert zone_key(OLD_DESTRUCTIVE_ZONE) == DESTRUCTIVE_ZONE == "Destructive change (data or code)"
    assert zone_key("Login") == "Login"
    assert [z.name for z in seed_rulebook.policy.flag_review_zones][-1] == DESTRUCTIVE_ZONE
    old = FlagReviewZone(name=OLD_DESTRUCTIVE_ZONE, description="d", examples=["e"],
                         path_patterns=["*x*"])  # fmt: skip
    old_book = seed_rulebook.model_copy(update={
        "policy": seed_rulebook.policy.model_copy(update={"flag_review_zones": [old]})
    })  # fmt: skip

    assert _rule_exists(f"ZONE:{DESTRUCTIVE_ZONE}", old_book)
    assert _rule_exists(f"ZONE:{OLD_DESTRUCTIVE_ZONE}", seed_rulebook)


def test_s4_no_file_plan_can_carry_a_delete_action():
    """The write job only writes: a plan file is created or modified, never deleted."""
    assert set(get_args(da_approach_models.FileAction)) == {"create", "modify"}
    action = da_workspace_models.FileRow.model_fields["action"].annotation
    assert set(get_args(action)) == {"create", "modify"}
