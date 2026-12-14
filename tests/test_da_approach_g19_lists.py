"""Fix G19 step 3: lists are cleaned before the shape check (L1 to L4, G19-1 to G19-5)."""

import copy
import json

import pytest

from agents import da_refine_approach as refine_lane
from agents import da_refine_revision as revision
from agents.da_approach_agent import ApproachContext, _previous_section, parse_reply
from agents.da_approach_checks import PROPOSE
from agents.da_approach_cut import cut_reply, trimmed_audit
from pydantic_classes.da_approach_models import ApproachReply
from tests.da_approach_play import Tweaked, discovery_confirmed_id, events_of, proposed
from tests.da_approach_samples import good_plan, sample_discovery, sample_record
from tests.da_refine_play import rev
from tests.test_da_refine_approach import at_approach_lane, no_choices
from tests.test_da_refine_revision import at_findings


def cleaned(data) -> ApproachReply:
    return ApproachReply.model_validate(cut_reply(data))


def with_reuses(values, **changes):
    data = good_plan(**changes)
    data["files"][0]["reuses"] = values
    return data


def test_g19_1_repeats_are_dropped_and_the_plan_is_accepted():
    reply = cleaned(with_reuses([1, 1, 2, 3, 2]))

    assert reply.files[0].reuses == [1, 2, 3] and reply.reuses_trimmed == {}


def test_g19_2_numbers_over_the_cap_are_cut_and_named():
    reply = cleaned(with_reuses([1, 2, 3, 4, 5]))

    assert reply.files[0].reuses == [1, 2, 3]
    assert reply.reuses_trimmed == {reply.files[0].path: [4, 5]}
    assert trimmed_audit(reply) == {"reuses_trimmed": {reply.files[0].path: [4, 5]}}


def test_g19_4_only_whole_numbers_are_kept():
    reply = cleaned(with_reuses(["2", 1.0, "x", True, 1.5, 1]))

    assert reply.files[0].reuses == [1]


def test_reuses_that_is_not_a_list_is_left_for_the_shape_check():
    data = with_reuses("1,2")

    with pytest.raises(ValueError):
        cleaned(data)


def test_the_ai_cannot_set_reuses_trimmed():
    data = good_plan()
    data["reuses_trimmed"] = {"x": [9]}

    assert cleaned(data).reuses_trimmed == {}


def test_g19_5_repeated_libraries_keep_the_first_spelling():
    reply = cleaned(good_plan(libraries=["pandas", "Pandas", "pandas", "openpyxl"]))

    assert reply.libraries == ["pandas", "openpyxl"]


def test_repeated_files_decisions_and_people_are_dropped_but_different_ones_stay():
    data = good_plan()
    data["files"] = [data["files"][0], data["files"][0], {**data["files"][0], "action": "modify"}]
    data["needs_people"] = [{"path": "a.py", "reason": "r"}, {"path": "a.py", "reason": "again"}]
    first = {"hit_id": 1, "decision": "reuse", "reason": "one"}
    again = {**first, "reason": "same again"}
    data["reuse_decisions"] = [first, again, {**first, "decision": "ignore"}]

    reply = cleaned(data)

    assert [f.action for f in reply.files] == ["create", "modify"]
    assert [p.reason for p in reply.needs_people] == ["r"]
    assert [d.decision for d in reply.reuse_decisions] == ["reuse", "ignore"]


def test_full_text_keys_still_match_after_a_repeat_file_is_dropped():
    data = good_plan()
    data["files"] = [data["files"][0], data["files"][0], data["files"][1]]
    data["files"][2]["purpose"] = "long " * 60

    reply = cleaned(data)

    assert len(reply.files) == 2 and "purpose_1" in reply.full_text  # the 2nd kept file, index 1


def test_cleaning_never_changes_the_callers_data():
    data = with_reuses([1, 1, 2, 3, 4], libraries=["a", "a"])
    before = copy.deepcopy(data)

    cut_reply(data)

    assert data == before


def test_g19_3_a_made_up_hit_is_named_by_the_app_check_not_the_shape_check(seed_rulebook):
    ctx = ApproachContext(
        charter=seed_rulebook.charter,
        record=sample_record(),
        discovery=sample_discovery(),
        policy=seed_rulebook.policy,
    )

    reply, problems = parse_reply(json.dumps(with_reuses([1, 9])), ctx, PROPOSE, set())

    assert reply is not None
    assert any("reuses hit 9, which Discover did not find" in p for p in problems)
    assert not any("wrong shape" in p for p in problems)


def test_the_earlier_plan_text_for_the_ai_does_not_show_reuses_trimmed(seed_rulebook):
    class Version:
        plan = cleaned(with_reuses([1, 2, 3, 4]))

    assert "reuses_trimmed" not in _previous_section(Version)


# --- the audit, in the three places a plan is saved ---


@pytest.fixture
def settings(make_settings):
    return make_settings()


def too_many(data):
    data["files"][0]["reuses"] = [1, 1, 2, 3, 4, 5]


@pytest.mark.usefixtures("published_rulebook")
def test_the_proposal_audit_names_the_trimmed_numbers(settings):
    request_id = discovery_confirmed_id(settings)

    proposed(settings, request_id, too_many)

    audit = events_of(settings, request_id, "approach_proposed")[0]
    path = "src/agents/excel_processor.py"
    assert audit.details["reuses_trimmed"] == {path: [4, 5]}


@pytest.mark.usefixtures("published_rulebook")
def test_the_refine_lane_audit_names_the_trimmed_numbers(settings):
    request_id, _ = at_approach_lane(settings)

    def change(data):
        no_choices(data)
        too_many(data)

    refine_lane.start_approach_change(
        settings, request_id, rev(settings, request_id), generator=Tweaked("change", change)
    )

    assert events_of(settings, request_id, "approach_refined")[0].details["reuses_trimmed"]


@pytest.mark.usefixtures("published_rulebook")
def test_the_revision_lane_audit_names_the_trimmed_numbers(settings):
    request_id, _ = at_findings(settings)
    revision.confirm_findings(settings, request_id, rev(settings, request_id))

    revision.start_revision_approach(
        settings, request_id, rev(settings, request_id), generator=Tweaked("change", too_many)
    )

    assert events_of(settings, request_id, "approach_revised")[0].details["reuses_trimmed"]
