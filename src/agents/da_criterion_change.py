"""Fix G28: "Change the criterion" takes a request from Approach back to Understand, before the
first build. This file holds the only code that uses the three moves in CRITERION_CHANGE_MOVES
(the one flag `criterion_change=True` of `update_request`), so no other code path can use them.

AS400 picture: a change request raised against a signed-off spec; the order goes back to the
analyst's queue with the old design notes attached.
"""

from datetime import UTC, datetime

from agents import da_approach_flow as flow
from agents import da_refine_lanes as lanes
from agents.da_refine_hooks import STEP_REQ_APPROACH
from agents.da_refine_lanes import STEP_REQ_DISCOVER, STEP_REQ_REVISE, STEP_START, criterion_words
from configs.da_config import Settings
from db_table_functions.db_tbl_da_approach import read_approach_state, save_approach_state
from db_table_functions.db_tbl_da_audit import insert_audit_event
from db_table_functions.db_tbl_da_refine import (
    RefineError,
    close_refine,
    insert_refine,
    read_refine_revision,
    read_refine_state,
    save_refine_state,
)
from db_table_functions.db_tbl_da_requests import update_request
from db_table_functions.db_tbl_da_understand import add_message
from pydantic_classes.da_models import STATUS_CLARIFICATION, STATUS_DISCOVERY_CONFIRMED
from pydantic_classes.da_refine_models import CriterionChangeMark, RefineRow, RefineState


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
        # The requirement lane reads its Refine row (version before, approach before) for the diff
        # and the revision plan. The refine_count is not raised: a cancelled change costs no Refine.
        number = state.refine_number + 1
        insert_refine(
            turn.conn,
            RefineRow(
                request_id=request_id,
                refine_number=number,
                source="feedback",
                feedback=mark.prefill,
                chosen_lane="requirement",
                from_status=mark.from_status,
                record_version_before=turn.request.version,
                approach_version_before=mark.approach_version,
            ),
            now,
        )
        saved = state.model_copy(
            update={
                "refine_number": number,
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


SEARCH_FIELDS = (
    "title", "objective", "expected_behaviour", "references", "targets", "functions_in_scope"
)
SKIPPED_LINE = (
    "Similar code is unchanged: only criteria changed, so I kept the earlier search results."
)
SEARCH_AGAIN_LINE = "The summary changed, so I searched for similar code again."


def skip_discover_if_unchanged(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> bool:
    """C4, after Confirm v2 saved the new version: compare it with the one the change started
    from on the six fields Discover searches with. None changed: keep the Discover results and
    move CONFIRMED_FOR_DISCOVERY to DISCOVERY_CONFIRMED (the one use of that move), audit
    `discover_skipped`; returns True. Any changed: say so and return False, the caller then runs
    Discover as today."""
    now = now or datetime.now(UTC)
    with lanes._write(settings.db_path) as conn:
        request = lanes._require_request(conn, request_id)
        state = lanes._load_state(conn, request_id, base_revision)
        mark = state.criterion_change
        if mark is None or state.step != STEP_REQ_DISCOVER:
            raise RefineError("That is not possible at this step of the Refine.")
        old = flow.read_confirmed_record(conn, request_id, mark.from_record_version)
        new = flow.read_confirmed_record(conn, request_id, request.version)
        if any(getattr(old, f) != getattr(new, f) for f in SEARCH_FIELDS):
            add_message(conn, request_id, "assistant", SEARCH_AGAIN_LINE, now)
            return False
        update_request(
            conn, request_id, now=now, status=STATUS_DISCOVERY_CONFIRMED, criterion_change=True
        )
        insert_audit_event(
            conn, request_id, "system", "status_changed",
            {"from": request.status, "to": STATUS_DISCOVERY_CONFIRMED}, now,
        )  # fmt: skip
        insert_audit_event(
            conn, request_id, "system", "discover_skipped",
            {"from_version": old.version, "to_version": new.version}, now,
        )  # fmt: skip
        add_message(conn, request_id, "assistant", SKIPPED_LINE, now)
        moved = state.model_copy(update={"step": STEP_REQ_APPROACH})
        save_refine_state(conn, moved, base_revision, now)
        return True


def cancel_criterion_change(
    settings: Settings, request_id: str, base_revision: int, now: datetime | None = None
) -> RefineState:
    """Cancel the change (C6): back to the status it came from. The agreement (v1) and the
    Approach were never touched, so nothing is undone; only the status, the Refine marker and the
    Approach step move back. `base_revision` is the Refine revision of the window."""
    now = now or datetime.now(UTC)
    with lanes._write(settings.db_path) as conn:
        request = lanes._require_request(conn, request_id)
        state = lanes._load_state(conn, request_id, base_revision)
        mark = state.criterion_change
        if mark is None or request.status != STATUS_CLARIFICATION:
            raise RefineError("There is no criterion change to cancel.")
        if state.step not in lanes.CANCEL_STEPS:  # only before Confirm v2 saves anything
            raise RefineError("That is not possible at this step of the Refine.")
        update_request(
            conn, request_id, now=now, status=mark.from_status, criterion_change=True
        )
        insert_audit_event(
            conn, request_id, "system", "status_changed",
            {"from": STATUS_CLARIFICATION, "to": mark.from_status}, now,
        )  # fmt: skip
        insert_audit_event(
            conn, request_id, "developer", "criterion_change_cancelled",
            {"criterion": mark.criterion_id, "decision": mark.decision_label}, now,
        )  # fmt: skip
        close_refine(
            conn, request_id, state.refine_number, result="cancelled",
            record_version_after=request.version, approach_version_after=0,
            build_number=0, repro_passed_today=0, now=now,
        )  # fmt: skip
        add_message(conn, request_id, "developer", "Cancel the change", now)
        add_message(conn, request_id, "assistant", "Change cancelled. Back to your approach.", now)
        approach_state = read_approach_state(conn, request_id)
        if approach_state is not None:  # the confirm question is answered: back to the review
            save_approach_state(
                conn, approach_state.model_copy(update={"step": "review"}),
                approach_state.revision, now,
            )  # fmt: skip
        cleared = state.model_copy(
            update={
                "step": STEP_START,
                "chosen_lane": "",
                "from_status": "",
                "pending_feedback": "",
                "pending_record": None,
                "revise_unclear": False,
                "check_conflicts": [],
                "check_gaps": [],
                "check_failed": False,
                "check_advice": [],
                "criterion_change": None,
            }
        )
        return save_refine_state(conn, cleared, base_revision, now)
