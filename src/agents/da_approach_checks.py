"""App checks for Approach (spec sections 4, 5 and 6). Plain Python, no AI.

The AI suggests, the app decides, the developer approves. Every check returns plain sentences, so
the Generator or the Tester sees the whole list at once as its retry note.

Like a program change form being checked by the librarian before it goes to sign-off: right
library, right object names, nothing on the protected list.
"""

import re
from datetime import UTC, datetime
from fnmatch import fnmatchcase

from agents.da_destructive import DESTRUCTIVE_ZONE, zone_key
from agents.da_installed_packages import allowed
from agents.da_understand_checks import (
    developer_message_problem,
    find_code,
    find_invented_names,
    is_vague_then,
)
from pydantic_classes.da_approach_models import (
    CASE_TEXT_LIMIT,
    CHANGE_LIMIT,
    CUSTOM_ANSWER_LIMIT,
    LIMIT_REASON_LIMIT,
    LIMIT_REASON_MIN,
    MAX_TESTER_CASES_PER_CRITERION,
    ApproachReply,
    ApproachState,
    ApproachVersion,
    Clash,
    GateCheck,
    TestCaseReply,
    TestPlanReply,
    TestPlanVersion,
)
from pydantic_classes.da_discovery_models import MATCH_KINDS, DiscoveryResult
from pydantic_classes.da_request_record_models import RequestRecord
from pydantic_classes.da_rulebook_models import Policy

# Which Generator call the reply came from (spec section 8).
PROPOSE = "propose"
SETTLE = "settle"
CHANGE = "change"

TESTS_FOLDER_PREFIX = "tests/"
_DRIVE_LETTER = re.compile(r"^[A-Za-z]:")

NO_CRITERION_MESSAGE = (
    "This does not match any acceptance criterion. If it is a new requirement, the "
    "requirement has to change first (a later phase)."
)
CUSTOM_TOO_LONG = (
    f"Please keep your own answer under {CUSTOM_ANSWER_LIMIT} characters, or choose a button."
)


def normalise_path(path: str) -> str:
    """Backslashes become slashes (spec 4, check 1). Case is kept; matching lower-cases."""
    return path.strip().replace("\\", "/")


# --- the Generator's reply (spec section 4) ---


def find_approach_problems(
    reply: ApproachReply,
    policy: Policy,
    discovery: DiscoveryResult,
    answered_questions: set[str],
    call: str,
    targets: list[str] | None = None,
) -> list[str]:
    """Every reason the reply cannot be used. An empty list means it is fine."""
    problems = _file_problems(reply, policy)
    problems += _target_problems(reply, targets or [])
    problems += _needs_people_problems(reply)
    problems += _reuse_problems(reply, discovery)
    problems += _library_problems(reply, policy)
    problems += _design_choice_problems(reply, policy, answered_questions, call)
    problems += _code_problems(reply)
    return problems


def _file_problems(reply: ApproachReply, policy: Policy) -> list[str]:
    problems: list[str] = []
    seen: set[str] = set()
    folders = [normalise_path(folder).rstrip("/").lower() for folder in policy.allowed_folders]
    for item in reply.files:
        path = normalise_path(item.path)
        lower = path.lower()
        path_problem = _path_problem(path)
        if path_problem:
            problems.append(f"{item.path}: {path_problem}")
            continue
        if lower.startswith(TESTS_FOLDER_PREFIX):
            problems.append(
                f"{path}: Tests are written by the Tester, not planned here. Remove it."
            )
            continue
        if not any(lower.startswith(folder + "/") for folder in folders):
            problems.append(
                f"{path} is not in an allowed folder. Use one of: "
                f"{', '.join(policy.allowed_folders)}."
            )
        elif matches_any(lower, policy.protected_files):
            problems.append(
                f"{path} is protected. List it under needs_people with the reason instead."
            )
        elif item.action == "create" and not re.match(
            policy.new_file_name_pattern, path.rsplit("/", 1)[-1]
        ):
            problems.append(
                f"{path}: a new file name must match {policy.new_file_name_pattern} "
                "(lower case, digits and underscores, ending in .py)."
            )
        if lower in seen:
            problems.append(f"{path} is listed more than once.")
        seen.add(lower)
    return problems


_SCOPE_MARKERS = (" is protected.", " is not in an allowed folder.")


def scope_problem_paths(problems: list[str]) -> list[str]:
    """The paths named in problems that are about scope (a protected file, or a path outside the
    allowed folders). Plain code decides this, never the AI (Phase 10 spec, D-H)."""
    found = []
    for problem in problems:
        for marker in _SCOPE_MARKERS:
            if marker in problem:
                found.append(problem.split(marker)[0])
    return found


