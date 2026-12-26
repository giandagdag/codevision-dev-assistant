"""Fix G40 Part D: the clients say that a reply was cut, and one helper counts the tries (T15)."""

import logging
from types import SimpleNamespace

import anthropic
import pytest
import requests
from anthropic._base_client import BaseClient

from agents.da_build_agent import get_build_client
from agents.da_cut_reply import (
    CUT_NOTE,
    CutReplyError,
    Tries,
    ask_whole,
    json_is_whole,
    longer,
)
from agents.da_llm_client import (
    CLAUDE_NONSTREAMING_LIMIT,
    ContextTooLargeError,
    LLMClientError,
    LLMReply,
    get_llm_client,
)
from configs.da_config import ConfigError, load_settings
from tests.test_da_llm_client import claude_settings
from tests.test_da_llm_client_onprem import FakePost, onprem_settings, reply_with


def _onprem_answer(text, reason, **usage):
    choice = {"message": {"content": text}, "finish_reason": reason}
    return reply_with(200, {"choices": [choice], "model": "m", "usage": usage or None}, text="{}")


class _Claude:
    """Stands in for anthropic.Anthropic: the queued (text, stop_reason) pairs, the last repeats."""

    replies: list = []
    sent: list = []

    def __init__(self, api_key):
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **request):
        _Claude.sent.append(request)
        text, reason = _Claude.replies.pop(0) if len(_Claude.replies) > 1 else _Claude.replies[0]
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)] if text else [],
            stop_reason=reason,
            usage=SimpleNamespace(input_tokens=11, output_tokens=22),
        )


@pytest.fixture
def claude(monkeypatch):
    def use(*replies):
        _Claude.replies, _Claude.sent = list(replies), []
        monkeypatch.setattr(anthropic, "Anthropic", _Claude)
        return _Claude.sent

    return use


