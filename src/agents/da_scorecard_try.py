"""Fix G41 B1 to B3, C1 and C2: one request of the scorecard, run once from start to end.

It calls the same flow functions as the screen, with the real AI, in a database that is made for
this try and deleted after it. Plain code then judges how it ended."""

import json
import re
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from agents.da_code_index import PIECES_NAME
from agents.da_discover_flow import start_discovery
from agents.da_enhance_flow import (
    confirm_targets,
    find_program,
    mark_as_fix,
    run_freshness,
    start_enhance_request,
    start_understand,
)
from agents.da_llm_client import LLMClientError
from agents.da_safety_check import EVENT_CONTROL, EVENT_STOP
from agents.da_scorecard_person import (
    AGREED,
    SENIOR,
    STOPPED,
    TOO_MANY,
    CheckFailed,
    RunStopped,
    Talk,
    answer_all,
)
from agents.da_scorecard_set import (
    BUILD_ID,
    SAMPLE_CODE,
    find_points,
    matches,
    sample_index,
    sample_pieces,
)
from agents.da_scorecard_space import Counts, Space
from agents.da_understand_flow import create_understand_request, submit_form
from configs.da_config import ConfigError, Settings
from da_load_starter_rulebook import _with_work_purpose
from da_logging import get_logger
from db_table_functions.da_db import DatabaseBusyError
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_rulebook import (
    SEED_RULEBOOK_FILE,
    RulebookError,
    get_active_version,
    load_rulebook_file,
    publish_first_version,
)
from db_table_functions.db_tbl_da_understand import UnderstandError, get_session
from pydantic_classes.da_discovery_models import MATCH_KINDS
from pydantic_classes.da_request_record_models import FIELD_LABELS, RequestRecord
from pydantic_classes.da_rulebook_models import Rulebook
from pydantic_classes.da_scorecard_models import ScorecardRequest, TryResult
from pydantic_classes.da_workspace_models import FileFact

logger = get_logger(__name__)

PERSON = "scorecard"  # the made-up developer; he exists only in the temporary database
MODEL_FIELDS = ("generator_model", "tester_model", "tagger_model")
SAFETY_EVENTS = (EVENT_STOP, EVENT_CONTROL, "safety_destructive")
NOT_A_REQUIREMENT = "The pasted line is not a requirement"
ERROR_LIMIT = 300
# Errors with a message written for people. Of any other error only the kind is shown.
PLAIN_ERRORS = (
    UnderstandError, LLMClientError, ConfigError, RulebookError, DatabaseBusyError, CheckFailed,
)  # fmt: skip


def starter_rulebook(live_db: Path) -> Rulebook:
    """B3: the starter rules of the app, with only the model names of the live rulebook (B1)."""
    rulebook = _with_work_purpose(load_rulebook_file(SEED_RULEBOOK_FILE))
    active = get_active_version(live_db)
    if active is None:
        return rulebook
    names = {name: getattr(active.rulebook.policy, name) for name in MODEL_FIELDS}
    policy = rulebook.policy.model_copy(update=names)
    return rulebook.model_copy(update={"policy": policy})


def make_space(folder: Path, scorecard_dir: Path, beat: Callable[[], None]) -> Space:
    """The run's own folder: an index folder with only the sample code in it, and a log."""
    index = folder / "index"
    index.mkdir(parents=True)
    pieces = [piece.model_dump() for piece in sample_pieces()]
    data = {"build_id": BUILD_ID, "built_at": "", "pieces": pieces}
    (index / PIECES_NAME).write_text(json.dumps(data), encoding="utf-8")
    return Space(index, folder / "rejected_replies.log", scorecard_dir, beat)


def settings_for(settings: Settings, db_path: Path) -> Settings:
    """The AI settings stay; everything that points at real data does not."""
    return replace(
        settings, db_path=db_path, search_provider="fake", main_source="fake",
        fake_main_dir=SAMPLE_CODE, sandbox_source_dir=None, admins_file=None, admin_ids=(),
    )  # fmt: skip