def _target_problems(reply: ApproachReply, targets: list[str]) -> list[str]:
    """Phase 9 (spec section 9): each confirmed target appears in the file plan as `modify`.
    A target that a person must change (needs_people) is the one allowed exception."""
    modified = {normalise_path(i.path).lower() for i in reply.files if i.action == "modify"}
    people = {normalise_path(i.path).lower() for i in reply.needs_people}
    problems = []
    for target in targets:
        lower = normalise_path(target).lower()
        if lower not in modified and lower not in people:
            problems.append(
                f"{normalise_path(target)} is the program being enhanced. List it in files "
                "with action modify."
            )
    return problems


def _path_problem(path: str) -> str:
    if path.startswith("/") or _DRIVE_LETTER.match(path):
        return "the path must be relative (no leading / and no drive letter)."
    if ".." in path.split("/"):
        return "the path must not contain '..'."
    return ""


def _needs_people_problems(reply: ApproachReply) -> list[str]:
    problems = []
    for item in reply.needs_people:
        problem = _path_problem(normalise_path(item.path))
        if problem:
            problems.append(f"needs_people {item.path}: {problem}")
    return problems


def matches_any(lower_path: str, patterns: list[str]) -> bool:
    return any(fnmatchcase(lower_path, pattern.lower()) for pattern in patterns)


def _reuse_problems(reply: ApproachReply, discovery: DiscoveryResult) -> list[str]:
    known = {hit.hit_id for hit in discovery.hits}
    problems: list[str] = []
    for item in reply.files:
        for hit_id in item.reuses:
            if hit_id not in known:
                problems.append(
                    f"{item.path} reuses hit {hit_id}, which Discover did not find. "
                    "Use only the hit numbers you were given."
                )
    for decision in reply.reuse_decisions:
        if decision.hit_id not in known:
            problems.append(
                f"Reuse decision for hit {decision.hit_id}, which Discover did not find. "
                "Use only the hit numbers you were given."
            )
    needed = sorted(
        {
            hit_id
            for finding in discovery.findings
            if finding.kind in MATCH_KINDS
            for hit_id in finding.hit_ids
        }
    )
    for hit_id in needed:
        count = sum(1 for decision in reply.reuse_decisions if decision.hit_id == hit_id)
        if count == 0:
            problems.append(
                f"Discover hit {hit_id} needs a reuse decision (reuse, extend or ignore)."
            )
        elif count > 1:
            problems.append(
                f"Discover hit {hit_id} has {count} reuse decisions. Give exactly one."
            )
    return problems


def library_name(name: str) -> str:
    return name.strip().lower().replace("-", "_")


def _library_problems(reply: ApproachReply, policy: Policy) -> list[str]:
    return [
        f"Library '{name}' is not in the Python standard library or installed on the server."
        for name in reply.libraries
        # The top-level part decides: xml.etree.ElementTree is the standard library's xml.
        if not allowed(name, policy)
    ]


def _design_choice_problems(
    reply: ApproachReply, policy: Policy, answered: set[str], call: str
) -> list[str]:
    choices = reply.design_choices
    problems: list[str] = []
    if call == SETTLE and choices:
        return ["The settled plan must have no design choices. Decide them from the answers."]
    if len(choices) > policy.max_design_choices:
        problems.append(
            f"There are {len(choices)} design choices. The limit is {policy.max_design_choices}."
        )
    seen: set[str] = set()
    for number, choice in enumerate(choices, 1):
        key = question_key(choice.question)
        # Named by number: the AI's own words are never echoed to the screen (G7, R2).
        if key in seen:
            problems.append(f"Design question {number} is asked twice.")
        elif key in answered:
            problems.append(f"Design question {number} was already answered. Do not ask again.")
        seen.add(key)
    return problems


def question_key(question: str) -> str:
    """A question compared without case or extra spaces."""
    return " ".join(question.lower().split())


def _code_problems(reply: ApproachReply) -> list[str]:
    problems = []
    for text in _reply_texts(reply):
        code = find_code(text)
        if code is not None:
            problems.append(
                "The reply contains code. Describe the change in plain words "
                "only, and do not start a line with def, class, import or from ... import."
            )
    return problems