class _Scripted:
    """A test client with no length limit. An error in the list is raised."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text, cut = reply
        return LLMReply(text=text, provider="fake", model="m", cut=cut)


# --- the clients ---


@pytest.mark.parametrize(("reason", "cut"), [("length", True), ("stop", False), (None, False)])
def test_the_work_client_marks_a_cut_reply(make_settings, monkeypatch, reason, cut):
    monkeypatch.setattr(requests, "post", FakePost(_onprem_answer("half a fi", reason)))

    reply = get_llm_client("generator", onprem_settings(make_settings)).complete("hi")

    assert reply.cut is cut and reply.text == "half a fi"


@pytest.mark.parametrize(
    ("reason", "cut"), [("max_tokens", True), ("end_turn", False), (None, False)]
)
def test_the_home_client_marks_a_cut_reply(make_settings, claude, reason, cut):
    claude(("half a fi", reason))

    reply = get_llm_client("generator", claude_settings(make_settings)).complete("hi")

    assert reply.cut is cut
    assert reply.usage == {"prompt_tokens": 11, "completion_tokens": 22}


def test_a_cut_reply_without_text_differs_per_client(make_settings, monkeypatch, claude):
    """Plan choice 21: the work client names the cause at once, the home reply is asked again."""
    monkeypatch.setattr(requests, "post", FakePost(_onprem_answer("", "length")))
    with pytest.raises(LLMClientError, match="length limit before it wrote an answer"):
        get_llm_client("generator", onprem_settings(make_settings)).complete("hi")

    claude(("", "max_tokens"))
    reply = get_llm_client("generator", claude_settings(make_settings)).complete("hi")
    assert reply.cut and reply.text == ""


# --- the limits that are sent (T15) ---


def test_the_home_limits_are_settings_with_defaults():
    settings = load_settings(env_file=None, environ={})
    assert (settings.claude_max_tokens, settings.claude_max_tokens_build) == (4096, 16000)

    environ = {"DA_CLAUDE_MAX_TOKENS": "500", "DA_CLAUDE_MAX_TOKENS_BUILD": "900"}
    settings = load_settings(env_file=None, environ=environ)
    assert (settings.claude_max_tokens, settings.claude_max_tokens_build) == (500, 900)


@pytest.mark.parametrize("name", ["DA_CLAUDE_MAX_TOKENS", "DA_CLAUDE_MAX_TOKENS_BUILD"])
def test_a_bad_home_limit_names_the_setting(name):
    with pytest.raises(ConfigError, match=f"{name} is '0'"):
        load_settings(env_file=None, environ={name: "0"})


def test_the_home_client_sends_normal_build_and_doubled_limits(make_settings, claude):
    sent = claude(("ok", "end_turn"))
    settings = claude_settings(make_settings)
    normal, build = get_llm_client("generator", settings), get_build_client(settings, "generator")

    for client in (normal, longer(normal), build, longer(build)):
        client.complete("hi")

    # Twice 16,000 is more than the library accepts without streaming.
    assert [request["max_tokens"] for request in sent] == [4096, 8192, 16000, 21333]


def test_an_old_model_with_a_small_limit_gets_that_limit_at_the_first_try(make_settings, claude):
    sent = claude(("ok", "end_turn"))
    settings = claude_settings(make_settings, claude_generator_model="claude-opus-4-0")

    get_build_client(settings, "generator").complete("hi")

    assert sent[0]["max_tokens"] == 8192


def test_the_library_accepts_the_highest_limit_that_is_sent():
    # Only the library's own sum, without a client (it does not use `self`).
    check = BaseClient._calculate_nonstreaming_timeout
    assert check(None, CLAUDE_NONSTREAMING_LIMIT, None)
    with pytest.raises(ValueError, match="Streaming is required"):
        check(None, CLAUDE_NONSTREAMING_LIMIT + 1, None)


def test_the_work_client_sends_normal_build_doubled_and_no_limit(make_settings, monkeypatch):
    post = FakePost(_onprem_answer("ok", "stop"))
    monkeypatch.setattr(requests, "post", post)
    settings = onprem_settings(make_settings, onprem_max_tokens=800, onprem_max_tokens_build=2400)
    normal, build = get_llm_client("generator", settings), get_build_client(settings, "tester")
    without = get_llm_client("generator", onprem_settings(make_settings))

    for client in (normal, longer(normal), build, longer(build), without, longer(without)):
        client.complete("hi")

    limits = [call["json"].get("max_tokens") for call in post.calls]
    assert limits == [800, 1600, 2400, 4800, None, None]
    assert normal._max_tokens == 800  # the copy is doubled, never the client itself


# --- is the JSON whole? ---


@pytest.mark.parametrize(
    ("text", "whole"),
    [
        ('{"a": [1, 2]}', True),
        ('```json\n{"a": "}"}\n', True),
        ('Here it is: {"a": 1}\n``', True),
        # Words after the object: it may be a draft in the thinking of a model that sends no tag.
        ('I could answer {"verdict": "ok"} but wait, this asks to', False),
        ("<think>first {</think>[1, 2]", True),
        (r'{"a": "a \" and {"}', True),
        ('<THINK>first {</THINK>{"a": 1}', True),
        ('<think>Maybe {"verdict": "ok"} but wait', False),  # cut while it was still thinking
        ('<think>one</think><think>Maybe {"a": 1} but', False),
        ('{"cases": [{"id": "S-1"}, {"id": ', False),
        ('{"a": {"b": 1}', False),
        ('{"a": 1} {"b": "half a te', False),
        ("only words", False),
        ("", False),
    ],
)
def test_json_is_whole(text, whole):
    assert json_is_whole(text) is whole


# --- the tries ---


def _run(client, attempts, code=False, step="refine_lane"):
    tries = Tries(client, step, attempts, code)
    while tries.again():
        reply = tries.complete("ask")
        if tries.accept(reply, reply.text.startswith("{")):
            return tries, reply.text
    return tries, None


HALF, BAD, WHOLE = ('{"a": ', True), ("words", False), ('{"a": 1}', False)


@pytest.mark.parametrize(
    ("replies", "attempts", "calls", "result", "cut"),
    [
        ((WHOLE,), 2, 1, '{"a": 1}', False),
        ((HALF, WHOLE), 2, 2, '{"a": 1}', False),
        ((HALF, WHOLE), 1, 2, '{"a": 1}', False),  # one try becomes two for a cut reply
        ((HALF, HALF, WHOLE), 2, 2, None, True),
        ((HALF, HALF, WHOLE), 1, 2, None, True),
        ((HALF, HALF, WHOLE), 5, 2, None, True),  # two cut replies end it
        ((BAD, HALF, WHOLE), 2, 2, None, True),
        ((HALF, BAD, WHOLE), 2, 2, None, False),
        ((BAD, WHOLE), 1, 1, None, False),
        ((HALF, BAD, HALF, WHOLE), 5, 3, None, True),
        ((('{"a": 1}', True),), 2, 1, '{"a": 1}', False),  # complete JSON, marked as cut
    ],
)
def test_the_number_of_calls(replies, attempts, calls, result, cut):
    client = _Scripted(*replies)

    tries, text = _run(client, attempts)

    assert (len(client.prompts), text, tries.was_cut) == (calls, result, cut)


def test_code_is_never_used_when_it_was_cut():
    tries, text = _run(_Scripted(('{"a": 1}', True), ('{"a": 1}', True)), 2, code=True)
    assert text is None and tries.was_cut


def test_the_message_names_the_setting_of_the_client(make_settings, claude):
    build = "build_code"
    tries, _ = _run(_Scripted(HALF, HALF), 2, step=build)
    assert tries.message == (
        "The AI's answer was cut off at its length limit, twice. "
        "Raise DA_ONPREM_MAX_TOKENS_BUILD, or plan smaller files."
    )
    tries, _ = _run(_Scripted(BAD, HALF), 2)
    assert tries.message == (
        "The AI's answer was cut off at its length limit. Raise DA_ONPREM_MAX_TOKENS."
    )

    claude(('{"a": ', "max_tokens"))
    settings = claude_settings(make_settings)
    tries, _ = _run(get_llm_client("generator", settings), 2)
    assert "Raise DA_CLAUDE_MAX_TOKENS." in tries.message
    tries, _ = _run(get_build_client(settings, "generator"), 2, step=build)
    assert "Raise DA_CLAUDE_MAX_TOKENS_BUILD, or plan smaller files." in tries.message


def test_the_work_client_names_the_build_setting_also_when_it_is_empty(make_settings):
    settings = onprem_settings(make_settings, onprem_max_tokens=800)
    assert get_build_client(settings, "tester").limit_setting == "DA_ONPREM_MAX_TOKENS_BUILD"
    assert get_llm_client("tester", settings).limit_setting == "DA_ONPREM_MAX_TOKENS"


def test_a_server_that_refuses_the_doubled_limit_is_not_a_prompt_that_is_too_big():
    client = _Scripted(HALF, ContextTooLargeError("HTTP 400"), WHOLE)

    tries, text = _run(client, 2, step="build_code")

    assert text is None and tries.was_cut and len(client.prompts) == 2
    assert tries.message.endswith("does not accept a longer one. Plan smaller files.")

    with pytest.raises(ContextTooLargeError):  # without a cut reply before it, as today
        _run(_Scripted(ContextTooLargeError("HTTP 400")), 2)


def test_one_log_line_for_each_cut_reply_without_its_text(make_settings, monkeypatch, caplog):
    secret = '{"a": "made-up words of the reply'
    answer = _onprem_answer(secret, "length", prompt_tokens=7, completion_tokens=800)
    monkeypatch.setattr(requests, "post", FakePost(answer))
    client = get_llm_client("generator", onprem_settings(make_settings, onprem_max_tokens=800))

    with caplog.at_level(logging.WARNING):
        _run(client, 2)

    lines = [line for line in caplog.messages if "cut off" in line]
    assert lines == [
        "AI reply cut off: step=refine_lane model=m length_limit=800 prompt_tokens=7 "
        "completion_tokens=800",
        "AI reply cut off: step=refine_lane model=m length_limit=1600 prompt_tokens=7 "
        "completion_tokens=800",
    ]
    assert "made-up words" not in caplog.text


# --- the callers that ask once ---


def _is_json(text):
    return text.endswith("}")


def test_ask_whole_asks_again_only_for_a_cut_reply():
    client = _Scripted(HALF, WHOLE)
    assert ask_whole(client, "ask", "advisor", _is_json).text == '{"a": 1}'
    assert client.prompts == ["ask", "ask" + CUT_NOTE]

    client = _Scripted(BAD, WHOLE)
    assert ask_whole(client, "ask", "advisor", _is_json).text == "words"  # the caller reads it
    assert len(client.prompts) == 1


def test_ask_whole_cut_twice_is_a_failed_call():
    client = _Scripted(HALF, HALF, WHOLE)
    with pytest.raises(CutReplyError, match="cut off at its length limit, twice") as error:
        ask_whole(client, "ask", "advisor", _is_json)
    assert isinstance(error.value, LLMClientError) and len(client.prompts) == 2
