"""G38 step 4 (C1 to C6, C8, C9; T5, T6, T7, T9): the agent card of Enhance."""

import json

import pytest

from agents import da_enhance_flow as enhance
from agents.da_admin_tag_store import read_tags
from agents.da_agent_items import NO_DESCRIPTION
from agents.da_enhance_agents import named_agents, safe_index_files
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_enhance import EnhanceError, read_candidates, read_enhance_state
from db_table_functions.db_tbl_da_rulebook import get_active_version
from layouts.da_enhance_panel import (
    AGENT_LIST_LINE,
    NO_AGENT_FILES,
    enhance_buttons,
    find_panel,
)
from tests.da_g31_demo import demo_texts
from tests.da_g38_enhance import (  # noqa: F401  (harbour is a fixture)
    AGENT_FILES,
    CHECK_FLOW,
    CHECK_STEP,
    LIMITS,
    LOOKUP_FLOW,
    LOOKUP_STEP,
    WRITER_FLOW,
    WRITER_STEP,
    harbour,
    without_src,
)
from tests.da_tree import all_text
from tests.test_da_admin_page import walk


def cards_of(view) -> list[tuple[str, list[str]]]:
    return [(card.name, [c.path for c in card.files]) for card in view.agent_cards]


def ticks_of(view) -> list[str]:
    return [c.path for c in view.candidates if c.best_match]


def page_text(view) -> str:
    return " ".join(all_text(part) for part in find_panel(view))


def group_of(view):
    return next((c for part in find_panel(view) for c in walk(part)
                 if getattr(c, "id", None) == "da-pick-group"), None)  # fmt: skip


def boxes_of(view) -> list[str]:
    return [c.value for c in walk(group_of(view)) if type(c).__name__ == "Checkbox"]


# --- T5: found by the agent's name, by one of its files, by neither ---


@pytest.mark.parametrize("text", ["RATE_CHECK", "the rate check is slow", "fix RateCheck please"])
def test_t5_c1_three_spellings_give_the_card_with_the_workflow_ticked(harbour, text):  # noqa: F811
    view = harbour.find(text)  # the search itself finds nothing

    assert cards_of(view) == [("RATE_CHECK", [CHECK_FLOW, CHECK_STEP])]
    assert view.step == "e_pick" and ticks_of(view) == [CHECK_FLOW]
    assert [c.how_found for c in view.candidates] == ["agent", "agent"]
    assert group_of(view).value == [CHECK_FLOW]
    assert "Best match: `" + CHECK_FLOW in view.messages[-1].text
    text = page_text(view)
    assert "Checks a quoted rate against the table." in text and "On" in text
    assert text.count(AGENT_LIST_LINE) == 1
    boxes = [c for c in walk(group_of(view)) if type(c).__name__ == "Checkbox"]
    assert [b.description for b in boxes] == ["Rates", "Not in the catalog"]  # each its own


def test_t5_a_found_file_brings_the_card_of_its_agent(harbour):  # noqa: F811
    view = harbour.find("step_lookup", LOOKUP_STEP, LIMITS)

    assert cards_of(view) == [("RATE_LOOKUP", [LOOKUP_FLOW, LOOKUP_STEP])]
    assert ticks_of(view) == [LOOKUP_STEP] and view.candidates[0].how_found != "agent"
    assert "Reads the made-up rate table" in page_text(view)


def test_t5_neither_a_name_nor_a_file_gives_the_page_of_today(harbour):  # noqa: F811
    view = harbour.find("limits_expiry_report", LIMITS)

    assert view.agent_cards == [] and [c.path for c in view.candidates] == [LIMITS]
    assert group_of(view) is None and AGENT_LIST_LINE not in page_text(view)
    events = list_audit_events(harbour.settings.db_path, view.request_id)
    searched = next(e for e in events if e.event_type == "enhance_search")
    assert "agents" not in searched.details