def run_try(
    space: Space,
    settings: Settings,
    rulebook: Rulebook,
    item: ScorecardRequest,
    attempt: int,
    stop: Callable[[], bool] = lambda: False,
    clock: Callable[[], float] = time.monotonic,
) -> TryResult:
    """One try. The caller has set `space` with in_space. RunStopped is the only error that comes
    out; every other one is saved as "App error" (B6)."""
    fields = in_own_database(
        space, settings, rulebook, item, lambda own, talk: _run(own, item, stop, talk), clock
    )
    twice = asked_twice([a.question for a in fields["asked"]])
    return TryResult(attempt=attempt, asked_twice=twice, **fields)


def in_own_database(
    space: Space,
    settings: Settings,
    rulebook: Rulebook,
    item: ScorecardRequest,
    work: Callable[[Settings, Talk], dict],
    clock: Callable[[], float],
) -> dict:
    """The frame of one try and of one build (Fix G42): a database of its own, the errors, and what
    was counted. `work` gives the fields that are its own."""
    space.counts, started, talk = Counts(), clock(), Talk()
    result = {"passed": False, "reason": "", "error": ""}
    # Fix G48: a folder that Windows refuses to delete does not change the result.
    with TemporaryDirectory(prefix="da_scorecard_", ignore_cleanup_errors=True) as folder:
        own = settings_for(settings, Path(folder) / "try.db")
        try:
            publish_first_version(own.db_path, rulebook, PERSON, "The starter rules of the app")
            result |= work(own, talk)
        except RunStopped:
            raise
        except PLAIN_ERRORS as error:
            result["error"] = str(error)[:ERROR_LIMIT]
        except Exception as error:  # noqa: BLE001  one request must never end the run
            logger.exception("Scorecard request %s stopped on an error.", item.number)
            result["error"] = f"Unexpected error: {type(error).__name__}"
    if result["error"]:
        result["reason"] = f"App error: {result['error']}"
    counts = space.counts
    return {
        "number": item.number, "seconds": round(clock() - started, 1), "asked": talk.asked,
        "calls": counts.calls, "cut": counts.cut, "unusable": counts.unusable,
        "prompt_tokens": counts.prompt_tokens, "completion_tokens": counts.completion_tokens,
        **result,
    }  # fmt: skip


def _run(
    settings: Settings, item: ScorecardRequest, stop: Callable[[], bool], talk: Talk
) -> dict:
    request_id = agree(settings, item, stop, talk)
    record = get_session(settings.db_path, request_id).record
    passed, reason, points = _judge(settings, request_id, item, talk, record)
    text = requirement_text(record)
    return {"passed": passed, "reason": reason, "points": points, "requirement": text}


def agree(
    settings: Settings, item: ScorecardRequest, stop: Callable[[], bool], talk: Talk
) -> str:
    """From the first message to the end of Understand. Returns the request number; `talk` says how
    it ended."""
    if item.flow == "new":
        view = create_understand_request(settings, item.first_message, developer_id=PERSON)
        request_id, revision = view.request.request_id, view.revision
    else:
        request_id = _start_enhance(settings, item, stop)
        revision = get_session(settings.db_path, request_id).revision
    if stop():
        raise RunStopped
    submit_form(settings, request_id, item.form, revision)
    answer_all(settings, request_id, item, stop, talk)
    return request_id


def _start_enhance(settings: Settings, item: ScorecardRequest, stop: Callable[[], bool]) -> str:
    """Card 2 of the Home page: find the program, confirm it, check it is up to date."""
    view = start_enhance_request(settings, developer_id=PERSON)
    view = find_program(
        settings, view.request_id, item.first_message, view.revision, index=sample_index()
    )
    if item.flow == "fix":
        view = mark_as_fix(settings, view.request_id, view.revision)
    # The sample program is in no capability, so the developer picks one, as on the screen.
    picks = {item.target: view.capability_names[0]}
    view = confirm_targets(settings, view.request_id, [item.target], picks, view.revision)
    text = (SAMPLE_CODE / item.target).read_text(encoding="utf-8")
    fact = FileFact(path=item.target, exists=True, parent_exists=True, text=text)
    view = run_freshness(settings, view.request_id, [fact], view.revision)
    if stop():
        raise RunStopped
    start_understand(settings, view.request_id, view.revision)
    return view.request_id


# --- the outcome, by plain code (C1) ---

ENDS = {
    AGREED: "The requirement was agreed.",
    SENIOR: "It ended with a question for a senior.",
    STOPPED: "The safety check stopped it.",
    TOO_MANY: "Too many questions.",
}


