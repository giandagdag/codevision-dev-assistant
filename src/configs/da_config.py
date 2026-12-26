"""Developer Assistant settings, read from the .env file and the environment."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

from da_logging import get_logger

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"

ALLOWED_PROVIDERS = ("fake", "claude", "onprem")
DEFAULT_PROVIDER = "fake"
DEFAULT_DB_PATH = "data/devassist.db"
# Stands in for the logged-in developer until CodeVision's login is connected (spec Q5).
DEFAULT_DEVELOPER_ID = "dev-home-01"

# The work LLM connector (Phase 2C, spec 2.2). Defaults follow the standard chat-completions
# format; the Friday photos may change them (spec section 6).
DEFAULT_ONPREM_AUTH_HEADER = "Authorization"
DEFAULT_ONPREM_AUTH_PREFIX = "Bearer "
DEFAULT_ONPREM_TIMEOUT_SECONDS = 120

# The longest answer asked of Claude, at home only (Fix G40 D6).
DEFAULT_CLAUDE_MAX_TOKENS = 4096
DEFAULT_CLAUDE_MAX_TOKENS_BUILD = 16000

# Discover (Phase 3, spec 3.10). "codevision" is a placeholder until the work adapter exists.
ALLOWED_SEARCH_PROVIDERS = ("fake", "codevision")
DEFAULT_SEARCH_PROVIDER = "fake"
DEFAULT_SEARCH_TOP_K = 5
DEFAULT_DISCOVERY_MAX_ROUNDS = 3

# Enhance (Phase 9, spec 13). "bitbucket" is a placeholder until the work adapter exists (WF-1).
ALLOWED_MAIN_SOURCES = ("fake", "bitbucket")
DEFAULT_MAIN_SOURCE = "fake"
DEFAULT_FAKE_MAIN_DIR = "src/data/da_fake_main"

# Admin console (Phase 11, spec section 3).
ALLOWED_ADMIN_SOURCES = ("env", "codevision")
DEFAULT_ADMIN_SOURCE = "env"

# Senior inbox (Phase 10, spec section 9). Same switch as the Admin one.
ALLOWED_SENIOR_SOURCES = ("env", "codevision")
DEFAULT_SENIOR_SOURCE = "env"

# The test sandbox (Fix G39).
DEFAULT_SANDBOX_MEMORY_MB = 2048


class ConfigError(Exception):
    """A setup problem the developer can fix. The message says how."""


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    claude_generator_model: str
    claude_reviewer_model: str
    db_path: Path
    developer_id: str = DEFAULT_DEVELOPER_ID
    # repr=False keeps the key out of print() and log output (rule R2).
    anthropic_api_key: str = field(default="", repr=False)
    # The onprem (Qwen/Llama) settings. URL and model are required only when onprem is chosen,
    # which get_llm_client checks. The key is hidden from printouts, like the Claude key.
    onprem_url: str = ""
    onprem_model: str = ""
    onprem_api_key: str = field(default="", repr=False)
    onprem_auth_header: str = DEFAULT_ONPREM_AUTH_HEADER
    onprem_auth_prefix: str = DEFAULT_ONPREM_AUTH_PREFIX
    # True = check certificates, False = do not (prototype only), a string = path to a
    # certificate file.
    onprem_verify: bool | str = True
    onprem_timeout_seconds: int = DEFAULT_ONPREM_TIMEOUT_SECONDS
    # None = do not send max_tokens (CodeVision does not). A number = send it (spec P13 2.1).
    onprem_max_tokens: int | None = None
    # Fix G4: "off" / "on" / "" (send nothing); sampling values (None = default); a longer limit
    # for the build calls only.
    onprem_thinking: str = ""
    onprem_temperature: float | None = None
    onprem_top_p: float | None = None
    onprem_presence_penalty: float | None = None
    onprem_max_tokens_build: int | None = None
    # Fix G40: the same two limits for Claude, which always needs one.
    claude_max_tokens: int = DEFAULT_CLAUDE_MAX_TOKENS
    claude_max_tokens_build: int = DEFAULT_CLAUDE_MAX_TOKENS_BUILD
    # Discover settings (Phase 3).
    search_provider: str = DEFAULT_SEARCH_PROVIDER
    search_top_k: int = DEFAULT_SEARCH_TOP_K
    discovery_max_rounds: int = DEFAULT_DISCOVERY_MAX_ROUNDS
    # Phase 4: the Tester's model. Empty means use the generator's model until the bake-off
    # decides (redesign M1).
    claude_tester_model: str = ""
    onprem_tester_model: str = ""
    # Phase 6: the CodeVision folder (the one that holds src/) the sandbox copies from (D-A).
    # None = not set; with the fake provider the made-up test folder is used instead.
    sandbox_source_dir: Path | None = None
    # Phase 9: where the server reads a file as it is on Bitbucket main (home: a fake folder).
    main_source: str = DEFAULT_MAIN_SOURCE
    fake_main_dir: Path = PROJECT_ROOT / DEFAULT_FAKE_MAIN_DIR
    # Phase 11: who may open the Admin console (WF-2 is open). "env" = the list below (home);
    # "codevision" = a placeholder that lets nobody in until the work source is decided.
    admin_source: str = DEFAULT_ADMIN_SOURCE
    admin_ids: tuple[str, ...] = ()
    # Phase 10: who may open the senior inbox. "env" = the list below plus every named or backup
    # senior in the active catalog; "codevision" = placeholder until the work source (WF-1).
    senior_source: str = DEFAULT_SENIOR_SOURCE
    senior_ids: tuple[str, ...] = ()
    # Phase 11 fix 2: the AI program tagger's cap per run, and the read-only SonarQube link.
    # All SonarQube values are empty by default (work fact WF-4); the token never prints.
    tagger_max_modules: int = 500
    sonar_url: str = ""
    sonar_token: str = field(default="", repr=False)
    sonar_profile: str = ""
    sonar_language: str = "py"
    # Phase 11 fix 3: where CodeVision's code lives and the Python that runs it (D-A). The work
    # embedder starts a helper process with them. Empty python = the DA's own.
    codevision_src: str = ""
    codevision_python: str = ""
    # Fix G29 (interim sign-in). The setup code and the key never print (repr=False) and are never
    # logged. Empty setup code = Admin self-sign-up is off.
    admin_setup_code: str = field(default="", repr=False)
    admins_file: Path | None = None
    session_idle_minutes: int = 30
    cookie_secure: bool = False
    secret_key: str = field(default="", repr=False)
    # Fix G39: the most memory of one test run, and extra folders the tests may read (read only).
    sandbox_memory_mb: int = DEFAULT_SANDBOX_MEMORY_MB
    sandbox_read_dirs: tuple[str, ...] = ()


# Fix G29 (Z-3): people sign in now, so these are no longer read by the app.
RETIRED_SETTINGS = ("DA_DEVELOPER_ID", "DA_SENIOR_IDS", "DA_SENIOR_SOURCE")


def load_settings(
    env_file: Path | None = DEFAULT_ENV_FILE,
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Read settings, apply defaults, and stop with a plain message if a value is not allowed.

    Values in the real environment win over values in the .env file.
    Tests pass env_file=None and their own environ, so they never read a real .env.
    """
    values: dict[str, str | None] = {}
    if env_file is not None and Path(env_file).exists():
        values.update(dotenv_values(env_file))
    values.update(os.environ if environ is None else environ)

    def read(name: str, default: str = "") -> str:
        return (values.get(name) or default).strip()

    provider = read("DA_LLM_PROVIDER", DEFAULT_PROVIDER).lower()
    if provider not in ALLOWED_PROVIDERS:
        raise ConfigError(
            f"DA_LLM_PROVIDER is '{provider}', which is not allowed. "
            f"Use one of: {', '.join(ALLOWED_PROVIDERS)}. Set it in your .env file."
        )

    for name in RETIRED_SETTINGS:
        if read(name):
            # The name only, never the value.
            get_logger("da_config").warning("%s is no longer used: people sign in now.", name)

    settings = Settings(
        llm_provider=provider,
        claude_generator_model=read("DA_CLAUDE_GENERATOR_MODEL"),
        claude_reviewer_model=read("DA_CLAUDE_REVIEWER_MODEL"),
        db_path=_resolve_db_path(read("DA_DB_PATH", DEFAULT_DB_PATH)),
        developer_id=read("DA_DEVELOPER_ID", DEFAULT_DEVELOPER_ID),
        anthropic_api_key=read("ANTHROPIC_API_KEY"),
        onprem_url=read("DA_ONPREM_URL"),
        onprem_model=read("DA_ONPREM_MODEL"),
        onprem_api_key=read("DA_ONPREM_API_KEY"),
        onprem_auth_header=read("DA_ONPREM_AUTH_HEADER", DEFAULT_ONPREM_AUTH_HEADER),
        onprem_auth_prefix=_read_auth_prefix(values),
        onprem_verify=_parse_verify(read("DA_ONPREM_VERIFY")),
        onprem_timeout_seconds=_parse_timeout(read("DA_ONPREM_TIMEOUT_SECONDS")),
        onprem_max_tokens=_parse_max_tokens(read("DA_ONPREM_MAX_TOKENS")),
        onprem_thinking=_parse_thinking(read("DA_ONPREM_THINKING")),
        onprem_temperature=_parse_number(
            "DA_ONPREM_TEMPERATURE", read("DA_ONPREM_TEMPERATURE"), 0, 2
        ),
        onprem_top_p=_parse_number("DA_ONPREM_TOP_P", read("DA_ONPREM_TOP_P"), 0, 1, False),
        onprem_presence_penalty=_parse_number(
            "DA_ONPREM_PRESENCE_PENALTY", read("DA_ONPREM_PRESENCE_PENALTY"), 0, 2
        ),
        onprem_max_tokens_build=_parse_max_tokens(
            read("DA_ONPREM_MAX_TOKENS_BUILD"), "DA_ONPREM_MAX_TOKENS_BUILD"
        ),
        claude_max_tokens=_parse_max_tokens(read("DA_CLAUDE_MAX_TOKENS"), "DA_CLAUDE_MAX_TOKENS")
        or DEFAULT_CLAUDE_MAX_TOKENS,
        claude_max_tokens_build=_parse_max_tokens(
            read("DA_CLAUDE_MAX_TOKENS_BUILD"), "DA_CLAUDE_MAX_TOKENS_BUILD"
        )
        or DEFAULT_CLAUDE_MAX_TOKENS_BUILD,
        search_provider=_parse_search_provider(read("DA_SEARCH_PROVIDER")),
        search_top_k=_parse_whole_number(
            "DA_SEARCH_TOP_K", read("DA_SEARCH_TOP_K"), DEFAULT_SEARCH_TOP_K, 1, 20
        ),
        discovery_max_rounds=_parse_whole_number(
            "DA_DISCOVERY_MAX_ROUNDS",
            read("DA_DISCOVERY_MAX_ROUNDS"),
            DEFAULT_DISCOVERY_MAX_ROUNDS,
            1,
            5,
        ),
        claude_tester_model=read("DA_CLAUDE_TESTER_MODEL"),
        onprem_tester_model=read("DA_ONPREM_TESTER_MODEL"),
        sandbox_source_dir=_parse_folder(read("DA_SANDBOX_SOURCE_DIR")),
        main_source=_parse_main_source(read("DA_MAIN_SOURCE")),
        fake_main_dir=_parse_folder(read("DA_FAKE_MAIN_DIR"))
        or PROJECT_ROOT / DEFAULT_FAKE_MAIN_DIR,
        admin_source=_parse_admin_source(read("DA_ADMIN_SOURCE")),
        admin_ids=tuple(item.strip() for item in read("DA_ADMIN_IDS").split(",") if item.strip()),
        senior_source=_parse_senior_source(read("DA_SENIOR_SOURCE")),
        senior_ids=tuple(item.strip() for item in read("DA_SENIOR_IDS").split(",") if item.strip()),
        tagger_max_modules=_parse_whole_number(
            "DA_TAGGER_MAX_MODULES", read("DA_TAGGER_MAX_MODULES"), 500, 1, 100000
        ),
        sonar_url=read("DA_SONAR_URL").rstrip("/"),
        sonar_token=read("DA_SONAR_TOKEN"),
        sonar_profile=read("DA_SONAR_PROFILE"),
        sonar_language=read("DA_SONAR_LANGUAGE", "py"),
        codevision_src=read("DA_CODEVISION_SRC"),
        codevision_python=read("DA_CODEVISION_PYTHON"),
        admin_setup_code=read("DA_ADMIN_SETUP_CODE"),
        admins_file=_parse_folder(read("DA_ADMINS_FILE")),
        session_idle_minutes=_parse_whole_number(
            "DA_SESSION_IDLE_MINUTES", read("DA_SESSION_IDLE_MINUTES"), 30, 1, 1440
        ),
        cookie_secure=read("DA_COOKIE_SECURE", "false").lower() == "true",
        secret_key=read("DA_SECRET_KEY"),
        sandbox_memory_mb=_parse_whole_number(
            "DA_SANDBOX_MEMORY_MB", read("DA_SANDBOX_MEMORY_MB"), DEFAULT_SANDBOX_MEMORY_MB,
            512, 8192,
        ),
        sandbox_read_dirs=tuple(
            str(_parse_folder(item))
            for item in read("DA_SANDBOX_READ_DIRS").split(",") if item.strip()
        ),
    )  # fmt: skip
    if settings.sandbox_read_dirs:
        _refuse_private_folders(settings)
    return settings


