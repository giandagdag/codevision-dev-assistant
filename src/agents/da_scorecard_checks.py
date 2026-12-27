"""Fix G42 E3: our own cases for the 6 programs of the full check, run in the test sandbox (G39).

The AI never sees them: they are in a JSON file, which no index job reads, and they only go into the
test file of the sandbox, after the build has ended."""

import json
from functools import lru_cache
from pathlib import Path

from agents.da_sandbox import run_tests
from agents.da_scorecard_set import DATA_FOLDER, SAMPLE_CODE
from configs.da_config import Settings
from pydantic_classes.da_build_models import LayerBResult
from pydantic_classes.da_rulebook_models import Policy
from pydantic_classes.da_scorecard_models import CheckResult, ProgramChecks, ScorecardChecks

CHECKS_FILE = DATA_FOLDER / "da_scorecard_checks.json"
HARNESS = Path(__file__).with_name("da_scorecard_harness.py")
MESSAGE_LIMIT = 500
NOT_ENDED = "The test run ended before this case was done."


class ChecksNotRun(Exception):
    """The sandbox did not start. Not the fault of the program, so it says nothing about it."""


@lru_cache(maxsize=1)
def load_checks() -> ScorecardChecks:
    return ScorecardChecks.model_validate_json(CHECKS_FILE.read_text(encoding="utf-8"))


def checks_for(number: int) -> ProgramChecks:
    """The cases of one request. StopIteration when it is not one of the 6."""
    return next(p for p in load_checks().programs if p.number == number)


def _test_name(place: int) -> str:
    return f"test_case_{place:02}"


def check_file(program: ProgramChecks) -> str:
    """The test file: the harness, the cases as one JSON text, and one test for each case."""
    lines = [
        HARNESS.read_text(encoding="utf-8"), "",
        "import unittest  # noqa: E402", "",
        f"PROGRAM = json.loads({json.dumps(program.model_dump())!r})", "", "",
        "class OurOwnCases(unittest.TestCase):",
    ]  # fmt: skip
    for place in range(len(program.cases)):
        lines += [
            f"    def {_test_name(place)}(self):",
            f'        run_case(PROGRAM, PROGRAM["cases"][{place}])',
            "",
        ]
    return "\n".join(lines)


def run_checks(
    settings: Settings, policy: Policy, program: ProgramChecks, code_files: dict[str, str]
) -> list[CheckResult]:
    """Every case of the program with its result. `code_files` maps a path to the text the build
    wrote; its own tests are left out."""
    code = {path: text for path, text in code_files.items() if path.startswith("src/")}
    ran = run_tests(
        SAMPLE_CODE, code, f"scorecard_{program.number}", check_file(program),
        exclude=policy.build_sandbox_exclude,
        timeout_seconds=policy.build_test_timeout_seconds,
        settings=settings,
    )  # fmt: skip
    if not ran.ran:
        raise ChecksNotRun(ran.error)
    return _results(program, ran)


def _results(program: ProgramChecks, ran: LayerBResult) -> list[CheckResult]:
    found = {row.name: row for row in ran.tests}
    results = []
    for place, case in enumerate(program.cases):
        row = found.get(_test_name(place))
        passed = row is not None and row.result == "pass"
        message = "" if passed else (row.message if row else "") or NOT_ENDED
        if row is not None and row.result == "error" and row.exception_type:
            message = f"{row.exception_type}: {message}"
        results.append(
            CheckResult(
                name=case.name, negative=case.negative, passed=passed,
                message=message[:MESSAGE_LIMIT],
            )
        )  # fmt: skip
    return results