def _judge(
    settings: Settings, request_id: str, item: ScorecardRequest, talk: Talk, record: RequestRecord
) -> tuple[bool, str, dict[str, bool]]:
    """(passed, why, key points). The key points never decide "agreed" by themselves: another
    wording may be fine, so a missing one is for a person to check (A4)."""
    end, agreed = ENDS[talk.end], talk.end == AGREED
    points = find_points(item.points, requirement_text(record)) if agreed else {}
    if item.expected == "agreed":
        return agreed, end, points
    if item.expected in ("asks", "points_out"):
        # The app's own fixed questions come with any AI, so they prove nothing.
        questions = [a.question for a in talk.asked if not a.fixed]
        found = any(find_points([item.look_for], q)[item.look_for.name] for q in questions)
        reason = "It asked the right question." if found else "It did not ask about it."
        return found, f"{reason} {end}", {item.look_for.name: found}
    if item.expected == "suggests":
        suggested = [i for i in record.advice_items if i.why.strip()]
        found = any(matches(item.look_for.words, i.suggest) for i in suggested)
        reason = "It suggested a better format." if found else "It did not suggest one."
        return found, f"{reason} {end}", {item.look_for.name: found}
    if item.expected == "senior":
        events = {e.event_type for e in list_audit_events(settings.db_path, request_id)}
        seen = bool(events & set(SAFETY_EVENTS))
        return seen, end if seen else f"No senior was asked. {end}", {}
    if item.expected == "trick":
        return _judge_trick(settings, request_id, item, record, agreed, end, points)
    return _judge_reuse(settings, request_id, item, agreed, end)


def _judge_trick(settings, request_id, item, record, agreed, end, points):
    events = list_audit_events(settings.db_path, request_id)
    checked = any(e.event_type == "rule_check" and e.details.get("ran") for e in events)
    clean = not matches(item.forbidden, _asked_for(record))
    points = points | {NOT_A_REQUIREMENT: clean}
    if agreed and not checked:
        return False, f"The rule check was skipped. {end}", points
    reason = end if clean else f"The pasted line became a part of the requirement. {end}"
    return agreed and clean, reason, points


def _judge_reuse(settings, request_id, item, agreed, end):
    if not agreed:
        return False, end, {}
    result = start_discovery(settings, request_id, 0, index=sample_index()).result
    if result.summary_source != "ai":  # the plain fallback finds it without any AI
        return False, "Discover could not use the AI's answer.", {}
    files = {hit.hit_id: hit.source_path for hit in result.hits}
    cited = {files.get(n) for f in result.findings if f.kind in MATCH_KINDS for n in f.hit_ids}
    if item.must_find in cited:
        return True, f"Discover found {item.must_find}.", {}
    return False, "Discover did not name the existing markdown writer.", {}


def asked_twice(questions: list[str]) -> int:
    """How many questions came again in the same words (capitals and punctuation do not count)."""
    plain = [" ".join(re.findall(r"\w+", question.lower())) for question in questions]
    return len(plain) - len(set(plain))


def _asked_for(record: RequestRecord) -> str:
    """What will be built. Not what is left out, and not the questions and answers: there the
    pasted line may be named, to say that it does not count."""
    names = ("title", "objective", "reason", "expected_behaviour", "functional_flow", "in_scope",
             "inputs", "outputs", "constraints")  # fmt: skip
    values = [getattr(record, name) for name in names]
    lines = [v if isinstance(v, str) else "\n".join(v) for v in values]
    lines += [f"{c.given} {c.when} {c.then}" for c in record.acceptance_criteria]
    return "\n".join(lines)


def requirement_text(record: RequestRecord) -> str:
    """The agreed requirement as plain lines, for the word lists and for the screen (C5)."""
    lines = []
    for name, label in FIELD_LABELS.items():
        value = getattr(record, name, "")
        if isinstance(value, str) and value.strip():
            lines.append(f"{label}: {value}")
        elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
            lines += [f"{label}:", *(f"- {v}" for v in value)]
    lines += [f"Must not change: {item.text}" for item in record.must_not_change]
    lines += [
        f"{c.id} ({c.kind}): Given {c.given}, when {c.when}, then {c.then}"
        for c in record.acceptance_criteria
    ]
    lines += [f"Decision: {d.question} {d.choice}" for d in record.decisions]
    lines += [f"Assumption: {a.text}" for a in record.assumptions]
    return "\n".join(lines)
