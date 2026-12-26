"""The AI provider switch. The rest of the app only calls get_llm_client(role)."""

import warnings
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from time import sleep
from typing import Any, Literal, Protocol

import requests
import urllib3

from agents.da_models_seen import FOR_CODE, CallWatch
from configs.da_config import DEFAULT_CLAUDE_MAX_TOKENS, ConfigError, Settings, load_settings
from da_logging import get_logger

logger = get_logger(__name__)

Role = Literal["generator", "reviewer", "tester", "tagger"]
ROLES = ("generator", "reviewer", "tester", "tagger")

# The longest answer the Anthropic library accepts without streaming (Fix G40 D6): it expects
# 128,000 tokens an hour and refuses anything that may take more than 10 minutes.
CLAUDE_NONSTREAMING_LIMIT = 21333

# The on-prem request body (spec 2.1). temperature and top_p are the same as CodeVision's
# llm_config.py. If Friday's photos show different names or numbers, change them here.
ONPREM_TEMPERATURE = 0.2
ONPREM_TOP_P = 0.2
# Network retries (spec 2.1): 3 tries in total, waiting 2 then 4 seconds between them.
ONPREM_MAX_TRIES = 3
ONPREM_RETRY_WAITS = (2, 4)
# How much of a server's answer may appear in an error message.
ERROR_TEXT_LIMIT = 300
# How much of an empty reply's body may appear in the log (B1 F8).
EMPTY_REPLY_LOG_LIMIT = 2000
# The part of the thinking text checked for a repeat loop (Fix G4 T5).
LOOP_TAIL = 1000


class LLMClientError(Exception):
    """The AI call itself failed. The message says what to check."""


class ContextTooLargeError(LLMClientError):
    """The AI server said the prompt is too large (HTTP 400). Trying again would not help, and
    the Build treats it as "too big" and not as the code's fault (Phase 6, spec section 4)."""


@dataclass(frozen=True)
class LLMReply:
    text: str
    provider: str
    model: str
    # Only the on-prem client fills finish_reason and had_thinking (Fix G4 T8, for the ping).
    finish_reason: str = ""
    usage: dict[str, Any] | None = None
    had_thinking: bool = False
    # Fix G40 D1: the answer stopped at its length limit, so `text` is only the first part of it.
    cut: bool = False
    # Fix G41 C5: the model name in Claude's own answer; `model` stays the name we asked for.
    reported: str = ""


def _watched(complete):
    """Fix G41: tell the client's watch (da_models_seen) about each answer and each failed call.
    The reply and the error go on unchanged. A client without a watch works as before."""

    @wraps(complete)
    def run(self, prompt: str, system: str | None = None) -> LLMReply:
        watch = getattr(self, "watch", None)
        if watch is None:
            return complete(self, prompt, system)
        watch.before()
        try:
            reply = complete(self, prompt, system)
        except LLMClientError as error:
            no_text = getattr(error, "no_text", False)
            watch.failed(reached=no_text or isinstance(error, ContextTooLargeError))
            raise
        watch.answered(reply)
        return reply

    return run


class LLMClient(Protocol):
    """What every provider offers, so callers never care which one is active."""

    def complete(self, prompt: str, system: str | None = None) -> LLMReply: ...


class FakeLLMClient:
    """Fixed, predictable replies. Never touches the network. Used by all tests."""

    def __init__(self, role: Role):
        self.model = f"fake-{role}"

    def complete(self, prompt: str, system: str | None = None) -> LLMReply:
        return LLMReply(text=f"[fake reply] {prompt[:40]}", provider="fake", model=self.model)