def _reply_texts(reply: ApproachReply) -> list[str]:
    # The uncut text counts too: code must not hide in the part that was cut off (G7).
    texts = [reply.summary, *reply.libraries, *reply.full_text.values()]
    for item in reply.files:
        texts += [item.path, item.purpose]
    for item in reply.needs_people:
        texts += [item.path, item.reason]
    texts += [item.reason for item in reply.reuse_decisions]
    for choice in reply.design_choices:
        texts += [choice.question, choice.impact, *choice.options, *choice.labels]
        texts += list(choice.full_text.values())
    return texts


def normalise_reply_paths(reply: ApproachReply) -> ApproachReply:
    """The reply with every path cleaned (spec 4, check 1), so the saved plan holds the path
    later phases will read, not the raw text the AI wrote."""
    return reply.model_copy(
        update={
            "files": [
                item.model_copy(update={"path": normalise_path(item.path)}) for item in reply.files
            ],
            "needs_people": [
                item.model_copy(update={"path": normalise_path(item.path)})
                for item in reply.needs_people
            ],
        }
    )


# --- warnings and zones (computed by the app, never by the AI) ---


def compute_warnings(
    reply: ApproachReply, policy: Policy, discovery: DiscoveryResult, destructive: bool = False
) -> tuple[list[str], list[str]]:
    """The warnings and the flag-for-review zones touched. Warnings never refuse a plan."""
    warnings: list[str] = []
    zones: list[str] = []
    hit_paths = {normalise_path(hit.source_path).lower() for hit in discovery.hits}
    for item in reply.files:
        if item.action == "modify" and normalise_path(item.path).lower() not in hit_paths:
            warnings.append(
                f"{normalise_path(item.path)}: Not found in Discover. It will be checked "
                "against your workspace in Phase 5."
            )
    if len(reply.files) > policy.max_files:
        warnings.append(
            f"{len(reply.files)} code files; the limit is {policy.max_files}. "
            "Splitting the request is safer."
        )
    for person in reply.needs_people:
        warnings.append(f"A person must change {normalise_path(person.path)}: {person.reason}.")
    for zone in policy.flag_review_zones:
        paths = [normalise_path(item.path).lower() for item in reply.files]
        if any(matches_any(path, zone.path_patterns) for path in paths):
            zones.append(zone.name)
            warnings.append(
                f"Touches {zone.name}. A named senior becomes a required reviewer at the "
                "pull request."
            )
    # G30 Y6: the shared agent list, when a zone covers it.
    list_file = normalise_path(policy.agent_list_file).lower()
    if policy.agent_standard_on and any(
        normalise_path(i.path).lower() == list_file and i.action == "modify" for i in reply.files
    ) and any(matches_any(list_file, z.path_patterns) for z in policy.flag_review_zones):
        warnings.append("Changes the shared agent list. A senior reviews it.")
    # Fix G5 P5: destructive data work is its own zone, whatever the paths are. Added here even if
    # a pinned rulebook has no such zone entry.
    if destructive and DESTRUCTIVE_ZONE not in {zone_key(zone) for zone in zones}:
        zones.append(DESTRUCTIVE_ZONE)
        warnings.append(
            f"Touches {DESTRUCTIVE_ZONE}. A named senior becomes a required reviewer at the "
            "pull request."
        )
    # Phase 9 (spec section 7): a caller found by impact inside a zone adds that zone, warning only.
    impact_rows = discovery.impact.rows if discovery.impact else []
    for name in dict.fromkeys(row.zone for row in impact_rows if row.zone):
        if name not in zones:
            zones.append(name)
            warnings.append(
                f"Touches {name}: a caller is in this zone. A named senior becomes a required "
                "reviewer at the pull request."
            )
    return warnings, zones


def folder_for_tests(request_id: str) -> str:
    """The fixed test line on screen: tests/<request id in lower case with _>/."""
    return f"tests/{request_id.lower().replace('-', '_')}/"


# --- the Tester's replies (spec section 5) ---


def find_test_plan_problems(
    reply: TestPlanReply, record: RequestRecord, developer_text: str
) -> list[str]:
    criteria = [criterion.id for criterion in record.acceptance_criteria]
    problems = _case_problems(reply.cases, criteria, developer_text)
    counts = {criterion: 0 for criterion in criteria}
    for case in reply.cases:
        if case.criterion_id in counts:
            counts[case.criterion_id] += 1
    for criterion, count in counts.items():
        if count == 0:
            problems.append(f"{criterion} has no test case.")
        elif count > MAX_TESTER_CASES_PER_CRITERION:
            problems.append(
                f"{criterion} has {count} test cases. The limit is "
                f"{MAX_TESTER_CASES_PER_CRITERION}."
            )
    return problems


