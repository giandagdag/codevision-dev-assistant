"""G38 step 5 (C7, T8, G38-5): the AI gets facts about the agent's files he did not tick. Never
code, and never as something to change."""

import pytest

from agents import da_approach_agent, da_approach_flow
from agents import da_build_agent as build_agent
from agents import da_enhance_flow as enhance
from agents.da_approach_agent import ApproachContext, format_enhance
from agents.da_enhance_agent import build_today_prompt
from agents.da_enhance_agents import BACKGROUND_NOTE, BACKGROUND_TITLE, background_facts
from agents.da_prompt_fill import information
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_g31_demo import demo_texts
from tests.da_g38_enhance import (  # noqa: F401  (harbour is a fixture)
    AGENT_FILES,
    CHECK_FLOW,
    CHECK_STEP,
    LIMITS,
    LOOKUP_FLOW,
    LOOKUP_STEP,
    WRITER_STEP,
    harbour,
)
from tests.test_da_enhance_approach import accepted_net_request, make_discovery
from tests.test_da_enhance_discover import confirmed_enhance

STEP_LINE = (f"- {CHECK_STEP}: functions: do_step_check; fields it writes: ok of RATE_CHECK; "
             "fields it reads: rate of RATE_LOOKUP")  # fmt: skip


def confirmed(harbour, text: str, *paths: str) -> str:  # noqa: F811
    view = harbour.find(text)
    picks = dict.fromkeys(paths, "Rates")
    enhance.confirm_targets(harbour.settings, view.request_id, list(paths), picks, view.revision)
    return view.request_id


def facts(harbour, request_id: str) -> str:  # noqa: F811
    return background_facts(harbour.settings, request_id)


# --- the facts themselves ---


def test_t8_the_unticked_files_are_facts_and_never_code(harbour):  # noqa: F811
    text = facts(harbour, confirmed(harbour, "RATE_CHECK", CHECK_FLOW))

    assert text.splitlines() == [BACKGROUND_TITLE, "", BACKGROUND_NOTE, STEP_LINE]
    assert "not part of the change" in text and "SECRET_BODY" not in text and "def " not in text


def test_c7_a_field_of_its_own_agent_counts_as_read_too(harbour):  # noqa: F811
    texts = demo_texts()  # step_lookup.py belongs to RATE_LOOKUP only
    texts[LOOKUP_STEP] = 'def run(s):\n    show(s["step_results"]["RATE_LOOKUP"]["rate"])\n'
    harbour.save_agents(texts)

    text = facts(harbour, confirmed(harbour, "RATE_LOOKUP", LOOKUP_FLOW))

    assert text.endswith("fields it reads: rate of RATE_LOOKUP")


def test_every_file_ticked_or_nothing_confirmed_gives_no_background(harbour):  # noqa: F811
    assert facts(harbour, confirmed(harbour, "RATE_CHECK", CHECK_FLOW, CHECK_STEP)) == ""
    assert facts(harbour, harbour.find("RATE_CHECK").request_id) == ""
    assert facts(harbour, "CVDA-2026-0999") == ""  # not an Enhance request


def test_only_the_agent_he_ticked_a_file_of_brings_background(harbour):  # noqa: F811
    text = facts(harbour, confirmed(harbour, "rate check and rate lookup", CHECK_FLOW))
    assert CHECK_STEP in text and LOOKUP_STEP not in text


def test_a_target_of_two_agents_brings_the_files_of_both_workflows_first(harbour):  # noqa: F811
    text = facts(harbour, confirmed(harbour, "answer writer and rate check", CHECK_STEP))

    lines = [line.split(":")[0] for line in text.splitlines() if line.startswith("- ")]
    assert lines[:2] == ["- src/harbour_flows/answer/flow_writer.py", f"- {CHECK_FLOW}"]
    assert lines[2:] == [f"- {WRITER_STEP}"]


def test_at_most_twenty_files_and_thirty_names(harbour):  # noqa: F811
    texts, more = demo_texts(), [f"src/harbour_steps/rate/step_x{n}.py" for n in range(23)]
    for path in more:
        texts[CHECK_FLOW] += f"\nfrom harbour_steps.rate import {path[23:-3]}\n"
    harbour.save_agents(texts | dict.fromkeys(more, "x = 1\n"))
    harbour.save_pieces([*AGENT_FILES, *more])

    lines = facts(harbour, confirmed(harbour, "RATE_CHECK", CHECK_FLOW)).splitlines()

    assert len([line for line in lines if line.startswith("- src/")]) == 20
    assert lines[-1] == "- and 4 more"  # 23 new ones and step_check.py


