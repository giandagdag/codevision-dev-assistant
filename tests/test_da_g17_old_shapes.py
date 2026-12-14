"""Fix G17 Z6 (G17-19): data saved before G17 still loads. Green on untouched source. How each shape
OPENS under the new screens is asserted in the step that builds it (choices card: step 5;
Handoff and Refine rows: steps 6 and 8)."""

import pytest

from agents import da_refine_flow as rflow
from pydantic_classes.da_approach_models import ApproachState
from pydantic_classes.da_handoff_models import HandoffState
from tests.da_old_shapes import (
    old_choices_approach_state,
    old_handoff_state,
    restore_picker_with_untested_edits,
)

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.mark.parametrize(
    "step", ["h_start", "h_blocked_findings", "h_checking", "h_blocked_folder"]
)
def test_an_old_handoff_state_still_loads(step):
    state = HandoffState.model_validate(old_handoff_state(step))

    assert state.step == step and state.revision == 2


def test_an_old_approach_state_at_choices_loads_with_both_choices_and_no_answers():
    state = ApproachState.model_validate(old_choices_approach_state("CVDA-2026-0001"))

    assert state.step == "choices" and len(state.pending_choices) == 2


def test_rescanned_edits_that_wait_are_still_read(make_settings):
    settings = make_settings()
    request_id, _ = restore_picker_with_untested_edits(settings)

    assert rflow.get_edit_view(settings, request_id).changed