def test_c3_the_best_match_of_the_search_stays_the_only_tick(harbour):  # noqa: F811
    view = harbour.find("rate check: limits_expiry_report", LIMITS)

    assert ticks_of(view) == [LIMITS]
    assert cards_of(view) == [("RATE_CHECK", [CHECK_FLOW, CHECK_STEP])]
    # the file outside any agent stays in the list as today (C2)
    assert boxes_of(view) == [CHECK_FLOW, CHECK_STEP, LIMITS]


def test_c1_at_most_two_cards_and_the_agent_of_the_best_match_first(harbour):  # noqa: F811
    text = "answer writer, rate lookup and rate check: do_step_check"
    view = harbour.find(text, CHECK_STEP)

    # step_check.py belongs to ANSWER_WRITER and RATE_CHECK; the text names ANSWER_WRITER first
    assert [name for name, _ in cards_of(view)] == ["ANSWER_WRITER", "RATE_LOOKUP"]
    view = harbour.find("rate lookup, then rate check: do_step_check", CHECK_STEP)
    assert [name for name, _ in cards_of(view)] == ["RATE_CHECK", "RATE_LOOKUP"]


@pytest.mark.parametrize("text, names", [
    ("rate_check", ["RATE_CHECK"]),  # RATE lies inside it
    ("RATE  CHECK and the rate", ["RATE_CHECK", "RATE"]),
    ("rate_lookup after RATECHECK", ["RATE_LOOKUP", "RATE_CHECK"]),
    ("the crate checker, separate checks", []),
    ("", []),
])  # fmt: skip
def test_c1_a_name_counts_as_a_whole_word_and_the_longest_wins(text, names):
    assert named_agents(text, ["RATE", "RATE_CHECK", "RATE_LOOKUP", " _ "]) == names


def test_c2_a_switched_off_agent_says_so_and_no_description_too(harbour):  # noqa: F811
    assert "Switched off" in page_text(harbour.find("ANSWER_WRITER"))
    texts = demo_texts() | {"src/harbour_flows/rate/flow_old.py": "x = 1\n"}
    harbour.save_agents(texts)
    harbour.save_pieces([*AGENT_FILES, "src/harbour_flows/rate/flow_old.py"])

    view = harbour.find("OLD_FAULTY")

    assert NO_DESCRIPTION in page_text(view)
    assert ticks_of(view) == ["src/harbour_flows/rate/flow_old.py"]  # one file, still a card
    assert group_of(view).value == ["src/harbour_flows/rate/flow_old.py"]


# --- the buttons and the table ---


def test_only_found_files_and_the_best_match_have_a_button_and_a_row(harbour):  # noqa: F811
    view = harbour.find("RATE_CHECK", LIMITS)
    keys = [key for key, _label in enhance_buttons(view)]

    assert keys == [f"pick|{CHECK_FLOW}|", "fix", "help"]
    table = all_text(find_panel(view)[0])
    assert CHECK_FLOW in table and "Agent" in table and CHECK_STEP not in table


# --- T6 and T7: ticks and confirm ---


def test_t6_a_shared_file_has_two_boxes_and_is_saved_once(harbour):  # noqa: F811
    view = harbour.find("answer writer and rate check")

    assert cards_of(view) == [
        ("ANSWER_WRITER", [WRITER_FLOW, WRITER_STEP, CHECK_STEP]),
        ("RATE_CHECK", [CHECK_FLOW, CHECK_STEP]),
    ]
    assert boxes_of(view).count(CHECK_STEP) == 2  # the same value in one group: one tick (C4)
    assert [c.path for c in view.candidates].count(CHECK_STEP) == 1
    done = enhance.confirm_targets(
        harbour.settings, view.request_id, [CHECK_FLOW, CHECK_STEP], {CHECK_STEP: "Rates"},
        view.revision,
    )
    assert [t.path for t in done.targets] == [CHECK_FLOW, CHECK_STEP]
    assert [t.how_found for t in done.targets] == ["agent", "agent"]
    assert done.agent_cards == []


