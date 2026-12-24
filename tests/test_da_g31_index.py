"""G31 step 3 (T3, T4, T5, S1 to S6): the agent links are saved beside the index.

Fake embedder only."""

import json
import shutil
import sys

import pytest

import da_build_code_index as build_module
from agents import da_admin_rebuild as rebuild
from agents import da_agent_links_store as store
from agents import da_agent_yaml
from agents.da_admin_index import recent_runs
from agents.da_code_graph import GRAPH_NAME, load_graph
from agents.da_code_index import FakeEmbedder
from agents.da_index_builds import KEPT_INDEX_COPIES, builds_dir, has_copy
from agents.da_index_rollback import roll_back
from da_build_code_index import build_index
from layouts.da_admin_index_panels import rebuild_status, recent_refreshes
from pydantic_classes.da_rulebook_models import IndexExclusion
from tests.da_g31_demo import DEMO, ENTRIES, LIST_FILE
from tests.test_da_g31_pins import check_today

GOOD_LINE = "Agent links: 1 link between 2 agents, 0 not clear"
CHECK_STEP = "src/harbour_steps/rate/step_check.py"
LOOKUP_STEP = "src/harbour_steps/rate/step_lookup.py"


@pytest.fixture
def demo(tmp_path):
    """A copy of the demo folder, so a test may change a file."""
    shutil.copytree(DEMO, tmp_path / "demo")
    return tmp_path / "demo"


@pytest.fixture
def out(tmp_path):
    return tmp_path / "idx"


@pytest.fixture
def policy(seed_rulebook, monkeypatch):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: ENTRIES)
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


def build(source, out, policy, mode="full", **more):
    return build_index(source, out, FakeEmbedder(), say=lambda _text: None, mode=mode,
                       agent_policy=policy, **more)


# --- S1, S2, S6 and T3 ---


@pytest.mark.parametrize("folder", ["src", "."])
def test_g31_2_s6_both_kinds_of_index_folder_give_the_same_links(demo, out, policy, folder):
    summary = build(demo / folder, out, policy)

    assert summary.saved and summary.agent_line == GOOD_LINE
    data = store.load_links(out)
    assert data["links"] == [{
        "reader": "RATE_CHECK", "file": CHECK_STEP, "line": 3, "writer": "RATE_LOOKUP",
        "field": "rate", "writer_file": LOOKUP_STEP,
    }]  # fmt: skip
    assert data["fingerprint"] == store.card_fingerprint(policy)


def test_t3_delta_gives_the_same_links_as_full(demo, out, policy, tmp_path):
    build(demo, out, policy)
    step = demo / CHECK_STEP
    step.write_text(step.read_text(encoding="utf-8").replace('"rate"', '"term"'), encoding="utf-8")

    delta = build(demo, out, policy, mode="delta")
    build(demo, tmp_path / "fresh", policy)

    assert delta.mode == "delta" and store.load_links(out)["links"][0]["field"] == "term"
    assert store.load_links(out) == store.load_links(tmp_path / "fresh")


def test_t3_delta_after_only_the_card_changed_gives_the_new_links(demo, out, policy):
    build(demo, out, policy)
    before = store.load_links(out)["fingerprint"]
    changed = policy.model_copy(update={"agent_result_keys": ["answer_parts"]})

    summary = build(demo, out, changed, mode="delta")

    assert (summary.mode, summary.reread) == ("delta", 0)
    assert store.load_links(out)["links"] == []
    assert store.load_links(out)["fingerprint"] == store.card_fingerprint(changed) != before


def test_a_delta_that_falls_back_to_full_keeps_the_links(demo, out, policy):
    build(demo, out, policy)

    class Longer(FakeEmbedder):
        def __init__(self):
            super().__init__(size=9)

    Longer.__name__ = "FakeEmbedder"  # the same name, another vector size
    step = demo / CHECK_STEP
    step.write_text(step.read_text(encoding="utf-8") + "\nX = 1\n", encoding="utf-8")
    summary = build_index(demo, out, Longer(), say=lambda _text: None, mode="delta",
                          agent_policy=policy)

    assert summary.saved and summary.mode == "full" and summary.agent_line == GOOD_LINE