class ClaudeLLMClient:
    """Calls Claude through the official Anthropic library (home only, never installed at work)."""

    def __init__(self, model: str, api_key: str, max_tokens: int = DEFAULT_CLAUDE_MAX_TOKENS):
        anthropic = _import_anthropic()
        self.model = model
        self.limit_setting = "DA_CLAUDE_MAX_TOKENS"  # what a cut reply tells the person to raise
        self._max_tokens = max_tokens
        self._highest = _claude_highest_limit(model)
        self._api_error = anthropic.APIError
        self._client = anthropic.Anthropic(api_key=api_key)

    @property
    def length_limit(self) -> int:
        """The limit that is really sent: never more than the library accepts for this model."""
        return min(self._max_tokens, self._highest)

    @_watched
    def complete(self, prompt: str, system: str | None = None) -> LLMReply:
        # The keyword arguments for messages.create, built up so "system" is only sent when given.
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.length_limit,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            request["system"] = system
        try:
            response = self._client.messages.create(**request)
        except self._api_error as error:
            raise LLMClientError(
                f"The Claude call failed ({type(error).__name__}). "
                "Check the model name, your API key, and your network, then try again."
            ) from error
        # A reply can hold several parts; keep only the text parts.
        text = "".join(block.text for block in response.content if block.type == "text")
        usage = getattr(response, "usage", None)
        reported = getattr(response, "model", "")
        return LLMReply(
            text=text,
            provider="claude",
            model=self.model,
            usage={
                "prompt_tokens": getattr(usage, "input_tokens", None),
                "completion_tokens": getattr(usage, "output_tokens", None),
            },
            cut=getattr(response, "stop_reason", None) == "max_tokens",
            reported=reported if isinstance(reported, str) else "",
        )


def _claude_highest_limit(model: str) -> int:
    """The library's own limit without streaming; a few old models have a smaller one."""
    try:
        from anthropic._constants import MODEL_NONSTREAMING_TOKENS
    except ImportError:  # a private table: another version of the library may not have it
        return CLAUDE_NONSTREAMING_LIMIT
    return min(MODEL_NONSTREAMING_TOKENS.get(model, CLAUDE_NONSTREAMING_LIMIT),
               CLAUDE_NONSTREAMING_LIMIT)  # fmt: skip


class _RetryableCallError(Exception):
    """A failure worth trying again (network trouble, 429, 5xx). Never leaves this file."""


class OnPremLLMClient:
    """Calls the work Qwen or Llama through the standard chat-completions format.

    Like a CALL to a remote program through its published parameter list: we send the agreed
    body, and read the answer from the agreed place. The three small functions below
    (_build_body, _build_headers, _read_reply) are the only places that know that format, so a
    difference found at work is a one-function change.
    """

    def __init__(self, settings: Settings, model: str = ""):
        self.model = model or settings.onprem_model
        self._url = settings.onprem_url
        self._verify = settings.onprem_verify
        self._timeout = settings.onprem_timeout_seconds
        self._max_tokens = settings.onprem_max_tokens
        self.limit_setting = "DA_ONPREM_MAX_TOKENS"  # what a cut reply tells the person to raise
        self._sampling = sampling_for(settings)
        self._thinking = settings.onprem_thinking
        _log_sampling_once(self._sampling, self._thinking)
        self._api_key = settings.onprem_api_key
        self._headers = _build_headers(
            settings.onprem_api_key, settings.onprem_auth_header, settings.onprem_auth_prefix
        )

    @property
    def length_limit(self) -> int | None:
        """The limit that is sent; None when none is set."""
        return self._max_tokens

    @_watched
    def complete(self, prompt: str, system: str | None = None) -> LLMReply:
        body = _build_body(
            self.model, prompt, system, self._max_tokens, self._sampling, self._thinking
        )
        for attempt in range(1, ONPREM_MAX_TRIES + 1):
            try:
                return self._send_once(body)
            except _RetryableCallError as error:
                if attempt == ONPREM_MAX_TRIES:
                    raise LLMClientError(
                        f"{error} It was tried {ONPREM_MAX_TRIES} times."
                    ) from None
                wait = ONPREM_RETRY_WAITS[attempt - 1]
                logger.warning(
                    "On-prem call failed (try %d of %d), trying again in %d seconds",
                    attempt,
                    ONPREM_MAX_TRIES,
                    wait,
                )
                sleep(wait)
        raise AssertionError("unreachable: the loop returns or raises")  # pragma: no cover

    def _send_once(self, body: dict[str, Any]) -> LLMReply:
        try:
            with warnings.catch_warnings():
                if self._verify is False:
                    # Our own WARNING at start-up says it; skip the library's repeat of it.
                    warnings.simplefilter("ignore", urllib3.exceptions.InsecureRequestWarning)
                response = requests.post(
                    self._url,
                    json=body,
                    headers=self._headers,
                    timeout=self._timeout,
                    verify=self._verify,
                )
        # Order matters: SSLError and Timeout are also kinds of ConnectionError.
        except requests.exceptions.SSLError as error:
            raise LLMClientError(
                "The certificate check failed. Check DA_ONPREM_VERIFY "
                "(the bank's certificate file, or false for the prototype)."
            ) from error
        except requests.exceptions.Timeout:
            raise _RetryableCallError(
                f"The AI server did not answer within {self._timeout} seconds (timed out). "
                "Check the network, or raise DA_ONPREM_TIMEOUT_SECONDS."
            ) from None
        except requests.exceptions.ConnectionError:
            raise _RetryableCallError(
                "Cannot connect to the AI server. Check DA_ONPREM_URL and the network."
            ) from None
        except requests.exceptions.RequestException as error:
            raise LLMClientError(
                f"The AI call could not be made ({type(error).__name__}). "
                "Check that DA_ONPREM_URL is a full address starting with http:// or https://."
            ) from error
        return self._handle_response(response)

    def _handle_response(self, response: requests.Response) -> LLMReply:
        status = response.status_code
        if 200 <= status < 300:
            return _read_reply(response, self.model, self._api_key)
        if status in (401, 403):
            raise LLMClientError(
                f"The AI server refused the request (HTTP {status}). Check DA_ONPREM_API_KEY, "
                "DA_ONPREM_AUTH_HEADER and DA_ONPREM_AUTH_PREFIX."
            )
        if status == 400 and _mentions_thinking_switch(response):
            raise LLMClientError(
                "The AI server does not accept the thinking switch. "
                "Leave DA_ONPREM_THINKING empty."
            )
        if status == 400:
            # CodeVision treats 400 as "too much context"; trying again would not help.
            raise ContextTooLargeError(
                "The AI server refused the request as too large (HTTP 400). "
                "The prompt or context is probably too long."
            )
        if status == 407:
            raise _RetryableCallError(
                "The network proxy asked for sign-in (HTTP 407). "
                "Check the proxy settings on this laptop."
            )
        if status == 404:
            raise LLMClientError(
                "The AI server says the address was not found (HTTP 404). "
                "Check the path at the end of DA_ONPREM_URL."
            )
        message = f"The AI server answered HTTP {status}: {self._safe_text(response.text)}"
        if status == 429 or status >= 500:
            raise _RetryableCallError(message)
        raise LLMClientError(message)

    def _safe_text(self, text: str) -> str:
        # Remove the key first, then cut, so a half-cut key can never be left behind (rule R1).
        if self._api_key:
            text = text.replace(self._api_key, "***")
        return text[:ERROR_TEXT_LIMIT]


