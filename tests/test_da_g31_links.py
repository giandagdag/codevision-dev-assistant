"""G31 step 2 (T1, T2, L1 to L7): the agent links read from the code. Harbour Loans names only."""

import ast

import pytest

from agents import da_agent_links
from agents.da_agent_links import NOT_LISTED, NOT_READ, Read, file_reads, file_writes, read_links
from tests.da_g31_demo import DEMO, ENTRIES

AGENTS = ENTRIES["harbour_agents"]
NAMES = set(AGENTS)
LOOKUP_FLOW = "src/harbour_flows/rate/flow_lookup.py"
CHECK_FLOW = "src/harbour_flows/rate/flow_check.py"
LOOKUP_STEP = "src/harbour_steps/rate/step_lookup.py"
CHECK_STEP = "src/harbour_steps/rate/step_check.py"


@pytest.fixture
def policy(seed_rulebook):
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


def in_run(*lines):
    return ast.parse("def run(state):\n" + "".join(f"    {line}\n" for line in lines))


# --- reads (L3, L4) ---


@pytest.mark.parametrize("lines", [
    ['x = state["step_results"]["RATE_LOOKUP"]["rate"]'],
    ['x = state.get("step_results", {}).get("RATE_LOOKUP", {}).get("rate")'],
    ['x = state["step_results"].get("RATE_LOOKUP", {})["rate"]'],
    ['x = self.state["answer_parts"]["RATE_LOOKUP"]["rate"]'],
    ['found = state["step_results"].get("RATE_LOOKUP", {})', 'x = found.get("rate")'],
    ['found = state["step_results"]', 'x = found["RATE_LOOKUP"]["rate"]'],
    ['found: dict = state["step_results"]["RATE_LOOKUP"]', 'if not found:', '    return {}',
     'x = found["rate"]'],
    ['return {"ok": state["step_results"]["RATE_LOOKUP"]["rate"] > 0}'],
])  # fmt: skip
def test_t1_a_clear_read_gives_the_agent_and_the_field(policy, lines):
    reads, unclear = file_reads(in_run(*lines), NAMES, policy)

    assert [(r.agent, r.field) for r in reads] == [("RATE_LOOKUP", "rate")] and unclear == 0


@pytest.mark.parametrize("lines, line", [
    (['x = state["step_results"]["RATE_LOOKUP"]'], 2),
    (['x = state["step_results"]["RATE_LOOKUP"][name]'], 2),
    (['show(state["step_results"]["RATE_LOOKUP"])'], 2),
    (['found = state["step_results"]["RATE_LOOKUP"]', 'show(found)'], 3),  # passed on as a whole
    (['found = state["step_results"]["RATE_LOOKUP"]', 'x = found[name]'], 3),
    (['found = state["step_results"]["RATE_LOOKUP"]', 'if found:', '    pass'], 2),
    # set twice, and through a second local name: not followed (spec, out of scope)
    (['found = state["step_results"]["RATE_LOOKUP"]', 'found = {}', 'x = found["rate"]'], 2),
    (['a = state["step_results"]', 'b = a["RATE_LOOKUP"]', 'x = b["rate"]'], 3),
])  # fmt: skip
def test_t1_the_agent_is_clear_but_the_field_is_not(policy, lines, line):
    reads, unclear = file_reads(in_run(*lines), NAMES, policy)

    assert reads == [Read("RATE_LOOKUP", "", line)] and unclear == 0


@pytest.mark.parametrize("lines, count", [
    (['x = state["step_results"][name]["rate"]'], 1),
    (['x = state["step_results"].get(name, {})'], 1),
    (['found = state["step_results"].get(name, {})', 'x = found["rate"]'], 1),
    (['for name, result in state["step_results"].items():', '    show(result)'], 1),
    (['parts = state.get("step_results", {})', 'return {"answer": ", ".join(sorted(parts))}'], 0),
])  # fmt: skip
def test_l4_a_read_through_a_variable_name_is_only_counted(policy, lines, count):
    assert file_reads(in_run(*lines), NAMES, policy) == ([], count)