def find_test_case_problems(
    case: TestCaseReply, record: RequestRecord, developer_text: str
) -> list[str]:
    criteria = [criterion.id for criterion in record.acceptance_criteria]
    return _case_problems([case], criteria, developer_text)


def _case_problems(
    cases: list[TestCaseReply], criteria: list[str], developer_text: str
) -> list[str]:
    problems: list[str] = []
    for number, case in enumerate(cases, start=1):
        label = f"Case {number} ({case.criterion_id})"
        if case.criterion_id not in criteria:
            problems.append(f"{label}: {case.criterion_id} is not a criterion of this request.")
        if is_vague_then(case.expect):
            problems.append(
                f"{label}: 'expect' must say something a person or a test can see, "
                "for example a message, a saved value, or a rejected file."
            )
        for part, text in (("given", case.given), ("expect", case.expect)):
            code = find_code(text)
            if code is not None:
                problems.append(f'{label}: {part} contains code ("{code[:60]}"). Use plain words.')
            for invented in find_invented_names(text, developer_text):
                problems.append(
                    f"{label}: {part} names '{invented}', which the developer did not type. "
                    "Describe the case in plain words instead of naming files or functions."
                )
    return problems


# --- G23 U5: a design decision must agree with the accepted criteria ---

# The marker for #175: approach versions saved before this moment are skipped by U5.
G23_LIVE_FROM = datetime(2026, 12, 19, tzinfo=UTC)
_ALL_RESULTS = re.compile(r"for all failures|every failure|always print|all errors", re.I)
_CAPS_RESULT = re.compile(r"\b[A-Z]{2,}(?: [A-Z]{2,})*\b")
_QUOTE = re.compile(r"'([^']+)'|\"([^\"]+)\"")


def _decision_result(text: str) -> str:
    """The result a decision names: the first quoted text, else a run of CAPITAL words."""
    quoted = _QUOTE.search(text)
    if quoted:
        return (quoted.group(1) or quoted.group(2)).strip()
    caps = _CAPS_RESULT.search(text)
    return caps.group() if caps else ""


def decision_conflicts(record: RequestRecord, approach: ApproachVersion | None) -> list[str]:
    """One plain sentence per clash: see `decision_clashes`."""
    return [clash.sentence for clash in decision_clashes(record, approach)]


def decision_clashes(record: RequestRecord, approach: ApproachVersion | None) -> list[Clash]:
    """One clash per accepted failure criterion whose quoted result differs from the result a
    "for all failures" style decision names. Plain code, no AI. Decisions are numbered
    DD-1.. over the Understand decisions first, then the Approach ones.
    Approved by Gian on #175 (Option B): a request whose approach version was saved before G23
    went live (or has no saved date) is never checked, so an old request is not blocked."""
    created = getattr(approach, "created_at", None)
    if created is None or created < G23_LIVE_FROM:
        return []
    # Approach decisions are DD-1.. on every other screen; the Understand ones get their own label
    labelled = [(f"Understand decision {n}", d) for n, d in enumerate(record.decisions, 1)]
    labelled += [(f"DD-{n}", d) for n, d in enumerate(approach.decisions if approach else [], 1)]
    approach_labels = {label for label, _d in labelled if label.startswith("DD-")}
    found = []
    for label, d in labelled:
        if getattr(d, "gap_not_needed", False):  # G36 E1: stands for an out-of-scope line
            continue
        # the trigger words may sit in the question; the result is read from the choice only
        covers_all = _ALL_RESULTS.search(f"{d.question} {d.choice}")
        result = _decision_result(d.choice) if covers_all else ""
        if not result:
            continue
        for criterion in record.acceptance_criteria:
            quoted = _QUOTE.search(criterion.then)
            if criterion.kind != "failure" or not quoted:
                continue
            expected = (quoted.group(1) or quoted.group(2)).strip()
            if expected.lower().rstrip(".") != result.lower().rstrip("."):
                found.append(
                    Clash(
                        decision_label=label,
                        decision_text=d.choice,
                        criterion_id=criterion.id,
                        from_approach=label in approach_labels,
                        sentence=(
                            f"{label} says every failure prints {result}, but "
                            f"{criterion.id} expects '{expected}'."
                        ),
                    )
                )
    return found


# --- typed text (spec section 1, rule G7) ---


def custom_answer_problem(text: str) -> str | None:
    return developer_message_problem(text) or (
        CUSTOM_TOO_LONG if len(text.strip()) > CUSTOM_ANSWER_LIMIT else None
    )


