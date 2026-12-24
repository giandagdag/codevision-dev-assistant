"""G31 step 4 (V1, T6, G31-3): the impact card names the agents that read a program's results.

Made-up Harbour Loans agents only."""

from types import SimpleNamespace

import pytest

from agents import da_agent_yaml
from agents import da_enhance_flow as enhance
from agents.da_agent_links_store import (
    CARD_CHANGED,
    links_of,
    make_links,
    reader_line,
    save_links,
    shown_links,
)
from agents.da_agent_state import read_agent_files
from db_table_functions.db_tbl_da_discovery import insert_result, read_latest_result
from db_table_functions.db_tbl_da_rulebook import RulebookError
from layouts.da_enhance_panel import AGENT_READERS_TITLE, impact_card
from pydantic_classes.da_enhance_models import ImpactResult
from tests.da_g31_demo import DEMO, ENTRIES
from tests.da_tree import all_text
from tests.test_da_enhance_discover import LIMITS, confirmed_enhance, get_latest_result, round_one

CHECK_STEP = "src/harbour_steps/rate/step_check.py"
LOOKUP_STEP = "src/harbour_steps/rate/step_lookup.py"
LOOKUP_FLOW = "src/harbour_flows/rate/flow_lookup.py"
LINE = f"RATE_CHECK reads `rate` from RATE_LOOKUP ({CHECK_STEP}, line 3)"


@pytest.fixture
def policy(seed_rulebook, monkeypatch):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: ENTRIES)
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


@pytest.fixture
def texts(policy):
    return read_agent_files(DEMO, policy)


def lines_for(data, path):
    return [reader_line(data, link) for link in links_of(data, path)[2]]


# --- which links belong to a program ---


@pytest.mark.parametrize("path", [LOOKUP_STEP, LOOKUP_STEP.removeprefix("src/"), LOOKUP_FLOW])
def test_a_step_file_and_its_workflow_have_the_reader(texts, policy, path):
    assert lines_for(make_links(texts, policy), path) == [LINE]


def test_the_reader_itself_reads_and_is_not_read(texts, policy):
    data = make_links(texts, policy)

    agents, reads, read_by = links_of(data, CHECK_STEP)

    assert agents == ["RATE_CHECK"] and [x["writer"] for x in reads] == ["RATE_LOOKUP"]
    assert read_by == []
    assert links_of(data, "src/harbour_flows/formats.py") == ([], [], [])


def test_a_step_file_that_clearly_writes_other_fields_has_no_reader(texts, policy):
    texts[LOOKUP_STEP] = 'def run(s):\n    return {"step_results": {"RATE_LOOKUP": {"x": 1}}}\n'
    data = make_links(texts, policy)
    assert lines_for(data, LOOKUP_STEP) == [] and lines_for(data, LOOKUP_FLOW) == [LINE]

    texts[LOOKUP_STEP] = "def run(s):\n    return make(s)\n"  # its writes are not clear
    assert lines_for(make_links(texts, policy), LOOKUP_STEP) == [LINE]


def test_a_field_that_is_not_clear_and_a_switched_off_reader(texts, policy, monkeypatch):
    texts[CHECK_STEP] = 'def run(s):\n    return show(s["step_results"]["RATE_LOOKUP"])\n'
    assert lines_for(make_links(texts, policy), LOOKUP_STEP) == [
        "RATE_CHECK reads RATE_LOOKUP, field not clear"]

    agents = ENTRIES["harbour_agents"]
    off = {"harbour_agents": {**agents, "RATE_CHECK": {**agents["RATE_CHECK"], "enabled": False}}}
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: off)
    assert lines_for(make_links(texts, policy), LOOKUP_STEP) == [
        "RATE_CHECK (Switched off) reads RATE_LOOKUP, field not clear"]


# --- what may be shown (S4, S5, V6) ---


def test_shown_links_follow_the_card(texts, policy, tmp_path):
    assert shown_links(tmp_path, policy) == (None, "")  # no file (S5)
    data = make_links(texts, policy)
    save_links(data, tmp_path)

    assert shown_links(tmp_path, policy) == (data, "")
    assert shown_links(tmp_path, None) == (None, "")
    off = policy.model_copy(update={"agent_standard_on": False})
    assert shown_links(tmp_path, off) == (None, "")
    changed = policy.model_copy(update={"agent_result_keys": ["answer_parts"]})
    assert shown_links(tmp_path, changed) == (data, CARD_CHANGED)


