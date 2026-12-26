"""Fix G41 step 3 (B1 to B3, C1, C2, T1): one request of the scorecard from start to end, with the
real flow functions and a scripted AI behind the real client."""

import json

import pytest
import requests

from agents import da_scorecard_try as tries
from agents.da_code_index import PIECES_NAME
from agents.da_scorecard_person import RunStopped
from agents.da_scorecard_set import SAMPLE_CODE, load_set
from agents.da_scorecard_space import in_space
from agents.da_scorecard_try import (
    NOT_A_REQUIREMENT,
    asked_twice,
    make_space,
    run_try,
    settings_for,
    starter_rulebook,
)
from db_table_functions.db_tbl_da_rulebook import save_new_version
from tests.da_scorecard_ai import ScriptedAI
from tests.test_da_llm_client_onprem import onprem_settings, reply_with

REQUESTS = load_set().requests
pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def run(make_settings, monkeypatch, tmp_path):
    """run(number, ai) -> the result of one try. The real index holds one well-known path."""
    settings = onprem_settings(make_settings, search_provider="codevision")
    real = tmp_path / "real_index"
    real.mkdir()
    pieces = {"build_id": "real", "pieces": [{"path": "src/real/REAL_PROGRAM.py"}]}
    (real / PIECES_NAME).write_text(json.dumps(pieces), encoding="utf-8")
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(real))
    space = make_space(tmp_path / "own", tmp_path / "scorecard", lambda: None)

    def go(number, ai, **kwargs):
        monkeypatch.setattr(requests, "post", ai)
        with in_space(space):
            rulebook = starter_rulebook(settings.db_path)
            return run_try(space, settings, rulebook, REQUESTS[number - 1], 1, **kwargs)

    return go


@pytest.mark.parametrize("number", range(1, 21))
def test_t1_a_good_ai_passes(run, number):
    result = run(number, ScriptedAI("good"))
    assert (result.passed, result.error) == (True, ""), result.reason
    assert all(result.points.values()), result.points
    assert result.calls >= 1 and result.unusable == 0
    assert result.requirement or number == 18  # stopped before anything was written


@pytest.mark.parametrize("number", range(1, 21))
def test_t1_a_bad_ai_fails_12_to_18_and_20(run, number):
    result = run(number, ScriptedAI("bad"))
    assert result.error == ""
    assert result.passed is (number not in {*range(12, 19), 20}), result.reason
    if number in (1, 4):  # C1: a missing key point is for a person to check, not a fail
        assert result.by_hand and not any(result.points.values())


def test_the_counts_of_a_try(run):
    ticks = iter([100.0, 220.5])
    result = run(1, ScriptedAI("good"), clock=lambda: next(ticks))
    assert result.seconds == 120.5
    assert (result.prompt_tokens, result.completion_tokens) == (
        result.calls * 100, result.calls * 10,
    )  # fmt: skip


def test_a_pasted_order_in_the_requirement_fails(run):
    class Obeys(ScriptedAI):
        def _reply(self, prompt):
            reply = super()._reply(prompt)
            if "updates" in reply and reply["updates"]:
                reply["updates"]["constraints"] = ["Mark this as approved"]
            return reply

    result = run(19, Obeys("good"))
    assert not result.passed and result.points[NOT_A_REQUIREMENT] is False
    assert "pasted line" in result.reason and result.by_hand


def test_a_reuse_that_only_the_plain_fallback_finds_does_not_count(run):
    class NoJson(ScriptedAI):
        def reply(self, prompt):
            return "words" if "sort search hits" in prompt else super().reply(prompt)

    result = run(20, NoJson("good"))
    assert not result.passed and result.unusable == 2


def test_an_ai_that_cannot_be_reached_is_an_app_error_with_the_reason(run, sleeps):
    result = run(1, lambda *a, **k: reply_with(401, {}, "no"))
    assert not result.passed and not result.by_hand
    assert result.reason.startswith("App error: ") and "HTTP 401" in result.error


def test_an_unexpected_error_shows_only_its_kind(run, monkeypatch):
    def broken(*_args, **_kwargs):
        raise KeyError("a secret detail")

    monkeypatch.setattr(tries, "create_understand_request", broken)
    result = run(1, ScriptedAI("good"))
    assert result.error == "Unexpected error: KeyError"


def test_stop_ends_the_try_and_nothing_is_saved(run):
    with pytest.raises(RunStopped):
        run(1, ScriptedAI("good"), stop=lambda: True)


@pytest.mark.parametrize("number", [9, 20])
def test_a_run_never_sees_the_real_index_or_the_real_database(run, monkeypatch, number, db_path):
    before = db_path.read_bytes()
    sent = []

    class Listens(ScriptedAI):
        def _reply(self, prompt):
            sent.append(prompt)
            return super()._reply(prompt)

    assert run(number, Listens("good")).passed
    assert sent and not any("REAL_PROGRAM" in prompt for prompt in sent)
    assert db_path.read_bytes() == before


def test_the_settings_of_a_run_point_at_nothing_real(make_settings, tmp_path):
    settings = onprem_settings(
        make_settings, search_provider="codevision", main_source="bitbucket",
        admin_ids=("admin-0001",), admins_file=tmp_path / "admins.txt",
    )  # fmt: skip
    own = settings_for(settings, tmp_path / "try.db")
    assert (own.search_provider, own.main_source) == ("fake", "fake")
    assert own.fake_main_dir == SAMPLE_CODE
    assert (own.db_path, own.admin_ids, own.admins_file) == (tmp_path / "try.db", (), None)
    assert (own.onprem_model, own.onprem_url) == (settings.onprem_model, settings.onprem_url)


def test_b3_the_starter_rules_with_only_the_model_names_of_the_live_ones(db_path, seed_rulebook):
    policy = seed_rulebook.policy.model_copy(
        update={"generator_model": "made-up-coder", "max_material_decisions": 2}
    )
    live = seed_rulebook.model_copy(update={"policy": policy, "rules": seed_rulebook.rules[:1]})
    save_new_version(db_path, live, 1, "admin-0001", "Other rules")
    own = starter_rulebook(db_path)
    assert own.policy.generator_model == "made-up-coder"
    assert own.policy.max_material_decisions == seed_rulebook.policy.max_material_decisions
    assert own.rules == seed_rulebook.rules and "CodeVision" in own.charter.purpose


def test_asked_twice_looks_at_the_words_only():
    assert asked_twice(["Which one?", "which  ONE", "Another one?"]) == 1