@pytest.mark.parametrize("lines", [
    ['x = labels["RATE_LOOKUP"]["rate"]'],
    ['x = labels.get("RATE_LOOKUP")'],
    ['x = "RATE_LOOKUP"'],
    ['x = state["question"]["RATE_LOOKUP"]'],  # a reserved state key (L6)
    ['x = state["step_results"]["NOT_AN_AGENT"]["rate"]'],
    ['state["step_results"]["RATE_LOOKUP"]["rate"] = 1'],  # a write, not a read
])  # fmt: skip
def test_l4_a_text_that_only_equals_an_agent_name_is_no_link(policy, lines):
    assert file_reads(in_run(*lines), NAMES, policy) == ([], 0)


def test_l6_a_result_key_that_is_also_reserved_gives_no_link(policy):
    both = policy.model_copy(update={"agent_reserved_keys": ["step_results"]})

    assert file_reads(in_run('x = state["step_results"]["RATE_LOOKUP"]["rate"]'), NAMES, both) == (
        [], 0)


def test_one_field_read_twice_is_one_read_at_its_first_line(policy):
    tree = in_run('found = state["step_results"]["RATE_LOOKUP"]', 'a = found["rate"]',
                  'b = found["rate"] + found["term"]')

    assert file_reads(tree, NAMES, policy)[0] == [
        Read("RATE_LOOKUP", "rate", 3), Read("RATE_LOOKUP", "term", 4)]


def test_a_name_in_another_function_is_another_name(policy):
    tree = ast.parse(
        'def first(state):\n    found = state["step_results"]["RATE_LOOKUP"]\n'
        '    return found["rate"]\n\ndef second(found):\n    return found["term"]\n')

    assert [r.field for r in file_reads(tree, NAMES, policy)[0]] == ["rate"]


# --- writes (L2) ---


@pytest.mark.parametrize("lines", [
    ['return {"step_results": {"RATE_LOOKUP": {"rate": 1, "term": 2}}}'],
    ['out = {"rate": 1, "term": 2}', 'return {"step_results": {"RATE_LOOKUP": out}}'],
    ['out = {"rate": 1, "term": 2}', 'show = out["rate"]', 'if state:', '    return {}',
     'return {"note": "x", "step_results": {"RATE_LOOKUP": out}}'],
])  # fmt: skip
def test_t1_a_clear_write_gives_the_fields(policy, lines):
    assert file_writes(in_run(*lines), policy, strict=True) == (
        {"RATE_LOOKUP": {"rate", "term"}}, True)


@pytest.mark.parametrize("lines", [
    ['return build(state)'],
    ['return state'],
    ['return {**state, "answer": 1}'],
    ['return {"step_results": found}'],
    ['return {"step_results": {name: {"rate": 1}}}'],
    ['return {"step_results": {"RATE_LOOKUP": build(state)}}'],
    ['return {"step_results": {"RATE_LOOKUP": {"rate": 1, **more}}}'],
    ['return {"step_results": {"RATE_LOOKUP": {name: 1}}}'],
    ['out = {}', 'out["rate"] = 1', 'return {"step_results": {"RATE_LOOKUP": out}}'],
    ['out = {"rate": 1}', 'out.update(more)', 'return {"step_results": {"RATE_LOOKUP": out}}'],
    ['out = {"rate": 1}', 'fill(out)', 'return {"step_results": {"RATE_LOOKUP": out}}'],
    ['out = {"rate": 1}', 'out = {}', 'return {"step_results": {"RATE_LOOKUP": out}}'],
    ['new = {"step_results": {"RATE_LOOKUP": {"rate": 1}}}', 'return new'],
])  # fmt: skip
def test_t1_any_other_shape_is_not_clear(policy, lines):
    assert file_writes(in_run(*lines), policy, strict=True)[1] is False


@pytest.mark.parametrize("line", [
    'state["step_results"]["RATE_LOOKUP"] = {"rate": 1}',
    'state["step_results"].update({"RATE_LOOKUP": {"rate": 1}})',
    'state.update(step_results={"RATE_LOOKUP": {"rate": 1}})',
    'state.update({"step_results": {"RATE_LOOKUP": {"rate": 1}}})',
])  # fmt: skip
def test_a_result_key_written_in_another_way_is_never_clear(policy, line):
    for strict in (True, False):
        assert file_writes(in_run(line, "return {}"), policy, strict)[1] is False


