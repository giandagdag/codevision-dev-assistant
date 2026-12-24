"""G38 steps 2 and 3 (Part 2, T2, T4): the Agents view of the Capability catalog."""

import pytest

from agents import da_agent_yaml, da_current_user
from agents.da_admin_index import index_dir
from agents.da_admin_tag_store import read_tags
from agents.da_agent_links_store import make_links, save_links
from callbacks.screen_callbacks import da_admin_page_callbacks as page
from db_table_functions.db_tbl_da_rulebook import get_active_version, save_new_version
from layouts.da_admin_address import tab_and_view
from layouts.da_admin_page import ADMIN_PATH
from tests.da_g31_demo import CATALOG, G38_ENTRIES, demo_texts
from tests.da_tree import all_text, by_id, components

ADMIN = "admin-0001"
VIEW_ADDRESS = "?tab=catalog&view=agents"
CHECK_STEP = "harbour_steps/rate/step_check.py"


@pytest.fixture
def entries():
    """The agent list of the demo; a test may change its own copy."""
    return {name: dict(entry) for name, entry in G38_ENTRIES["harbour_agents"].items()}


@pytest.fixture
def settings(make_settings, published_rulebook, monkeypatch, tmp_path, entries):
    """An Admin, a rulebook with the made-up catalog, and an index that holds the demo files."""
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _t: {"harbour_agents": entries})
    paths = [p.removeprefix("src/") for p in demo_texts() if p.endswith(".py")]
    monkeypatch.setattr(page, "module_paths", lambda _scope="": paths)
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    save_policy(settings, agent_standard_on=True, capabilities=CATALOG)
    return settings


def policy_of(settings):
    return get_active_version(settings.db_path).rulebook.policy


def save_policy(settings, **changes):
    active = get_active_version(settings.db_path)
    policy = active.rulebook.policy.model_copy(update=changes)
    save_new_version(settings.db_path, active.rulebook.model_copy(update={"policy": policy}),
                     active.version_number, ADMIN, "made up")  # fmt: skip


def rebuild(settings):
    index_dir().mkdir(exist_ok=True)
    save_links(make_links(demo_texts(), policy_of(settings)), index_dir())


def rows_of(view) -> dict:
    return {item.value: item for item in components(view, "AccordionItem")}


def head_and_body(row) -> tuple[str, str]:
    head, body = row.children
    return all_text(head).replace("\n", " | "), all_text(body)


def pane(content):
    return by_id(content, "adm-cat-pane-agents")


def buttons(content) -> list[str]:
    return [option["label"] for option in by_id(content, "adm-cat-view").data]


# --- B1 to B3 ---


def test_t2_b1_the_third_button_counts_every_agent_on_and_off(settings):
    rebuild(settings)
    content = page.admin_content(settings, ADMIN_PATH, "?tab=catalog")

    assert buttons(content) == ["Capabilities", "Review queue (0)", "Agents (4)"]
    assert pane(content).children == [] and pane(content).style == {"display": "none"}


def test_t2_b2_one_row_per_agent_sorted_by_name(settings):
    rebuild(settings)
    rows = rows_of(page.agents_view(settings, None))

    assert list(rows) == ["ANSWER_WRITER", "OLD_FAULTY", "RATE_CHECK", "RATE_LOOKUP"]
    heads = {name: head_and_body(row)[0] for name, row in rows.items()}
    assert heads["ANSWER_WRITER"] == (
        "ANSWER_WRITER | Switched off | 3 files | Reads: RATE_LOOKUP | Read by: none")
    assert heads["RATE_LOOKUP"] == (
        "RATE_LOOKUP | On | 2 files | Reads: none | "
        "Read by: ANSWER_WRITER (Switched off), RATE_CHECK")
    assert heads["OLD_FAULTY"] == "OLD_FAULTY | On | 0 files | Reads: none | Read by: none"