def change_text_problem(text: str) -> str | None:
    return developer_message_problem(text) or (
        f"Please keep your change under {CHANGE_LIMIT:,} characters."
        if len(text.strip()) > CHANGE_LIMIT
        else None
    )


def limit_reason_problem(text: str) -> str | None:
    problem = developer_message_problem(text)
    if problem:
        return problem
    if not LIMIT_REASON_MIN <= len(text.strip()) <= LIMIT_REASON_LIMIT:
        return (
            f"Please give a reason of {LIMIT_REASON_MIN} to {LIMIT_REASON_LIMIT} characters "
            f"(yours is {len(text.strip())})."
        )
    return None


def case_text_problem(text: str) -> str | None:
    return developer_message_problem(text) or (
        f"Please keep your test case under {CASE_TEXT_LIMIT} characters."
        if len(text.strip()) > CASE_TEXT_LIMIT
        else None
    )


# --- the gate (spec section 6): recomputed from saved data every time ---

GATE_NAMES = ("Request confirmed", "Discover done", "Approach confirmed", "Test plan accepted")


def compute_gate(
    record: RequestRecord | None,
    request_version: int,
    approach: ApproachVersion | None,
    saved_rounds: int,
    confirmed_round: int,
    state: ApproachState | None,
    plan: TestPlanVersion | None,
    confirmed_round_record_version: int | None = None,
    net_accepted: bool = False,
    kept_round_covers_request: bool = False,
) -> list[GateCheck]:
    """The 4 checks. A false check carries a plain sentence saying why.

    Phase 9 (spec section 9): for an enhance or fix request, check 4 also needs the safety net
    accepted for this record version (`net_accepted`). A new-program request ignores it.

    `confirmed_round_record_version` is the request version the confirmed Discover round was
    built from (N2). None means the caller has no such round to compare, so only the round
    numbers are checked.

    `kept_round_covers_request` (Fix G28, #192 item 2): a `discover_skipped` audit row links the
    version of that round to this request version (only criteria changed), so the kept round is
    not "built from an older version"."""
    checks = []
    ok = approach is not None and approach.record_version == request_version
    checks.append(
        GateCheck(
            name=GATE_NAMES[0],
            passed=ok,
            detail=(
                f"v{request_version}, {len(record.acceptance_criteria) if record else 0} criteria"
                if ok
                else "The approach was not built from the latest confirmed request."
            ),
        )
    )
    ok = approach is not None and approach.discovery_round == saved_rounds == confirmed_round
    stale_record = (
        confirmed_round_record_version is not None
        and confirmed_round_record_version != request_version
        and not kept_round_covers_request
    )
    checks.append(
        GateCheck(
            name=GATE_NAMES[1],
            passed=ok and not stale_record,
            detail=(
                "The confirmed Discover round was built from an older version of the request."
                if ok and stale_record
                else f"Round {saved_rounds} confirmed"
                if ok
                else "The approach was not built from the latest confirmed Discover round."
            ),
        )
    )
    ok = (
        approach is not None
        and state is not None
        and state.accepted_approach_version == approach.approach_version
    )
    checks.append(
        GateCheck(
            name=GATE_NAMES[2],
            passed=ok,
            detail=(
                f"v{approach.approach_version}, by you"
                if ok
                else "The latest approach has not been accepted."
            ),
        )
    )
    reason = _plan_problem(record, state, plan)
    if not reason and record is not None and record.kind != "new" and not net_accepted:
        reason = "The safety net has not been accepted for this version of the request."
    checks.append(
        GateCheck(
            name=GATE_NAMES[3],
            passed=not reason,
            detail=reason
            or (
                f"{len(plan.cases)} tests, "
                f"{sum(1 for c in plan.cases if c.source == 'developer')} yours"
            ),
        )
    )
    return checks


def _plan_problem(
    record: RequestRecord | None, state: ApproachState | None, plan: TestPlanVersion | None
) -> str:
    if plan is None or state is None:
        return "There is no test plan yet."
    if state.accepted_plan_version != plan.plan_version:
        return "The latest test plan has not been accepted."
    if plan.approach_version != state.accepted_approach_version:
        return "The accepted test plan was written for an older approach."
    covered = {case.criterion_id for case in plan.cases}
    missing = [c.id for c in (record.acceptance_criteria if record else []) if c.id not in covered]
    if missing:
        return f"{', '.join(missing)} has no test case."
    return ""


def gate_problem_lines(checks: list[GateCheck]) -> list[str]:
    return [f"{check.name}: {check.detail}" for check in checks if not check.passed]