def test_t7_a_path_that_no_search_or_card_showed_is_refused(harbour):  # noqa: F811
    view = harbour.find("RATE_CHECK")
    for path in (LOOKUP_STEP, "src/configs/harbour_agents.yaml"):  # C6: never the list file
        with pytest.raises(EnhanceError, match="Search for it first"):
            enhance.confirm_targets(harbour.settings, view.request_id, [path], {}, view.revision)


def test_c8_more_ticks_than_the_plan_limit_is_refused_as_today(harbour):  # noqa: F811
    harbour.change_policy(max_files=1)
    view = harbour.find("RATE_CHECK")
    with pytest.raises(EnhanceError, match="At most 1 programs"):
        enhance.confirm_targets(harbour.settings, view.request_id, [CHECK_FLOW, CHECK_STEP],
                                {CHECK_STEP: "Rates"}, view.revision)  # fmt: skip


def test_g38_6_no_capability_changes_by_a_search_and_a_confirm(harbour):  # noqa: F811
    before = get_active_version(harbour.settings.db_path), read_tags()
    view = harbour.find("RATE_CHECK")
    enhance.confirm_targets(harbour.settings, view.request_id, [CHECK_FLOW], {}, view.revision)
    assert (get_active_version(harbour.settings.db_path), read_tags()) == before


# --- the safety filter (plan choice 20) ---


@pytest.mark.parametrize("flags", [{"deprecated": True}, {"restricted": True}])
def test_a_deprecated_or_restricted_agent_file_is_never_offered(harbour, flags):  # noqa: F811
    harbour.save_pieces(AGENT_FILES, {CHECK_STEP: flags})

    view = harbour.find("RATE_CHECK")

    assert cards_of(view) == [("RATE_CHECK", [CHECK_FLOW])]
    with pytest.raises(EnhanceError, match="Search for it first"):
        enhance.confirm_targets(harbour.settings, view.request_id, [CHECK_STEP], {}, view.revision)


def test_a_secret_looking_agent_file_is_never_offered(harbour):  # noqa: F811
    secret = "src/harbour_steps/rate/step_secret.py"
    texts = demo_texts()
    texts[CHECK_FLOW] += "\nfrom harbour_steps.rate import step_secret\n"
    harbour.save_agents(texts | {secret: "x = 1\n"})
    harbour.save_pieces([*AGENT_FILES, secret])

    view = harbour.find("RATE_CHECK")

    assert cards_of(view) == [("RATE_CHECK", [CHECK_FLOW, CHECK_STEP])]
    assert secret not in safe_index_files(harbour.folder)


def test_a_named_agent_without_a_file_he_may_pick_says_so(harbour):  # noqa: F811
    view = harbour.find("OLD_FAULTY")  # its workflow file was not found

    assert (view.step, view.candidates) == ("e_find", [])
    assert "The agent list names OLD_FAULTY, but none" in view.messages[-1].text
    text = page_text(view)
    assert "OLD_FAULTY" in text and NO_AGENT_FILES in text
    assert group_of(view) is None and "Yes, these are the programs" not in text
    again = harbour.find("limits_expiry_report", LIMITS, view=view)  # a new search clears the card
    assert again.agent_cards == [] and [c.path for c in again.candidates] == [LIMITS]


# --- C9 and T9: no agent data means today's Enhance ---


def same_as_today(view) -> bool:
    return (view.agent_cards, [c.path for c in view.candidates]) == ([], [LIMITS])