# --- the card ---


def test_the_card_shows_the_part_only_with_something_in_it():
    shown = all_text(impact_card(ImpactResult(agent_lines=[LINE])))
    assert AGENT_READERS_TITLE in shown and LINE in shown
    note = all_text(impact_card(ImpactResult(agent_note=CARD_CHANGED)))
    assert AGENT_READERS_TITLE in note and CARD_CHANGED in note
    assert AGENT_READERS_TITLE not in all_text(impact_card(ImpactResult()))


# --- a whole Discover round, saved and read back ---


def agent_links(policy):
    """Saved links in which the program of the request is a step file of RATE_LOOKUP."""
    return make_links({
        "src/configs/harbour_agents.yaml": "",
        LOOKUP_FLOW: "from agents import limits_expiry_report\n",
        LIMITS: 'def run(s):\n    return {"step_results": {"RATE_LOOKUP": {"rate": 1}}}\n',
        "src/harbour_flows/rate/flow_check.py": "from harbour_steps.rate import step_check\n",
        CHECK_STEP: 'def run(s):\n\n    x = s["step_results"]["RATE_LOOKUP"]["rate"]\n',
    }, policy)  # fmt: skip


@pytest.fixture
def ready(make_settings, published_rulebook, tmp_path, monkeypatch, policy):
    """An Enhance request before Discover, with an index folder that holds the links."""
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    (tmp_path / "index").mkdir()
    settings = make_settings(sandbox_source_dir=DEMO)
    request_id = confirmed_enhance(settings)
    save_links(agent_links(policy), tmp_path / "index")
    return settings, request_id


def use_active(monkeypatch, policy):
    version = SimpleNamespace(rulebook=SimpleNamespace(policy=policy))
    monkeypatch.setattr(enhance, "get_active_version", lambda _path: version)


def test_g31_3_discover_saves_the_readers_with_the_round(ready, policy, monkeypatch):
    settings, request_id = ready
    use_active(monkeypatch, policy)

    round_one(settings, request_id)

    impact = get_latest_result(settings.db_path, request_id).impact
    assert impact.agent_lines == [LINE] and impact.agent_note == ""
    assert LINE in all_text(impact_card(impact))


def test_a_changed_card_shows_the_sentence_with_the_old_links(ready, policy, monkeypatch):
    settings, request_id = ready
    use_active(monkeypatch, policy.model_copy(update={"agent_required_fields": ["module"]}))

    round_one(settings, request_id)

    impact = get_latest_result(settings.db_path, request_id).impact
    assert impact.agent_lines == [LINE] and impact.agent_note == CARD_CHANGED


def test_g31_6_with_the_standard_off_the_impact_is_as_before(ready, policy, monkeypatch):
    settings, request_id = ready
    use_active(monkeypatch, policy.model_copy(update={"agent_standard_on": False}))

    round_one(settings, request_id)

    impact = get_latest_result(settings.db_path, request_id).impact
    assert impact.agent_lines == [] and impact.agent_note == ""


def test_an_active_rulebook_that_cannot_be_read_does_not_stop_discover(ready, monkeypatch):
    settings, request_id = ready

    def broken(_path):
        raise RulebookError("damaged")

    monkeypatch.setattr(enhance, "get_active_version", broken)
    round_one(settings, request_id)

    assert get_latest_result(settings.db_path, request_id).impact.agent_lines == []


def test_a_result_saved_before_g31_still_opens(ready):
    from db_table_functions.da_db import open_db

    settings, request_id = ready
    round_one(settings, request_id)
    old = get_latest_result(settings.db_path, request_id)

    class Before:
        """The impact as it was saved before G31: without the two new fields."""

        def model_dump_json(self):
            return old.impact.model_dump_json(exclude={"agent_lines", "agent_note"})

    with open_db(settings.db_path) as conn:
        again = old.model_copy(update={"round": 2, "impact": Before()})
        insert_result(conn, again, old.created_at)
        saved = conn.execute(
            "SELECT impact FROM da_discovery_results WHERE round = 2").fetchone()["impact"]
        assert "agent_lines" not in saved
        impact = read_latest_result(conn, request_id).impact
        assert impact.agent_lines == [] and impact.agent_note == ""
        assert impact.rows == old.impact.rows and old.impact.agent_lines == [LINE]