def _refuse_private_folders(settings: Settings) -> None:
    """Fix G39 A10: AI-written code may read these folders, so none may hold a private file."""
    from agents.da_sandbox_lock import exposed_kinds  # late: that file needs this one

    for folder in settings.sandbox_read_dirs:
        kinds = exposed_kinds(settings, [folder])
        if kinds:
            raise ConfigError(
                f"DA_SANDBOX_READ_DIRS has a folder that holds {', '.join(kinds)}. The tests of "
                "AI-written code may read these folders. Choose a smaller folder in your .env file."
            )


def _parse_senior_source(raw: str) -> str:
    source = raw.lower() or DEFAULT_SENIOR_SOURCE
    if source not in ALLOWED_SENIOR_SOURCES:
        raise ConfigError(
            f"DA_SENIOR_SOURCE is '{source}', which is not allowed. "
            f"Use one of: {', '.join(ALLOWED_SENIOR_SOURCES)}. Set it in your .env file."
        )
    return source


def _parse_admin_source(raw: str) -> str:
    source = raw.lower() or DEFAULT_ADMIN_SOURCE
    if source not in ALLOWED_ADMIN_SOURCES:
        raise ConfigError(
            f"DA_ADMIN_SOURCE is '{source}', which is not allowed. "
            f"Use one of: {', '.join(ALLOWED_ADMIN_SOURCES)}. Set it in your .env file."
        )
    return source