def test_files_the_index_may_not_read_give_no_links(demo, out, policy):
    build(demo, out, policy, extra_exclusions=["*/step_check.py"])

    assert CHECK_STEP not in store.load_links(out)["files"]


def test_the_fingerprint_follows_the_card_only(policy):
    other_card = policy.model_copy(update={"agent_required_fields": ["module"]})
    other_setting = policy.model_copy(update={"build_max_rounds": policy.build_max_rounds + 1})

    assert store.card_fingerprint(other_card) != store.card_fingerprint(policy)
    assert store.card_fingerprint(other_setting) == store.card_fingerprint(policy)


# --- T4 and S3: no links, with the reason; the old links never stay ---


def missing_yaml(_text):
    raise da_agent_yaml.YamlMissing


def broken_yaml(_text):
    raise da_agent_yaml.YamlLoadError("bad", 3)


@pytest.mark.parametrize("loader, reason", [
    (missing_yaml, store.NO_PYYAML),
    (broken_yaml, store.LIST_BROKEN),
    (lambda _text: {"harbour_agents": {}}, store.LIST_EMPTY),
    (lambda _text: 1 / 0, "they could not be read (ZeroDivisionError)"),
])  # fmt: skip
def test_t4_a_list_that_cannot_be_used_says_why(demo, out, policy, monkeypatch, loader, reason):
    build(demo, out, policy)
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", loader)

    summary = build(demo, out, policy)

    assert summary.saved and summary.agent_line == f"Agent links: none, {reason}"
    assert store.load_links(out)["links"] == [] and store.load_links(out)["agents"] == {}


def test_t4_standard_off_and_no_list_file(demo, out, policy):
    build(demo, out, policy)
    off = policy.model_copy(update={"agent_standard_on": False})
    assert build(demo, out, off).agent_line == "Agent links: none, the Agent standard is off"
    assert store.load_links(out)["agents"] == {}

    (demo / LIST_FILE).unlink()
    summary = build(demo, out, policy)
    assert summary.saved
    assert summary.agent_line == "Agent links: none, the agent list was not found"


def test_t4_a_broken_python_file_is_counted(demo, out, policy):
    (demo / LOOKUP_STEP).write_text("def run(:\n", encoding="utf-8")

    summary = build(demo, out, policy)

    assert summary.saved
    assert summary.agent_line == "Agent links: 1 link between 2 agents, 1 not clear"


def test_agent_files_that_cannot_be_opened_never_fail_the_rebuild(demo, out, policy, monkeypatch):
    def locked(*_args):
        raise PermissionError("locked")

    monkeypatch.setattr(build_module, "_agent_texts", locked)
    summary = build(demo, out, policy)

    assert summary.saved and "could not be read (PermissionError)" in summary.agent_line


def test_a_links_file_that_cannot_be_written_goes_and_the_index_is_saved(
    demo, out, policy, monkeypatch
):
    build(demo, out, policy)
    real = store.Path.write_text

    def full_disk(path, *args, **more):
        if store.LINKS_NAME in path.name:
            raise OSError("disk full")
        return real(path, *args, **more)

    monkeypatch.setattr(store.Path, "write_text", full_disk)
    summary = build(demo, out, policy)

    assert summary.saved and summary.agent_line == f"Agent links: none, {store.NOT_SAVED}"
    assert not list(out.glob(store.LINKS_NAME + "*"))


def test_a_build_that_is_not_saved_keeps_the_old_links(demo, out, policy):
    build(demo, out, policy)
    before = (out / store.LINKS_NAME).read_bytes()

    summary = build(demo, out, policy, stop=lambda: True)

    assert not summary.saved and summary.agent_line == ""
    assert (out / store.LINKS_NAME).read_bytes() == before


