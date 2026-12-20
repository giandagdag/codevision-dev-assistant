"""Fix G28: "Change the criterion" takes a request from Approach back to Understand, before the
first build. This file holds the only code that uses the three moves in CRITERION_CHANGE_MOVES
(the one flag `criterion_change=True` of `update_request`), so no other code path can use them.

AS400 picture: a change request raised against a signed-off spec; the order goes back to the
analyst's queue with the old design notes attached.
"""

from datetime import UTC, datetime

from agents import da_approach_flow as flow
from agents.da_refine_lanes import STEP_REQ_REVISE, STEP_START, criterion_words
from configs.da_config import Settings
from db_table_functions.db_tbl_da_refine import (
    RefineError,
    read_refine_revision,
    read_refine_state,
    save_refine_state,
)
from db_table_functions.db_tbl_da_requests import update_request
from pydantic_classes.da_models import STATUS_CLARIFICATION
from pydantic_classes.da_refine_models import CriterionChangeMark, RefineState


def start_criterion_change(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> RefineState:
    """"Go back to Understand" (C3): CLARIFICATION_IN_PROGRESS, the Refine box open on the
    clashing criterion with its text pre-filled, one audit row and one chat line. Nothing else is
    changed: the agreement stays v1 and the Approach stays saved until Confirm v2."""
    now = now or datetime.now(UTC)
    flow._require_step(flow._snapshot(settings, request_id, base_revision), "criterion_confirm")
    with flow._turn(settings.db_path, request_id, base_revision, now) as turn:
        clash, allowed = flow._clash_offer(turn.conn, turn.request, turn.state.step)
        if clash is None or not allowed:
            raise flow.ApproachError(
                "Change the criterion is only possible before the first build, "
                "when a design decision clashes with a criterion."
            )
        record = flow.read_confirmed_record(turn.conn, request_id, turn.request.version)
        criterion = next(c for c in record.acceptance_criteria if c.id == clash.criterion_id)
        refine_revision = read_refine_revision(turn.conn, request_id)
        state = read_refine_state(turn.conn, request_id) or RefineState(request_id=request_id)
        if state.step != STEP_START:
            raise RefineError("A Refine is already in progress. Finish or cancel it first.")
        mark = CriterionChangeMark(
            from_status=turn.request.status,
            criterion_id=clash.criterion_id,
            decision_label=clash.decision_label,
            decision_text=clash.decision_text,
            from_record_version=turn.request.version,
            approach_version=flow.read_latest_approach(turn.conn, request_id).approach_version,
            prefill=f"Change {clash.criterion_id} to: "
            + criterion_words(criterion.model_dump())
            + ".",
        )
        turn.say("developer", flow.GO_UNDERSTAND_OPTION)
        turn.audit(
            "developer",
            "criterion_change_started",
            {
                "criterion": mark.criterion_id,
                "decision": mark.decision_label,
                "from_status": mark.from_status,
            },
        )
        turn.request = update_request(
            turn.conn, request_id, now=now, status=STATUS_CLARIFICATION, criterion_change=True
        )
        turn.audit(
            "system",
            "status_changed",
            {"from": mark.from_status, "to": STATUS_CLARIFICATION},
        )
        turn.say(
            "assistant",
            f"Back in Understand to change {mark.criterion_id}. "
            f"Decision {mark.decision_label} says {mark.decision_text}.",
        )
        saved = state.model_copy(
            update={
                "step": STEP_REQ_REVISE,
                "chosen_lane": "requirement",
                "from_status": mark.from_status,
                "pending_feedback": "",
                "pending_record": None,
                "revise_unclear": False,
                "criterion_change": mark,
            }
        )
        return save_refine_state(turn.conn, saved, refine_revision, now)