@pytest.mark.parametrize("lines", [
    ['info = {"id": state["step_results"]["ANSWER_WRITER"]["id"]}', 'info["n"] = 1'],
    ['info = {"id": state["step_results"]["ANSWER_WRITER"]["id"]}', 'info.update(n=1)'],
    ['k = state["step_results"]["ANSWER_WRITER"]["id"]', 'seen = {}', 'seen[k] = 1'],
    ['seen = {}', 'seen[state["step_results"]["ANSWER_WRITER"]["id"]] = 1'],
    ['info = {} if state["step_results"]["ANSWER_WRITER"]["id"] else {"a": 1}', 'info["n"] = 1'],
])  # fmt: skip
def test_a_local_dictionary_filled_from_a_read_is_no_write(policy, lines):
    tree = in_run(*lines, 'return {"step_results": {"RATE_LOOKUP": {"rate": 1}}}')

    assert file_writes(tree, policy, strict=True) == ({"RATE_LOOKUP": {"rate"}}, True)


@pytest.mark.parametrize("lines", [
    ['out = state["step_results"]', 'out["RATE_LOOKUP"] = {"rate": 1}'],
    ['out = state["step_results"]', 'mine = out["RATE_LOOKUP"]', 'mine["rate"] = 1'],
    ['state.setdefault("step_results", {})["RATE_LOOKUP"] = {"rate": 1}'],
    ['out = {"step_results": {}}', 'out.update(more)'],
    ['out = state.get("step_results") or {}', 'out["RATE_LOOKUP"] = {"rate": 1}'],
    ['out = state["step_results"] if state else {}', 'out["RATE_LOOKUP"] = {"rate": 1}'],
    ['(state.get("step_results") or {})["RATE_LOOKUP"] = {"rate": 1}'],
    ['(out := state["step_results"])', 'out["RATE_LOOKUP"] = {"rate": 1}'],
    ['out = state.get("step_results")', 'if out is None:', '    out = {}',
     'out["RATE_LOOKUP"] = {"rate": 1}'],  # set twice: one of its values is a result
    ['out = state["step_results"]', 'out |= {"RATE_LOOKUP": {"rate": 1}}'],
    ['a, out = 1, state["step_results"]', 'out["RATE_LOOKUP"] = {"rate": 1}'],
    ['out = out["step_results"]', 'out["RATE_LOOKUP"] = 1'],  # a name that is made from itself
])  # fmt: skip
def test_a_result_changed_through_a_local_name_is_not_clear(policy, lines):
    assert file_writes(in_run(*lines, "return {}"), policy, strict=True)[1] is False


def test_a_name_made_from_itself_does_not_loop(policy):
    tree = in_run("out = out['x']", "out['y'] = 1", "return {}")

    assert file_writes(tree, policy, strict=True) == ({}, True)


def test_a_long_chain_of_names_is_followed_once_per_name(policy, monkeypatch):
    """Each name twice on a line: walking every path again would double the work per line."""
    asked = []
    plain = da_agent_links._values_of
    monkeypatch.setattr(da_agent_links, "_values_of",
                        lambda name, scope: asked.append(name) or plain(name, scope))
    chain = [f"n{i} = n{i + 1}.get(1) or n{i + 1}.get(2)" for i in range(8)]

    assert file_writes(in_run(*chain, "n0['y'] = 1", "return {}"), policy, strict=True)[1] is True
    assert sorted(asked) == [f"n{i}" for i in range(9)]


def test_a_number_that_was_read_may_be_added_to(policy):
    tree = in_run('total = state["step_results"]["ANSWER_WRITER"]["n"]', "total += 1", "return {}")

    assert file_writes(tree, policy, strict=True) == ({}, True)


def test_a_helper_and_a_workflow_may_return_other_things(policy):
    helper = ast.parse('def clean(x):\n    return x.strip()\n\n'
                       'def run(state):\n    x = clean("a")\n'
                       '    return {"step_results": {"RATE_LOOKUP": {"rate": x}}}\n')

    assert file_writes(helper, policy, strict=True) == ({"RATE_LOOKUP": {"rate"}}, True)
    for flow in (LOOKUP_FLOW, CHECK_FLOW):
        tree = ast.parse((DEMO / flow).read_text(encoding="utf-8"))
        assert file_writes(tree, policy, strict=False) == ({}, True)


