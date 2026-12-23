"""G31 step 6 (V5, V6, T6 for the report): the agents that read a module's results count as users in
the rule impact report. Made-up Harbour Loans agents only."""

import copy

import pytest

from agents import da_agent_yaml
from agents.da_agent_links_store import CARD_CHANGED, make_links, save_links
from agents.da_agent_state import read_agent_files
from agents.da_rule_draft import read_draft
from agents.da_rule_impact import HUB_MIN
from agents.da_rule_impact_ai import COULD_NOT_CHECK
from agents.da_rule_impact_job import read_report, report_files, start_report
from agents.da_rule_impact_pdf import AGENT_COLUMNS, MODULE_COLUMNS, build_pdf
from agents.da_rule_impact_risk import (
    HIGH,
    LOGIC,
    LOOKS,
    LOW,
    MEDIUM,
    estimate,
    module_rows,
    risk_for,
)
from db_table_functions.db_tbl_da_rulebook import get_active_version, publish_first_version
from tests.da_g31_demo import DEMO, DEMO_SRC, ENTRIES
from tests.test_da_check_impact import ADMIN
from tests.test_da_rule_impact_job import make_draft
from tests.test_da_rule_impact_pdf import _report

LOOKUP_STEP, CHECK_STEP = "harbour_steps/rate/step_lookup.py", "harbour_steps/rate/step_check.py"


@pytest.fixture
def policy(seed_rulebook, monkeypatch):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: ENTRIES)
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


@pytest.fixture
def data(policy):
    return make_links(read_agent_files(DEMO, policy), policy)


def rows_with(rulebook, links, *paths):
    rule = next(r.rule_id for r in rulebook.rules if r.kind != "ui_convention")
    scans = {"rule_scans": [{"rule_id": rule, "modules": [
        {"module": path, "hits": 2, "lines": [1, 2]} for path in paths]}],
        "constant_scans": [], "library_scans": []}  # fmt: skip
    ai = [{"rule_id": rule, "modules": [], "could_not_check": ["a.py"]}]
    return module_rows(scans, ai, None, rulebook, links)


# --- the risk ---


def test_v5_agents_count_as_users_and_the_reason_names_them():
    assert risk_for(LOGIC, 2, agents=3) == (HIGH, "Logic change, used by 2 modules and 3 agents")
    assert risk_for(LOOKS, HUB_MIN - 1, agents=1) == (
        MEDIUM, f"Looks change, used by {HUB_MIN - 1} modules and 1 agent")
    assert risk_for(LOOKS, HUB_MIN - 2, agents=1)[0] == LOW
    assert risk_for(LOOKS, 0, "Payments", 1)[1] == (
        "Looks change, used by 0 modules and 1 agent; in the flag-for-review zone Payments")
    assert risk_for(LOGIC, 2) == (MEDIUM, "Logic change, used by 2 modules")  # as before


# --- the rows ---


@pytest.mark.parametrize("prefix", ["", "src/"])
def test_the_rows_have_the_number_of_agents_and_the_same_hours(seed_rulebook, data, prefix):
    paths = [prefix + LOOKUP_STEP, prefix + CHECK_STEP]
    linked, plain = rows_with(seed_rulebook, data, *paths), rows_with(seed_rulebook, None, *paths)

    assert [r["agent_readers"] for r in linked] == [1, 0, 0]
    assert linked[0]["reason"] == "Logic change, used by 0 modules and 1 agent"
    assert linked[1]["reason"] == "Logic change, used by 0 modules"
    assert (linked[2]["how"], linked[2]["reason"]) == (COULD_NOT_CHECK, "")
    assert [r["hours"] for r in linked] == [r["hours"] for r in plain]
    assert estimate(linked) == estimate(plain)
    assert all("agent_readers" not in r for r in plain)


def test_one_agent_that_reads_two_fields_counts_once_and_a_switched_off_one_counts(
    seed_rulebook, data
):
    data["links"].append({**data["links"][0], "field": "", "line": 9})
    data["agents"]["RATE_CHECK"]["enabled"] = False
    assert rows_with(seed_rulebook, data, LOOKUP_STEP)[0]["agent_readers"] == 1


def test_v6_saved_links_without_agents_give_no_number(seed_rulebook, policy):
    none = make_links({}, policy)  # the agent list was not found
    assert "agent_readers" not in rows_with(seed_rulebook, none, LOOKUP_STEP)[0]


# --- the PDF ---


def test_the_pdf_has_the_column_only_with_the_number():
    old = _report()
    before = build_pdf(copy.deepcopy(old))
    new = copy.deepcopy(old)
    for row in new["rows"]:
        row["agent_readers"] = 37
    after = build_pdf(new)

    assert b"(readers)" not in before and b"(37)" not in before
    assert b"(readers)" in after and after.count(b"(37)") == len(new["rows"])
    assert after.count(b"/Type /Page ") == 6


def test_the_columns_add_up_and_keep_the_old_ones():
    assert sum(w for _, w in AGENT_COLUMNS) == sum(w for _, w in MODULE_COLUMNS) == 100
    names = [name for name, _ in AGENT_COLUMNS]
    assert [n for n in names if n != "Agent readers"] == [name for name, _ in MODULE_COLUMNS]


def test_s4_the_sentence_is_on_the_notes_page():
    report = _report()
    assert b"Agent standard card" not in build_pdf(report)
    report["agent_note"] = CARD_CHANGED
    assert CARD_CHANGED.encode() in build_pdf(report)


# --- the whole job ---


@pytest.fixture
def run(db_path, seed_rulebook, policy, data, make_settings, tmp_path, monkeypatch):
    """Runs the report on the demo folder; the index folder holds the links."""
    out = tmp_path / "idx"
    out.mkdir()
    save_links(data, out)
    monkeypatch.setattr("agents.da_rule_impact_job.source_folder", lambda *a, **k: DEMO_SRC)

    def job(**changes):
        active = seed_rulebook.model_copy(
            update={"policy": policy.model_copy(update=changes)})
        publish_first_version(db_path, active, ADMIN, "Starter")
        make_draft(db_path, get_active_version(db_path).rulebook, find_pattern="def run")
        assert start_report(make_settings(), ADMIN, directory=out, wait=True)[0]
        report_id = read_draft(db_path)["report_id"]
        report = read_report(db_path, report_id)
        rows = {r["module"].removeprefix("src/"): r for r in report["rows"]}
        return report, rows[LOOKUP_STEP], report_files(db_path, report_id)[1].read_bytes()

    return job


def test_the_job_saves_the_number_and_the_reason(run):
    report, row, pdf = run()
    assert row["agent_readers"] == 1 and row["reason"].endswith("and 1 agent")
    assert "agent_note" not in report and b"(readers)" in pdf


def test_the_job_says_that_the_card_changed(run):
    report, row, pdf = run(agent_required_fields=["module"])
    assert row["agent_readers"] == 1 and report["agent_note"] == CARD_CHANGED
    assert CARD_CHANGED.encode() in pdf


def test_g31_6_with_the_standard_off_the_report_is_as_before(run):
    report, row, pdf = run(agent_standard_on=False)
    assert "agent_readers" not in row and "agent" not in row["reason"]
    assert "agent_note" not in report and b"(readers)" not in pdf