def _read_auth_prefix(values: Mapping[str, str | None]) -> str:
    # Not stripped: the default "Bearer " needs its trailing space. Set but empty means "no
    # prefix", which a custom key header (for example x-api-key) needs.
    raw = values.get("DA_ONPREM_AUTH_PREFIX")
    return DEFAULT_ONPREM_AUTH_PREFIX if raw is None else raw


def _parse_folder(raw: str) -> Path | None:
    """A folder setting. Empty means not set. A relative path is read from the project folder."""
    if not raw.strip():
        return None
    path = Path(raw.strip()).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _parse_verify(raw: str) -> bool | str:
    if raw.lower() in ("", "true"):
        return True
    if raw.lower() == "false":
        return False
    return raw  # a certificate file path; whether it exists is checked when the client is made


def _parse_timeout(raw: str) -> int:
    if not raw:
        return DEFAULT_ONPREM_TIMEOUT_SECONDS
    if not raw.isdigit() or int(raw) < 1:
        raise ConfigError(
            f"DA_ONPREM_TIMEOUT_SECONDS is '{raw}', which is not allowed. "
            "Use a whole number of seconds, 1 or more. Set it in your .env file."
        )
    return int(raw)


def _parse_max_tokens(raw: str, name: str = "DA_ONPREM_MAX_TOKENS") -> int | None:
    if not raw:
        return None
    if not raw.isdigit() or int(raw) < 1:
        raise ConfigError(
            f"{name} is '{raw}', which is not allowed. "
            "Leave it empty, or use a whole number, 1 or more. Set it in your .env file."
        )
    return int(raw)