def test_t2_b3_an_opened_row_has_files_capabilities_fields_and_links(settings):
    rebuild(settings)
    rows = rows_of(page.agents_view(settings, None))

    _head, lookup = head_and_body(rows["RATE_LOOKUP"])
    assert "Reads the made-up rate table and returns the rate." in lookup
    assert "Workflow file\nharbour_flows/rate/flow_lookup.py\nRates\nWrites: none" in lookup
    assert "Step files\nharbour_steps/rate/step_lookup.py\nUnassigned\nWrites: rate" in lookup
    link = "RATE_CHECK reads `rate` from RATE_LOOKUP (src/harbour_steps/rate/step_check.py, line 3)"
    assert link in lookup
    assert link in head_and_body(rows["RATE_CHECK"])[1]
    _head, faulty = head_and_body(rows["OLD_FAULTY"])
    assert "Workflow file not found" in faulty and "No description in the agent list." in faulty


def test_b3_a_link_without_a_clear_field_still_shows_file_and_line(settings, monkeypatch):
    texts = demo_texts()
    texts["src/" + CHECK_STEP] = (
        'def run(state):\n    show(state["step_results"]["RATE_LOOKUP"])\n    return {}\n')
    index_dir().mkdir()
    save_links(make_links(texts, policy_of(settings)), index_dir())

    body = head_and_body(rows_of(page.agents_view(settings, None))["RATE_CHECK"])[1]
    assert ("RATE_CHECK reads RATE_LOOKUP, field not clear "
            "(src/harbour_steps/rate/step_check.py, line 2)") in body
    assert "Writes: none (not every write is clear)" not in body


def test_t2_the_search_finds_names_in_any_spelling_and_descriptions(settings):
    rebuild(settings)

    for text in ("rate check", "RATE_CHECK", "ratecheck"):
        assert list(rows_of(page.agents_search(settings, text))) == ["RATE_CHECK"]
    assert list(rows_of(page.agents_search(settings, "final answer"))) == ["ANSWER_WRITER"]
    assert len(rows_of(page.agents_search(settings, None))) == 4
    assert "No agent matches." in all_text(page.agents_search(settings, "zzz"))


def test_the_typed_search_stays_when_the_view_is_drawn_again(settings):
    rebuild(settings)
    view = page.agents_view(settings, "lookup")

    assert by_id(view, "adm-agent-search").value == "lookup"
    assert list(rows_of(view)) == ["RATE_LOOKUP"]


def test_b5_the_view_has_no_button_that_changes_something(settings):
    rebuild(settings)

    assert components(page.agents_view(settings, None), "Button") == []


def test_g38_6_opening_and_searching_change_nothing(settings):
    rebuild(settings)
    before = get_active_version(settings.db_path), read_tags()

    page.agents_view(settings, None)
    page.agents_search(settings, "rate")

    assert (get_active_version(settings.db_path), read_tags()) == before


# --- B7 and T4 ---


def test_b7_the_address_opens_the_view(settings):
    assert tab_and_view(VIEW_ADDRESS) == ("capability", "agents")
    rebuild(settings)
    content = page.admin_content(settings, ADMIN_PATH, VIEW_ADDRESS)

    assert by_id(content, "adm-cat-view").value == "agents"
    assert pane(content).style == {} and len(rows_of(pane(content))) == 4
    assert by_id(content, "adm-cat-pane-caps").style == {"display": "none"}


def test_t4_a_developer_gets_the_refusal_on_the_address(settings, monkeypatch):
    rebuild(settings)
    person = {"lan_id": "DEV002", "name": "Dev Two", "role": "Developer"}
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setattr(page, "current_user", lambda _settings: person)
    denied = []

    content = page.admin_content(settings, ADMIN_PATH, VIEW_ADDRESS, on_denied=denied.append)

    assert denied == [ADMIN_PATH + VIEW_ADDRESS]
    assert pane(content) is None and "RATE_CHECK" not in all_text(content)
