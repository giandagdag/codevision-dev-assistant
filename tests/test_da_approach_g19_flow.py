"""Fix G19 step 5 (G19-9, G19-3 at flow level): a scripted fake reply through start_approach."""

import pytest

from agents import da_approach_flow as flow
from tests.da_approach_play import (
    Tweaked,
    discovery_confirmed_id,
    events_of,
    proposed,
    texts,
)

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def five_reuses(data):
    data["files"][0]["reuses"] = [1, 2, 3, 4, 5]


def made_up_hit(data):
    data["files"][0]["reuses"] = [1, 99]


def test_g19_9_five_reuses_do_not_throw_the_plan_away(settings):
    request_id = discovery_confirmed_id(settings)

    view = proposed(settings, request_id, five_reuses)

    assert not view.failed_first_call
    assert not any("couldn't make a plan" in t for t in texts(view, "assistant"))
    audit = events_of(settings, request_id, "approach_proposed")[0]
    assert list(audit.details["reuses_trimmed"].values()) == [[4, 5]]
    assert events_of(settings, request_id, "approach_failed") == []


def test_g19_3_a_made_up_hit_is_refused_by_name_and_the_retry_carries_it(settings):
    request_id = discovery_confirmed_id(settings)
    client = Tweaked("propose", made_up_hit)

    view = flow.start_approach(settings, request_id, 0, generator=client)

    sentence = "reuses hit 99, which Discover did not find"
    assert any(sentence in p for p in view.failed_problems)
    assert len(client.prompts) == 2 and sentence in client.prompts[1]