def sampling_for(settings: Settings) -> tuple[float, float, float | None]:
    """temperature, top_p and presence penalty to send (Fix G4 T2).

    Thinking on and nothing set: Qwen's own thinking values, because near-greedy decoding makes a
    thinking model repeat itself for ever."""
    thinking_on = settings.onprem_thinking == "on"
    temperature = settings.onprem_temperature
    top_p = settings.onprem_top_p
    if temperature is None:
        temperature = 0.6 if thinking_on else ONPREM_TEMPERATURE
    if top_p is None:
        top_p = 0.95 if thinking_on else ONPREM_TOP_P
    return temperature, top_p, settings.onprem_presence_penalty


def _build_body(
    model: str,
    prompt: str,
    system: str | None,
    max_tokens: int | None = None,
    sampling: tuple[float, float, float | None] = (ONPREM_TEMPERATURE, ONPREM_TOP_P, None),
    thinking: str = "",
) -> dict[str, Any]:
    """The JSON body, the same fields as CodeVision sends (spec P13 2.1).

    A system message only when given, then the user message. max_tokens is sent only when the
    DA_ONPREM_MAX_TOKENS setting has a number. The thinking switch only when the setting says so.
    """
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": prompt})
    temperature, top_p, presence_penalty = sampling
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "top_p": top_p,
    }
    if presence_penalty is not None:
        body["presence_penalty"] = presence_penalty
    if thinking in ("on", "off"):
        body["chat_template_kwargs"] = {"enable_thinking": thinking == "on"}
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    return body


def _build_headers(api_key: str, auth_header: str, auth_prefix: str) -> dict[str, str]:
    """Content type, plus one auth header when there is a key."""
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers[auth_header] = f"{auth_prefix}{api_key}"
    return headers


