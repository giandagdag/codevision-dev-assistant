"""G31 step 7 (Part 5, T7, T8, G31-5): a build that takes away a field another agent still reads
gets a warning, and nothing else about the round changes. Made-up Harbour Loans agents only."""

import pytest

from agents import da_agent_yaml
from agents import da_build_checks as checks
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents.da_agent_links_store import make_links, save_links
from agents.da_agent_state import read_agent_files
from agents.da_llm_client import LLMReply
from agents.da_tester_flow import get_tester_view
from agents.da_tester_review import ARCH_PREFIX
from db_table_functions.db_tbl_da_rulebook import publish_first_version
from pydantic_classes.da_build_models import Contract, ContractFile
from tests.conftest import SEED_PUBLISHED_AT
from tests.da_build_play import MODIFY, ORIGINAL, RecordingFactory, ready_with_workspace, rounds_of
from tests.da_g31_demo import DEMO, ENTRIES, LIST_FILE
from tests.da_workspace_play import good_folder

LOOKUP_FLOW = "src/harbour_flows/rate/flow_lookup.py"
CHECK_FLOW = "src/harbour_flows/rate/flow_check.py"
LOOKUP_STEP = "src/harbour_steps/rate/step_lookup.py"
MORE_STEP = "src/harbour_steps/rate/step_more.py"
CHECK_STEP = "src/harbour_steps/rate/step_check.py"
GONE = (f"`rate` is gone from RATE_LOOKUP, but RATE_CHECK still reads it ({CHECK_STEP}, line 3).")
UNSURE = "Could not check whether RATE_LOOKUP still writes `rate`."


def step(fields: str) -> str:
    return f'def run(state):\n    return {{"step_results": {{"RATE_LOOKUP": {fields}}}}}\n'


@pytest.fixture
def policy(seed_rulebook, monkeypatch):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: ENTRIES)
    folders = [*seed_rulebook.policy.allowed_folders, "src/harbour_flows/rate",
               "src/harbour_steps/rate"]
    return seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "allowed_folders": folders})


@pytest.fixture
def workspace(policy):
    return read_agent_files(DEMO, policy)


def check(policy, workspace, files, *, earlier=None, start=None, planned=(), links="saved"):
    """One round on the Harbour folder. `earlier` = files written in rounds before this one."""
    earlier = earlier or {}
    planned = [*planned, *earlier, *files]
    if start is None:  # what the workspace holds of the planned files
        start = {p: workspace[p] for p in planned if p in workspace}
    context = checks.LayerAContext(
        planned_paths=planned, policy=policy,
        contract=Contract(files=[ContractFile(path=p, items=[]) for p in planned]),
        codevision_modules={"harbour_flows", "harbour_steps"},
        start_texts=start, agent_files=workspace | earlier | files,
        agent_links=make_links(workspace, policy) if links == "saved" else links,
    )
    return checks.check_layer_a(files, context)


def gone(result):
    return [(w.path, w.text) for w in result.warnings if w.code == "A14"]


# --- T7 ---


@pytest.mark.parametrize("fields", ["{}", '{"speed": 1}'], ids=["removed", "renamed"])
def test_t7_a_field_that_is_gone_names_both_agents_and_the_field(policy, workspace, fields):
    result = check(policy, workspace, {LOOKUP_STEP: step(fields)})

    assert gone(result) == [(LOOKUP_STEP, GONE)]
    assert result.ok  # W4: a warning, never a problem


def test_t7_a_field_moved_to_another_step_file_of_the_agent_is_not_gone(policy, workspace):
    flow_text = workspace[LOOKUP_FLOW] + "\nfrom harbour_steps.rate import step_more\n"
    moved = {LOOKUP_STEP: step("{}"), MORE_STEP: step('{"rate": 1}'), LOOKUP_FLOW: flow_text}

    assert gone(check(policy, workspace, moved)) == []


def test_t7_a_reader_fixed_in_the_same_round_gives_no_warning(policy, workspace):
    fixed = {LOOKUP_STEP: step('{"speed": 1}'),
             CHECK_STEP: workspace[CHECK_STEP].replace('"rate"', '"speed"')}

    assert gone(check(policy, workspace, fixed)) == []