def test_t9_the_standard_off_in_the_rulebook_of_the_request(harbour):  # noqa: F811
    pinned = enhance.start_enhance_request(harbour.settings)  # made while the standard is on
    harbour.change_policy(agent_standard_on=False)

    text = "RATE_CHECK limits_expiry_report"
    assert same_as_today(harbour.find(text, LIMITS))
    assert cards_of(harbour.find(text, LIMITS, view=pinned))  # Q12: it keeps its own version
    pinned_off = enhance.start_enhance_request(harbour.settings)
    harbour.change_policy(agent_standard_on=True)
    assert same_as_today(harbour.find(text, LIMITS, view=pinned_off))


@pytest.mark.parametrize("name, text", [
    ("da_code_index.json", None), ("da_code_index.json", "{broken"),
    ("da_code_index.json", '{"build_id": "t", "pieces": null}'),
    ("da_agent_links.json", None), ("da_agent_links.json", "{broken"),
])  # fmt: skip
def test_a_missing_or_damaged_index_file_never_stops_the_search(
    harbour, name, text  # noqa: F811
):
    if text is None:
        (harbour.folder / name).unlink()
    else:
        (harbour.folder / name).write_text(text, encoding="utf-8")
    assert same_as_today(harbour.find("RATE_CHECK limits_expiry_report", LIMITS))


def test_a_links_file_of_g31_gives_no_card(harbour):  # noqa: F811
    path = harbour.folder / "da_agent_links.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for agent in data["agents"].values():
        del agent["description"], agent["needs"]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert same_as_today(harbour.find("RATE_CHECK limits_expiry_report", LIMITS))


def test_an_index_of_the_folder_src_itself_works_too(harbour):  # noqa: F811
    harbour.save_pieces(without_src(demo_texts()))
    view = harbour.find("RATE_CHECK")
    assert cards_of(view) == [
        ("RATE_CHECK", [CHECK_FLOW.removeprefix("src/"), CHECK_STEP.removeprefix("src/")])]


# --- later: a rebuild, an old saved state, the switch from card 1 ---


def test_after_a_rebuild_without_the_agent_its_files_stand_in_the_list(harbour):  # noqa: F811
    view = harbour.find("RATE_CHECK")
    (harbour.folder / "da_agent_links.json").unlink()

    view = enhance.get_enhance_view(harbour.settings, view.request_id)

    assert view.agent_cards == [] and boxes_of(view) == [CHECK_FLOW, CHECK_STEP]
    assert AGENT_LIST_LINE not in page_text(view)


def test_a_request_saved_before_g38_opens_as_it_was(harbour):  # noqa: F811
    view = harbour.find("limits_expiry_report", LIMITS)
    with open_db(harbour.settings.db_path) as conn:
        state = json.loads(conn.execute("SELECT state FROM da_enhance_state").fetchone()[0])
        del state["agent_cards"]
        conn.execute("UPDATE da_enhance_state SET state = ?", (json.dumps(state),))
    with open_db(harbour.settings.db_path) as conn:
        assert read_enhance_state(conn, view.request_id).agent_cards == []
        assert len(read_candidates(conn, view.request_id)) == 1
    assert same_as_today(enhance.get_enhance_view(harbour.settings, view.request_id))


@pytest.mark.parametrize("damaged", [False, True])
def test_the_switch_from_card_1_shows_the_agent_of_the_offered_file(
    harbour, monkeypatch, damaged  # noqa: F811
):
    from agents import da_understand_flow as understand
    from tests import da_play
    from tests.da_g38_enhance import search_index

    monkeypatch.setattr(enhance, "get_search_index", lambda _settings: search_index(CHECK_STEP))
    first = understand.create_understand_request(harbour.settings, "step_check is wrong")
    first = da_play.submit_form(harbour.settings, first)
    if damaged:
        (harbour.folder / "da_code_index.json").write_text("{broken", encoding="utf-8")

    view = enhance.switch_to_enhance(harbour.settings, first.request.request_id, first.revision)

    assert view.step == "e_pick" and ticks_of(view) == [CHECK_STEP]
    assert [name for name, _ in cards_of(view)] == (
        [] if damaged else ["ANSWER_WRITER", "RATE_CHECK"])