def _read_reply(
    response: requests.Response, fallback_model: str, api_key: str = ""
) -> LLMReply:
    """Read the text from choices[0].message.content, and the model name if the reply has one.

    An empty or missing content is logged (model, finish_reason, token counts, the first
    EMPTY_REPLY_LOG_LIMIT characters of the body) and the error says why (B1 F8)."""
    try:
        data = response.json()
    except (ValueError, TypeError, AttributeError):
        data = None
    data = data if isinstance(data, dict) else {}
    choices = data.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    choice = choice if isinstance(choice, dict) else {}
    message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    text = message.get("content")
    model = data.get("model")
    if not isinstance(text, str) or not text:
        reason = choice.get("finish_reason")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        body = str(getattr(response, "text", "") or "")
        if api_key:
            body = body.replace(api_key, "***")
        logger.warning(
            "The AI sent no text. model=%s finish_reason=%s prompt_tokens=%s "
            "completion_tokens=%s total_tokens=%s body=%s",
            model if isinstance(model, str) and model else fallback_model,
            reason,
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            usage.get("total_tokens"),
            body[:EMPTY_REPLY_LOG_LIMIT],
        )
        error = LLMClientError(_empty_reply_message(reason, message, bool(choice)))
        error.no_text = True  # the server was reached (G41 B6); the class and its name stay
        raise error
    usage = data.get("usage")
    reason = choice.get("finish_reason")
    return LLMReply(
        text=text,
        provider="onprem",
        model=model if isinstance(model, str) and model else fallback_model,
        finish_reason=reason if isinstance(reason, str) else "",
        usage=usage if isinstance(usage, dict) else None,
        had_thinking=bool(_thinking_text(message)),
        cut=reason == "length",
    )


def _thinking_text(message: dict[str, Any]) -> str:
    """The model's thinking text. Servers name the field reasoning_content or reasoning."""
    for name in ("reasoning_content", "reasoning"):
        value = message.get(name)
        if isinstance(value, str) and value:
            return value
    return ""


def _is_looping(thinking: str) -> bool:
    """True when the last 1,000 characters are mostly one short piece (2 to 20 characters)
    repeated, like NON-NON-NON (Fix G4 T5)."""
    tail = thinking[-LOOP_TAIL:]
    if len(tail) < LOOP_TAIL // 2:
        return False
    for size in range(2, 21):
        for start in range(size):  # the piece may start at any place in the tail
            piece = tail[start : start + size]
            if tail.count(piece) * size > len(tail) * 0.6:
                return True
    return False


def _empty_reply_message(reason: Any, message: dict[str, Any], has_choices: bool = True) -> str:
    """The error for a reply with no text, worded for the real cause (Fix G4 T5, T6)."""
    if not has_choices:
        return (
            "The AI server answered, but not in the expected chat-completions shape "
            "(no choices[0].message.content). Check DA_ONPREM_URL points at the chat endpoint."
        )
    thinking = _thinking_text(message)
    if reason == "length":
        if thinking and _is_looping(thinking):
            return (
                "The AI got stuck repeating itself while thinking and used its whole length "
                "limit. Set DA_ONPREM_THINKING=off (or add DA_ONPREM_PRESENCE_PENALTY=1.5), "
                "restart, and resume the build."
            )
        return (
            "The AI stopped at its length limit before it wrote an answer. "
            "Raise DA_ONPREM_MAX_TOKENS, or set DA_ONPREM_THINKING=off."
        )
    if thinking:
        return "The AI sent only its thinking and no answer. Set DA_ONPREM_THINKING=off."
    if reason:
        return f"The AI sent no answer and stopped with the reason '{reason}'."
    return "The AI server sent an empty answer (no text and no stop reason)."


def _mentions_thinking_switch(response: requests.Response) -> bool:
    text = str(getattr(response, "text", "") or "")
    return "chat_template_kwargs" in text or "enable_thinking" in text


_sampling_logged = False


def _log_sampling_once(sampling: tuple[float, float, float | None], thinking: str) -> None:
    """One line per run saying which values are sent, not one per client."""
    global _sampling_logged
    if _sampling_logged:
        return
    _sampling_logged = True
    logger.info(
        "On-prem AI settings: thinking=%s temperature=%s top_p=%s presence_penalty=%s",
        thinking or "server default",
        *sampling,
    )


