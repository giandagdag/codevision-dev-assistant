"""Fix G41 step 2 (B2, C2, C7): the run's own space, the counters and the last model names."""

import json
import threading

import pytest
import requests

from agents import da_rejected_reply_log
from agents.da_admin_index import index_dir
from agents.da_admin_modules import module_paths
from agents.da_build_agent import get_build_client
from agents.da_code_index import PIECES_NAME
from agents.da_cut_reply import Tries
from agents.da_llm_client import LLMClientError, LLMReply, get_llm_client
from agents.da_models_seen import FILE_NAME, models_seen, remember, scorecard_dir
from agents.da_rejected_reply_log import write_rejected_reply
from agents.da_scorecard_space import Space, current_space, in_space
from tests.test_da_g40_cut_client import claude  # noqa: F401  (a fixture)
from tests.test_da_llm_client import claude_settings
from tests.test_da_llm_client_onprem import FakePost, onprem_settings, reply_with


def _answer(text="hello", reason="stop", model="made-up-2", **usage):
    choice = {"message": {"content": text}, "finish_reason": reason}
    body = {"choices": [choice], "model": model, "usage": usage or None}
    return reply_with(200, body, text="{}")


@pytest.fixture
def space(tmp_path):
    own = tmp_path / "own"
    (own / "index").mkdir(parents=True)
    pieces = {"pieces": [{"path": "src/agents/sample.py"}]}
    (own / "index" / PIECES_NAME).write_text(json.dumps(pieces), encoding="utf-8")
    return Space(own / "index", own / "rejected.log", tmp_path / "scorecard")


@pytest.fixture
def real_index(monkeypatch, tmp_path):
    folder = tmp_path / "real_index"
    folder.mkdir()
    pieces = {"pieces": [{"path": "src/real/program.py"}]}
    (folder / PIECES_NAME).write_text(json.dumps(pieces), encoding="utf-8")
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(folder))
    return folder


def _in_other_thread(work):
    found = []
    thread = threading.Thread(target=lambda: found.append(work()))
    thread.start()
    thread.join()
    return found[0]


def test_the_index_and_the_log_follow_the_space_in_its_own_thread_only(space, real_index):
    with in_space(space):
        assert (index_dir(), module_paths()) == (space.index_dir, ["src/agents/sample.py"])
        write_rejected_reply("CVDA-2026-0001", 1, "onprem", "m", ["bad"], "raw text")
        other = _in_other_thread(lambda: (index_dir(), module_paths(), current_space()))
        assert other == (real_index, ["src/real/program.py"], None)
    assert "raw text" in space.reply_log.read_text(encoding="utf-8")
    assert not da_rejected_reply_log.LOG_FILE.exists()
    assert (index_dir(), module_paths()) == (real_index, ["src/real/program.py"])


def test_the_space_ends_also_after_an_error(space):
    with pytest.raises(RuntimeError), in_space(space):
        raise RuntimeError("stop")
    assert current_space() is None


def test_calls_cuts_tokens_and_the_model_are_counted(space, make_settings, monkeypatch):
    beats = []
    space.beat = lambda: beats.append(1)
    answers = [
        _answer(prompt_tokens=10, completion_tokens=5),
        _answer("half", "length", prompt_tokens=1, completion_tokens=2),
        _answer(),
    ]
    monkeypatch.setattr(requests, "post", FakePost(*answers))
    client = get_llm_client("generator", onprem_settings(make_settings))
    with in_space(space):
        for _ in answers:
            client.complete("hi")
    counts = space.counts
    assert (counts.calls, counts.cut, counts.unusable) == (3, 1, 0)
    assert (counts.prompt_tokens, counts.completion_tokens) == (11, 7)
    assert counts.models == {"generator": "made-up-2"}
    assert len(beats) == 6  # before and after each call


def test_no_token_counts_from_the_server_stays_unknown(space, make_settings, monkeypatch):
    monkeypatch.setattr(requests, "post", FakePost(_answer()))
    with in_space(space):
        get_llm_client("generator", onprem_settings(make_settings)).complete("hi")
    assert space.counts.prompt_tokens is None