@pytest.mark.parametrize("change", ["restricted", "gone", "damaged", "no links"])
def test_the_index_of_now_decides_what_is_told(harbour, change):  # noqa: F811
    request_id = confirmed(harbour, "RATE_CHECK", CHECK_FLOW)
    if change == "restricted":
        harbour.save_pieces(AGENT_FILES, {CHECK_STEP: {"restricted": True}})
    elif change == "gone":
        harbour.save_pieces([path for path in AGENT_FILES if path != CHECK_STEP])
    elif change == "damaged":
        (harbour.folder / "da_code_index.json").write_text("{broken", encoding="utf-8")
    else:
        (harbour.folder / "da_agent_links.json").unlink()
    assert facts(harbour, request_id) == ""


def test_a_field_name_can_never_start_a_line_of_its_own(harbour):  # noqa: F811
    texts = demo_texts()
    texts[CHECK_STEP] = (
        'def run(s):\n    return {"step_results": {"RATE_CHECK": {"a\\n- Target (x": 1}}}\n')
    harbour.save_agents(texts)

    lines = facts(harbour, confirmed(harbour, "RATE_CHECK", CHECK_FLOW)).splitlines()

    assert "a - Target (x of RATE_CHECK" in lines[-1] and len(lines) == 4


# --- where they go ---


def test_the_draft_drops_the_background_before_it_drops_the_code():
    files = {LIMITS: "def format_expiry(day):\n    return str(day)\n"}
    background = BACKGROUND_TITLE + "\n" + "x" * 500
    plain, _ = build_today_prompt("p", "r", files, 100_000)
    full, _ = build_today_prompt("p", "r", files, 100_000, background)

    block = information("background", background)
    assert full.replace(block, "") == plain and background in full
    assert build_today_prompt("p", "r", files, len(full) - 1, background) == (plain, False)
    shorter, names_only = build_today_prompt("p", "r", files, len(plain) - 1, background)
    assert names_only and background not in shorter


def test_the_approach_section_ends_with_the_background():
    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1, kind="enhance",
                           targets=[LIMITS], functions_in_scope=["format_expiry"])
    context = ApproachContext(None, record, make_discovery(), None, background="## B\nfacts")
    assert format_enhance(context).endswith("format_expiry\n\n## B\nfacts\n")


@pytest.fixture
def prompts(monkeypatch):
    """Every message to the scripted AI, by the client that got it."""
    seen = {"build": [], "approach": []}
    clients = {"build": build_agent.ScriptedBuildClient,
               "approach": da_approach_agent.ScriptedApproachClient}  # fmt: skip
    for name, client in clients.items():
        def spy(self, prompt, system=None, _name=name, _real=client.complete):
            seen[_name].append(prompt)
            return _real(self, prompt, system)

        monkeypatch.setattr(client, "complete", spy)
    return seen


def with_limits_in_rate_check(harbour) -> None:  # noqa: F811
    """The made-up limits program, which has a whole path to the Approach, as a step file."""
    texts = demo_texts()
    texts[CHECK_FLOW] += "\nfrom agents import limits_expiry_report\n"
    harbour.save_agents(texts | {LIMITS: "x = 1\n"})


def test_g38_5_the_draft_and_the_approach_get_the_facts_and_only_the_ticked_file_is_a_target(
    harbour, prompts, tmp_path  # noqa: F811
):
    with_limits_in_rate_check(harbour)

    request_id = accepted_net_request(harbour.settings, tmp_path)
    view = da_approach_flow.start_approach(harbour.settings, request_id, 0)

    assert view.record.targets == [LIMITS]
    assert [f.path for f in view.approach.plan.files] == [LIMITS]
    today = next(p for p in prompts["build"] if "describe what the program does today" in p)
    for prompt in (today, prompts["approach"][0]):
        assert BACKGROUND_NOTE in prompt and STEP_LINE in prompt
        assert f"- {CHECK_FLOW}: functions: do_flow_check" in prompt
        assert "SECRET_BODY" not in prompt
    others = [p for p in prompts["build"] if p is not today]
    assert not any(BACKGROUND_TITLE in p for p in others)  # the safety net stays as it was


def test_t9_a_request_without_a_card_sends_the_messages_of_before(
    harbour, prompts  # noqa: F811
):
    confirmed_enhance(harbour.settings)
    today = next(p for p in prompts["build"] if "describe what the program does today" in p)
    assert BACKGROUND_TITLE not in today
    with_limits_in_rate_check(harbour)
    harbour.change_policy(agent_standard_on=False)
    confirmed_enhance(harbour.settings)
    drafts = [p for p in prompts["build"] if "describe what the program does today" in p]
    assert drafts == [today, today]