def get_llm_client(
    role: Role, settings: Settings | None = None, model: str = "", build: bool = False
) -> LLMClient:
    """Return the client for the active provider, set up for this role.

    build=True is for the code-writing calls: they may use DA_ONPREM_MAX_TOKENS_BUILD (Fix G4 T3),
    and with Claude they use DA_CLAUDE_MAX_TOKENS_BUILD (Fix G40 D6).

    model is the Admin's model name for the role, taken from the request's pinned rulebook
    version (Phase 11, D-G). Empty means use the .env model. The fake provider ignores it.
    """
    if role not in ROLES:
        raise ValueError(f"Role '{role}' is not known. Use one of: {', '.join(ROLES)}.")
    settings = settings or load_settings()
    provider = settings.llm_provider

    if provider == "fake":
        client = FakeLLMClient(role)
    elif provider == "claude":
        client = _make_claude_client(role, settings, model, build)
    elif provider == "onprem":
        client = _make_onprem_client(settings, role, model, build)
    else:
        # load_settings already blocks this; kept so a hand-built Settings cannot slip through.
        raise ConfigError(f"DA_LLM_PROVIDER '{provider}' is not supported.")
    if provider != "fake":
        client.watch = CallWatch(role + (FOR_CODE if build else ""), settings.db_path)

    logger.info("Using %s provider, model %s, for role %s", provider, client.model, role)
    return client


def _make_claude_client(
    role: Role, settings: Settings, admin_model: str = "", build: bool = False
) -> ClaudeLLMClient:
    if not settings.anthropic_api_key:
        raise ConfigError(
            "ANTHROPIC_API_KEY is missing. Add it to your .env file, "
            "or set DA_LLM_PROVIDER=fake to work without Claude."
        )
    model_setting = f"DA_CLAUDE_{role.upper()}_MODEL"
    if role in ("generator", "tagger"):  # the tagger uses the generator's model until Admin picks
        model = settings.claude_generator_model
        model_setting = "DA_CLAUDE_GENERATOR_MODEL"
    elif role == "tester":
        # Empty means the generator's model, until the bake-off decides (redesign M1).
        model = settings.claude_tester_model or settings.claude_generator_model
        model_setting = "DA_CLAUDE_TESTER_MODEL or DA_CLAUDE_GENERATOR_MODEL"
    else:
        model = settings.claude_reviewer_model
    model = admin_model or model
    if not model:
        raise ConfigError(
            f"{model_setting} is missing. Add the Claude model name for the {role} role "
            "to your .env file."
        )
    limit = settings.claude_max_tokens_build if build else settings.claude_max_tokens
    client = ClaudeLLMClient(model, settings.anthropic_api_key, limit)
    if build:
        client.limit_setting = "DA_CLAUDE_MAX_TOKENS_BUILD"
    return client


def _make_onprem_client(
    settings: Settings, role: Role = "generator", admin_model: str = "", build: bool = False
) -> OnPremLLMClient:
    # One model for all roles, except a Tester model when one is set (Phase 4).
    required = (("DA_ONPREM_URL", settings.onprem_url), ("DA_ONPREM_MODEL", settings.onprem_model))
    for name, value in required:
        if not value:
            raise ConfigError(
                f"{name} is missing. Add it to your .env file, "
                "or set DA_LLM_PROVIDER=fake to work without the work LLM."
            )
    verify = settings.onprem_verify
    if isinstance(verify, str) and not Path(verify).is_file():
        raise ConfigError(
            f"DA_ONPREM_VERIFY points to '{verify}', which does not exist. "
            "Use true, false, or the path to the certificate file."
        )
    if verify is False:
        logger.warning("Certificate check is OFF. Use only for the prototype.")
    env_model = settings.onprem_tester_model if role == "tester" else ""
    client = OnPremLLMClient(settings, admin_model or env_model)
    if build:
        client.limit_setting = "DA_ONPREM_MAX_TOKENS_BUILD"
        client._max_tokens = settings.onprem_max_tokens_build or client._max_tokens
    return client


def _import_anthropic():
    # Imported here, not at the top of the file: the library is not installed at work, and the
    # app must still start there with the fake or onprem provider.
    try:
        import anthropic
    except ImportError as error:
        raise ConfigError(
            "The Claude provider needs the anthropic library, which is installed at home only "
            "(requirements-home.txt). Set DA_LLM_PROVIDER=fake or onprem in your .env file."
        ) from error
    return anthropic