def _parse_thinking(raw: str) -> str:
    value = raw.lower()
    if value not in ("", "on", "off"):
        raise ConfigError(
            f"DA_ONPREM_THINKING is '{raw}', which is not allowed. "
            "Use off, on, or leave it empty. Set it in your .env file."
        )
    return value


def _parse_number(
    name: str, raw: str, low: float, high: float, low_allowed: bool = True
) -> float | None:
    """A decimal setting between low and high. Empty means not set."""
    if not raw:
        return None
    try:
        number = float(raw)
    except ValueError:
        number = None
    # "not in range" (not "out of range") so nan is refused too.
    if number is None or not (low <= number <= high) or (number == low and not low_allowed):
        raise ConfigError(
            f"{name} is '{raw}', which is not allowed. "
            f"Leave it empty, or use a number from {low} to {high}"
            f"{'' if low_allowed else ' (not 0)'}. Set it in your .env file."
        )
    return number


def _parse_search_provider(raw: str) -> str:
    provider = (raw or DEFAULT_SEARCH_PROVIDER).lower()
    if provider not in ALLOWED_SEARCH_PROVIDERS:
        raise ConfigError(
            f"DA_SEARCH_PROVIDER is '{provider}', which is not allowed. "
            f"Use one of: {', '.join(ALLOWED_SEARCH_PROVIDERS)}. Set it in your .env file."
        )
    return provider


def _parse_main_source(raw: str) -> str:
    source = (raw or DEFAULT_MAIN_SOURCE).lower()
    if source not in ALLOWED_MAIN_SOURCES:
        raise ConfigError(
            f"DA_MAIN_SOURCE is '{source}', which is not allowed. "
            f"Use one of: {', '.join(ALLOWED_MAIN_SOURCES)}. Set it in your .env file."
        )
    return source


def _parse_whole_number(name: str, raw: str, default: int, low: int, high: int) -> int:
    if not raw:
        return default
    if not raw.isdigit() or not low <= int(raw) <= high:
        raise ConfigError(
            f"{name} is '{raw}', which is not allowed. "
            f"Use a whole number from {low} to {high}. Set it in your .env file."
        )
    return int(raw)


def _resolve_db_path(raw_path: str) -> Path:
    # A relative path means "inside the project folder", whichever folder the app is started from.
    path = Path(raw_path)
    return path if path.is_absolute() else PROJECT_ROOT / path