def test_the_command_line_build_removes_the_old_links_and_says_so(
    demo, out, policy, monkeypatch, capsys
):
    build(demo, out, policy)
    monkeypatch.setenv("DA_CODE_INDEX_SOURCE", str(demo))
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(out))
    monkeypatch.setenv("DA_LLM_PROVIDER", "fake")
    monkeypatch.setattr(sys, "argv", ["da_build_code_index.py", "--fake"])

    assert build_module.main() == 0

    assert not (out / store.LINKS_NAME).exists()
    assert "Agent links: not read." in capsys.readouterr().out


@pytest.mark.parametrize("text", [
    "{nope", "[]", '{"agents": {}}',
    '{"agents": {}, "files": {}, "fingerprint": "x", "links": [{}]}',
    '{"agents": {"A": {}}, "files": {}, "fingerprint": "x", "links": []}',
    '{"agents": {}, "files": {"a": 1}, "fingerprint": "x", "links": []}',
])  # fmt: skip
def test_s5_a_damaged_or_missing_file_is_no_file(tmp_path, text):
    assert store.load_links(tmp_path) is None
    (tmp_path / store.LINKS_NAME).write_text(text, encoding="utf-8")
    assert store.load_links(tmp_path) is None


# --- T5: nothing else changes ---


def test_t5_the_numbers_of_today_are_the_same_with_links_saved(demo, out, policy, tmp_path):
    build(demo / "src", out, policy)
    build(demo / "src", tmp_path / "plain", None)

    assert store.load_links(out)["links"]
    assert (out / GRAPH_NAME).read_bytes() == (tmp_path / "plain" / GRAPH_NAME).read_bytes()
    check_today(load_graph(out))


# --- the job panel and the numbered builds ---


def admin_rebuild(demo, out, policy, mode="full"):
    scoped = policy.model_copy(update={
        "index_folder_scope": str(demo),
        "index_exclusions": [IndexExclusion(pattern="*/build/*", reason="r", kind="Build")]})
    return rebuild.start_rebuild(scoped, "Admin", embedder=FakeEmbedder(), directory=out,
                                 wait=True, mode=mode)


def test_s3_the_job_panel_shows_the_line(demo, out, policy):
    for mode in ("full", "delta"):
        admin_rebuild(demo, out, policy, mode)
        runs = recent_runs(out)
        assert runs[0]["agent_line"] == GOOD_LINE
        assert rebuild_status(None, runs).endswith(f" · {GOOD_LINE}")
        rows = json.dumps(recent_refreshes(runs[:1]).to_plotly_json(), default=str)
        assert GOOD_LINE in rows


def test_an_old_run_without_the_line_shows_as_before():
    run = {"started_by": "Admin", "started_at": "2026-12-20T10:00:00", "saved": True, "count": 3}

    assert rebuild_status(None, [run]) == "2026-12-20 10:00 Admin: ✅ Done, 3 pieces"
    assert "Agent links" not in json.dumps(recent_refreshes([run]).to_plotly_json(), default=str)


def test_use_build_brings_the_links_of_that_build_back(demo, out, policy):
    admin_rebuild(demo, out, policy)
    first = (out / store.LINKS_NAME).read_bytes()
    admin_rebuild(demo, out, policy.model_copy(update={"agent_standard_on": False}))
    assert (out / store.LINKS_NAME).read_bytes() != first

    assert roll_back(out, 1, "Admin")[0]

    assert (out / store.LINKS_NAME).read_bytes() == first


def test_a_build_from_before_g31_can_still_be_used(demo, out, policy):
    admin_rebuild(demo, out, policy)
    (builds_dir(out) / "1" / store.LINKS_NAME).unlink()  # as a build made before G31
    admin_rebuild(demo, out, policy)

    assert has_copy(out, 1) and roll_back(out, 1, "Admin")[0]

    assert store.load_links(out) is None  # links of a newer index never stand next to an old one


def test_old_copies_of_the_links_are_dropped_with_the_others(demo, out, policy):
    for _ in range(KEPT_INDEX_COPIES + 1):
        admin_rebuild(demo, out, policy)

    kept = [(builds_dir(out) / str(n) / store.LINKS_NAME).exists() for n in (1, 2)]
    assert kept == [False, True]