# --- all files together (L5 to L7, T2) ---


def demo_texts():
    names = [*DEMO.glob("src/harbour_flows/*/flow_*.py"), *DEMO.glob("src/harbour_steps/*/*.py")]
    return {p.relative_to(DEMO).as_posix(): p.read_text(encoding="utf-8") for p in names}


def test_g31_2_the_demo_gives_one_link_with_every_part(policy):
    """T2, two agents in one folder: RATE_LOOKUP and RATE_CHECK live in the same folders."""
    found = read_links(demo_texts(), AGENTS, policy)

    assert found["links"] == [{
        "reader": "RATE_CHECK", "file": CHECK_STEP, "line": 3, "writer": "RATE_LOOKUP",
        "field": "rate", "writer_file": LOOKUP_STEP,
    }]  # fmt: skip
    assert found["not_clear"] == 0 and found["differences"] == []
    assert found["files"][LOOKUP_STEP] == {
        "agents": ["RATE_LOOKUP"], "workflow": False, "clear": True,
        "writes": {"RATE_LOOKUP": ["rate"]}}
    assert found["files"][CHECK_FLOW]["agents"] == ["RATE_CHECK"]


def test_t2_a_step_file_of_two_agents_counts_for_both(policy):
    texts = demo_texts()
    texts[LOOKUP_FLOW] += "\nfrom harbour_steps.rate import step_check\n"
    texts["src/harbour_flows/answer/flow_writer.py"] += (
        "\nfrom harbour_steps.rate import step_check\n")

    found = read_links(texts, AGENTS, policy)

    assert found["files"][CHECK_STEP]["agents"] == ["ANSWER_WRITER", "RATE_CHECK", "RATE_LOOKUP"]
    # RATE_LOOKUP reads its own results there, and that is not a link (L6)
    assert [link["reader"] for link in found["links"]] == ["ANSWER_WRITER", "RATE_CHECK"]


def test_l5_two_files_write_the_field_so_the_file_stays_empty(policy):
    texts = demo_texts()
    texts["src/harbour_steps/rate/step_more.py"] = texts[LOOKUP_STEP]
    texts[LOOKUP_FLOW] += "\nfrom harbour_steps.rate import step_more\n"

    assert [x["writer_file"] for x in read_links(texts, AGENTS, policy)["links"]] == [""]


def test_l7_the_code_and_the_agent_list_disagree(policy):
    entries = {**AGENTS, "RATE_CHECK": {**AGENTS["RATE_CHECK"], "needs": ["ANSWER_WRITER"]}}

    assert read_links(demo_texts(), entries, policy)["differences"] == [
        {"agent": "RATE_CHECK", "other": "RATE_LOOKUP", "kind": NOT_LISTED},
        {"agent": "RATE_CHECK", "other": "ANSWER_WRITER", "kind": NOT_READ}]


def test_a_switched_off_agent_keeps_its_links(policy):
    entries = {**AGENTS, "RATE_CHECK": {**AGENTS["RATE_CHECK"], "enabled": False}}

    found = read_links(demo_texts(), entries, policy)

    assert found["agents"]["RATE_CHECK"]["enabled"] is False and len(found["links"]) == 1
    assert found["agents"]["RATE_LOOKUP"]["enabled"] is True


def test_what_cannot_be_read_is_counted_and_nothing_fails(policy):
    texts = demo_texts()
    texts[LOOKUP_STEP] = "def run(:\n"  # does not parse
    found = read_links(texts, AGENTS, policy)
    assert found["not_clear"] == 1 and found["files"][LOOKUP_STEP]["clear"] is False
    assert [link["writer_file"] for link in found["links"]] == [""]

    del texts[CHECK_FLOW]  # nobody imports the step file now: its agent is not known
    found = read_links(texts, AGENTS, policy)
    assert found["links"] == [] and found["not_clear"] == 2


def test_a_link_without_a_field_counts_as_not_clear(policy):
    texts = demo_texts()
    texts[CHECK_STEP] = 'def run(state):\n    show(state["step_results"]["RATE_LOOKUP"])\n'

    found = read_links(texts, AGENTS, policy)

    assert [(x["field"], x["writer_file"]) for x in found["links"]] == [("", LOOKUP_STEP)]
    assert found["not_clear"] == 1