@pytest.mark.parametrize(
    ("bad", "in_a_row", "unusable"),
    [
        (reply_with(401, {}, text="no"), 1, 0),  # not reached: a connection error
        (reply_with(400, {}, text="too large"), 0, 1),  # it did answer
        (_answer(""), 0, 1),
    ],
)
def test_a_failed_call(space, make_settings, monkeypatch, bad, in_a_row, unusable):
    monkeypatch.setattr(requests, "post", FakePost(bad))
    client = get_llm_client("generator", onprem_settings(make_settings))
    with in_space(space), pytest.raises(LLMClientError):
        client.complete("hi")
    assert space.counts.calls == 1
    assert (space.failed_in_a_row, space.counts.unusable) == (in_a_row, unusable)


def test_a_good_answer_starts_the_count_of_failed_calls_again(space, make_settings, monkeypatch):
    refused = reply_with(401, {}, text="no")
    monkeypatch.setattr(requests, "post", FakePost(refused, refused, _answer(), refused))
    client = get_llm_client("generator", onprem_settings(make_settings))
    seen = []
    with in_space(space):
        for _ in range(4):
            try:
                client.complete("hi")
            except LLMClientError:
                pass
            seen.append(space.failed_in_a_row)
    assert seen == [1, 2, 0, 1]


@pytest.mark.parametrize(("cut", "unusable"), [(False, 1), (True, 0)])
def test_an_answer_the_app_cannot_use_is_counted_once(space, cut, unusable):
    reply = LLMReply("words", "onprem", "m", cut=cut)
    with in_space(space):
        Tries(None, "understand", 2).accept(reply, usable=False)
        Tries(None, "understand", 2).accept(LLMReply("{}", "onprem", "m"), usable=True)
    assert space.counts.unusable == unusable


# --- the last model names (C7) ---


def test_the_model_name_is_remembered_for_each_role(make_settings, monkeypatch):
    settings = onprem_settings(make_settings)
    answers = [_answer(model="a"), _answer(model="b"), _answer(model="c")]
    monkeypatch.setattr(requests, "post", FakePost(*answers))
    get_llm_client("generator", settings).complete("hi")
    get_build_client(settings, "generator").complete("hi")
    folder = scorecard_dir(settings.db_path)
    assert models_seen(folder) == {"generator": "a", "generator for code": "b"}
    get_llm_client("generator", settings).complete("hi")  # the same name in our settings
    assert models_seen(folder)["generator"] == "c"


def test_a_run_remembers_in_the_real_folder(space, make_settings, monkeypatch, tmp_path):
    temporary = onprem_settings(make_settings, db_path=tmp_path / "temporary" / "try.db")
    monkeypatch.setattr(requests, "post", FakePost(_answer(model="a")))
    with in_space(space):
        get_llm_client("generator", temporary).complete("hi")
    assert models_seen(space.scorecard_dir) == {"generator": "a"}
    assert not (tmp_path / "temporary").exists()


def test_claude_says_its_own_model_name(claude, make_settings, monkeypatch):  # noqa: F811
    import anthropic

    claude(("hello", "end_turn"))
    plain = anthropic.Anthropic

    class Named(plain):
        def _create(self, **request):
            answer = super()._create(**request)
            answer.model = "made-up-claude-2026"
            return answer

    monkeypatch.setattr(anthropic, "Anthropic", Named)
    settings = claude_settings(make_settings)
    reply = get_llm_client("generator", settings).complete("hi")
    assert (reply.model, reply.reported) == (settings.claude_generator_model, "made-up-claude-2026")
    seen = models_seen(scorecard_dir(settings.db_path))
    assert seen == {"generator": "made-up-claude-2026"}


def test_the_fake_ai_is_never_remembered(make_settings):
    settings = make_settings()
    get_llm_client("generator", settings).complete("hi")
    assert not scorecard_dir(settings.db_path).exists()


def test_a_file_that_cannot_be_written_or_read_never_stops_a_call(tmp_path):
    blocked = tmp_path / "scorecard"
    blocked.write_text("a file, not a folder", encoding="utf-8")
    remember(blocked, "generator", "a")
    assert models_seen(blocked) == {}

    folder = tmp_path / "damaged"
    folder.mkdir()
    (folder / FILE_NAME).write_text("{half", encoding="utf-8")
    assert models_seen(folder) == {}
    remember(folder, "generator", "a")
    assert models_seen(folder) == {"generator": "a"}