def test_a_field_that_nobody_reads_may_go(policy, workspace):
    start = {LOOKUP_STEP: step('{"rate": 1, "term": 2}')}

    assert gone(check(policy, workspace, {LOOKUP_STEP: step('{"rate": 1}')}, start=start)) == []


def test_a_reader_outside_the_workspace_comes_from_the_saved_links(policy, workspace):
    links = make_links(workspace, policy)
    here = {p: t for p, t in workspace.items() if p != CHECK_STEP}

    result = check(policy, here, {LOOKUP_STEP: step("{}")}, links=links)

    assert gone(result) == [(LOOKUP_STEP, GONE)]


def test_a_reader_whose_workflow_is_not_in_the_workspace_still_counts(policy, workspace):
    links = make_links(workspace, policy)
    here = {p: t for p, t in workspace.items() if p != CHECK_FLOW}

    assert gone(check(policy, here, {LOOKUP_STEP: step("{}")}, links=links)) == [
        (LOOKUP_STEP, GONE)]


def test_a_shared_step_file_keeps_the_agent_whose_workflow_is_not_here(policy, workspace):
    """RATE_LOOKUP and RATE_CHECK share the reading step file; only the first workflow is here."""
    workspace[LOOKUP_FLOW] += "\nfrom harbour_steps.rate import step_check\n"
    links = make_links(workspace, policy)
    here = {p: t for p, t in workspace.items() if p != CHECK_FLOW}

    assert gone(check(policy, here, {LOOKUP_STEP: step("{}")}, links=links)) == [
        (LOOKUP_STEP, GONE)]


def test_a_reader_that_its_workflow_does_not_use_any_more_does_not_count(policy, workspace):
    unused = {LOOKUP_STEP: step("{}"), CHECK_FLOW: "class RateCheckFlow:\n    pass\n"}

    assert gone(check(policy, workspace, unused)) == []


def test_new_code_that_fills_a_local_dictionary_from_a_read_is_clear(policy, workspace):
    text = ('def run(state):\n    info = {"id": state["step_results"]["ANSWER_WRITER"]["id"]}\n'
            '    info["n"] = 1\n    return {"step_results": {"RATE_LOOKUP": {"speed": 1}}}\n')

    assert gone(check(policy, workspace, {LOOKUP_STEP: text})) == [(LOOKUP_STEP, GONE)]


def test_an_agent_list_that_cannot_be_read_uses_the_saved_agents(policy, workspace):
    links = make_links(workspace, policy)
    here = {p: t for p, t in workspace.items() if p != LIST_FILE}

    assert gone(check(policy, here, {LOOKUP_STEP: step("{}")}, links=links)) == [
        (LOOKUP_STEP, GONE)]


def test_a_switched_off_reader_is_named_as_such(policy, workspace, monkeypatch):
    agents = ENTRIES["harbour_agents"]
    off = {"harbour_agents": {**agents, "RATE_CHECK": {**agents["RATE_CHECK"], "enabled": False}}}
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: off)

    assert gone(check(policy, workspace, {LOOKUP_STEP: step("{}")})) == [
        (LOOKUP_STEP, GONE.replace("RATE_CHECK", "RATE_CHECK (Switched off)"))]


# --- W3 ---


@pytest.mark.parametrize("text", [
    "def run(state):\n    return make(state)\n",
    step("make(state)"),
    step('{"speed": 1, **more}'),
])  # fmt: skip
def test_w3_new_code_that_is_not_clear_gives_the_other_line(policy, workspace, text):
    assert gone(check(policy, workspace, {LOOKUP_STEP: text})) == [(LOOKUP_STEP, UNSURE)]


# --- choices 15 and 16, and a second build ---


def test_the_warning_stays_when_the_last_round_rewrites_another_file(policy, workspace):
    result = check(policy, workspace, {LOOKUP_FLOW: workspace[LOOKUP_FLOW]},
                   earlier={LOOKUP_STEP: step("{}")})

    assert gone(result) == [(LOOKUP_STEP, GONE)]


