"""Fix G28 step 1: what is true before the fix, pinned so later steps change it on purpose.
The three moves of C2 do not exist yet, the clash text is the one G23 built, and the Approach
review step has no button that goes back to Understand."""

from datetime import UTC, datetime

import pytest

from agents import da_approach_flow as flow
from agents.da_approach_checks import decision_conflicts
from pydantic_classes.da_approach_models import ApproachDecision
from pydantic_classes.da_models import ALLOWED_MOVES, StatusMoveError, check_status_move
from pydantic_classes.da_request_record_models import AcceptanceCriterion, RequestRecord

NOW = datetime(2026, 12, 20, tzinfo=UTC)

NEW_MOVES = [
    ("APPROACH_PROPOSED", "CLARIFICATION_IN_PROGRESS"),
    ("READY_TO_BUILD", "CLARIFICATION_IN_PROGRESS"),
    ("CONFIRMED_FOR_DISCOVERY", "DISCOVERY_CONFIRMED"),
]


@pytest.mark.parametrize(("old", "new"), NEW_MOVES)
def test_the_three_g28_moves_are_not_in_the_table_and_are_refused(old, new):
    assert new not in ALLOWED_MOVES[old]
    with pytest.raises(StatusMoveError, match=f"cannot move from {old} to {new}"):
        check_status_move(old, new)


def _decision(text):
    return ApproachDecision(
        question="What do failures print?", choice=text, decided_at=NOW, custom=False
    )


def test_the_username_clash_names_dd_2_and_ac_2():
    criterion = AcceptanceCriterion(
        id="AC-2", kind="failure", given="a short name", when="it is checked",
        then="print 'Username is too short.'",
    )
    record = RequestRecord.model_construct(decisions=[], acceptance_criteria=[criterion])
    approach = type(
        "A", (),
        {
            "created_at": NOW,
            "decisions": [
                _decision("Use a regex"), _decision("Print INVALID USERNAME for all failures"),
            ],
        },
    )

    assert decision_conflicts(record, approach) == [
        "DD-2 says every failure prints INVALID USERNAME, but AC-2 expects "
        "'Username is too short.'."
    ]


def test_the_review_step_has_accept_and_help_and_no_way_back_to_understand():
    buttons, _prompt, _note = flow._screen_for("review", None, False, None)

    assert [label for _key, label in buttons] == [flow.ACCEPT_APPROACH_OPTION, flow.HELP_BUTTON]