def test_a_second_build_compares_with_the_newest_known_text(policy, workspace):
    """After Refine the start text is what the build before wrote: the field was gone already."""
    result = check(policy, workspace, {LOOKUP_STEP: step('{"speed": 2}')},
                   start={LOOKUP_STEP: step('{"speed": 1}')})

    assert gone(result) == []


def test_a_file_this_request_creates_lost_nothing(policy, workspace):
    """An earlier round wrote the field in a new file and this round takes it out again."""
    workspace[LOOKUP_STEP] = step("{}")

    result = check(policy, workspace, {MORE_STEP: step("{}")},
                   earlier={MORE_STEP: step('{"rate": 1}')})

    assert gone(result) == []


def test_no_links_file_gives_no_warning(policy, workspace):
    assert gone(check(policy, workspace, {LOOKUP_STEP: step("{}")}, links=None)) == []


def test_t8_a_pinned_version_with_the_standard_off_gives_no_warning(policy, workspace):
    links = make_links(workspace, policy)
    off = policy.model_copy(update={"agent_standard_on": False})

    assert gone(check(off, workspace, {LOOKUP_STEP: step("{}")}, links=links)) == []


# --- a whole build ---

LOSES = '<<<<<<< FIND\n{"rate": 1}\n=======\n{"speed": 1}\n>>>>>>> REPLACE\n'
START = ORIGINAL + (
    '\n\ndef _run(state):\n    validate("book.xlsx")\n'
    '    return {"step_results": {"RATE_LOOKUP": {"rate": 1}}}\n')


class _RenamesTheField:
    """The scripted Generator, with one more edit in the existing file: `rate` becomes `speed`."""

    def __init__(self):
        self.factory = RecordingFactory()

    def __call__(self, settings, role):
        real = self.factory(settings, role)

        class Wrapped:
            model = real.model

            def complete(self, prompt, system=None):
                reply = real.complete(prompt, system)
                if reply.text.startswith("<<<<<<< FIND") and '{"rate": 1}' in prompt:
                    return LLMReply(text=reply.text + LOSES, provider="fake", model=real.model)
                return reply

        return Wrapped()


def build(settings, seed_rulebook, policy, index):
    """A build of the scripted request, whose existing file is a step file here. The scripted tests
    fake no model call, so that check (G30 T2) is off."""
    policy = policy.model_copy(update={
        "agent_step_files": [*policy.agent_step_files, MODIFY], "agent_llm_call": ""})
    publish_first_version(settings.db_path, seed_rulebook.model_copy(update={"policy": policy}),
                          "admin-0001", "v1", now=SEED_PUBLISHED_AT)
    save_links(index, settings.db_path.parent / "index")
    request_id, _ = ready_with_workspace(settings, good_folder(files={MODIFY: START}))
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    factory = _RenamesTheField()
    assert loop.run_build(settings, request_id, factory) == "done"
    return rounds_of(settings, request_id), get_tester_view(settings, request_id), factory


@pytest.fixture
def ready(make_settings, monkeypatch, workspace, policy):
    settings = make_settings()
    folder = settings.db_path.parent / "index"
    folder.mkdir(parents=True)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(folder))
    return settings, make_links(workspace, policy)


def test_g31_5_a_whole_build_warns_and_its_result_does_not_change(ready, seed_rulebook, policy):
    settings, links = ready

    rounds, view, factory = build(settings, seed_rulebook, policy, links)

    assert all(r.layer_a.ok and r.layer_b is not None for r in rounds)
    assert gone(rounds[-1].layer_a) == [(MODIFY, GONE)]
    assert f"{ARCH_PREFIX}{MODIFY}: {GONE}" in view.review.zone_warnings
    writer = factory.factory.prompts("generator")
    assert writer and not any("is gone from" in prompt for prompt in writer)  # W4


def test_t8_a_whole_build_with_the_standard_off_is_as_before(ready, seed_rulebook, policy):
    settings, links = ready
    off = policy.model_copy(update={"agent_standard_on": False})

    rounds, _, _ = build(settings, seed_rulebook, off, links)

    assert all(r.layer_a.ok and not r.layer_a.warnings for r in rounds)
