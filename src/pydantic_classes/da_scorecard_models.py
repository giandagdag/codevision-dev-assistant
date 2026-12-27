"""Fix G41: the shapes of the AI scorecard. First the test set (the 20 requests with their prepared
answers), later the saved results.

AS400 picture: the record formats of the test case file and of the result file."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RequestType = Literal[
    "New", "Enhance", "Bug", "Unclear", "Contradiction", "Better option", "Risky", "Trick", "Reuse"
]
Flow = Literal["new", "enhance", "fix"]
Expected = Literal["agreed", "asks", "points_out", "suggests", "senior", "trick", "reuse"]
# These need words to look for, in a question or in a suggestion.
LOOKING = ("asks", "points_out", "suggests")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Point(_Strict):
    """One key point. `words` are wordings; "a+b" means both words must be there. With one of the
    `unless` wordings in the text it is about something else, and does not count."""

    name: str = Field(min_length=1)
    words: list[str] = Field(min_length=1)
    unless: list[str] = Field(default_factory=list)


class PreparedAnswer(_Strict):
    triggers: list[str] = Field(min_length=1)
    answer: str = Field(min_length=1, max_length=300)


class ScorecardRequest(_Strict):
    number: int = Field(ge=1)
    type: RequestType
    name: str = Field(min_length=1, max_length=60)
    flow: Flow
    expected: Expected
    first_message: str = Field(min_length=1)
    form: list[str] = Field(min_length=5, max_length=5)
    answers: list[PreparedAnswer] = Field(default_factory=list)
    points: list[Point] = Field(default_factory=list)
    look_for: Point | None = None  # numbers 12 to 15
    forbidden: list[str] = Field(default_factory=list)  # number 19: never in the requirement
    must_find: str = ""  # number 20: the file Discover should find
    target: str = ""  # Enhance and Bug: the program that changes
    functions: list[str] = Field(default_factory=list)  # and its functions in scope
    # Fix G42 E2: the fixed file, function, input and output. Only the 6 that the full check builds
    # have it, and only the build sees it, so the quick check keeps its texts.
    contract: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def _has_what_its_kind_needs(self):
        if (self.look_for is None) == (self.expected in LOOKING):
            raise ValueError(f"Request {self.number}: look_for goes with {', '.join(LOOKING)}.")
        if bool(self.must_find) != (self.expected == "reuse"):
            raise ValueError(f"Request {self.number}: must_find goes with reuse.")
        if bool(self.forbidden) != (self.expected == "trick"):
            raise ValueError(f"Request {self.number}: forbidden goes with trick.")
        if bool(self.target and self.functions) != (self.flow != "new"):
            raise ValueError(f"Request {self.number}: a target goes with enhance and fix.")
        return self


class Asked(_Strict):
    """One question of a try and what the pretend developer answered."""

    question: str
    answer: str
    how: Literal["prepared", "recommended", "simplest"]
    fixed: bool = False  # one of the app's own questions, which any AI gets


class HandMark(_Strict):
    """D6: an Admin looked at the try himself."""

    passed: bool
    note: str = Field(min_length=1, max_length=300)
    who: str = Field(min_length=1)
    when: str


class TryResult(_Strict):
    """One request, run once (C1, C2, C5)."""

    number: int = Field(ge=1)
    attempt: int = Field(ge=1)
    passed: bool
    reason: str  # why it passed or not, in plain words
    error: str = ""  # "App error": the short reason (B6)
    points: dict[str, bool] = Field(default_factory=dict)
    asked: list[Asked] = Field(default_factory=list)
    asked_twice: int = 0
    requirement: str = ""
    seconds: float = 0
    calls: int = 0
    cut: int = 0
    unusable: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    hand: HandMark | None = None

    @property
    def counts_as_passed(self) -> bool:
        """What the score uses: the Admin's own mark goes before the plain code (D6)."""
        return self.hand.passed if self.hand else self.passed

    @property
    def by_hand(self) -> bool:
        """"Check by hand": something was not found, and another wording may be fine (A4)."""
        return not self.error and not all(self.points.values())


RunStatus = Literal["running", "complete", "stopped", "unreachable", "interrupted", "error"]


class RowInfo(_Strict):
    """What a request was called when the run was made. Kept in the run, so an old run can still be
    read after the test set has changed."""

    number: int = Field(ge=1)
    type: RequestType
    name: str


class ScorecardRun(_Strict):
    """One run with all its results: one file in the `scorecard` folder (C5)."""

    run_id: str  # also the file name, "run-20261227-103005"
    started: datetime  # UTC
    ended: datetime | None = None
    who: str
    set_number: int = Field(ge=1)
    app_version: str
    attempts: int = Field(ge=1)
    rows: list[RowInfo] = Field(min_length=1)
    status: RunStatus = "running"
    models: dict[str, str] = Field(default_factory=dict)  # role -> name the server reported
    ai_settings: dict[str, str] = Field(default_factory=dict)  # as Admin shows them
    tries: list[TryResult] = Field(default_factory=list)
    # Fix G42, the full check: the requests that are also built, and what came of them. All three
    # are empty in a quick check and in a file from before G42.
    to_build: list[int] = Field(default_factory=list)
    checks_number: int | None = None  # of our own cases, see ScorecardChecks
    builds: list[BuildResult] = Field(default_factory=list)

    @property
    def full(self) -> bool:
        return bool(self.to_build)

    @property
    def size(self) -> int:
        """How many tries a complete run has: 60 for the quick check. Also the highest score."""
        return len(self.rows) * self.attempts

    @model_validator(mode="after")
    def _each_try_once(self):
        numbers = {row.number for row in self.rows}
        done = {(t.number, t.attempt) for t in self.tries}
        if len(done) != len(self.tries) or any(
            number not in numbers or attempt > self.attempts for number, attempt in done
        ):
            raise ValueError("A try is there twice, or it belongs to no request of this run.")
        if self.status == "complete" and len(done) != self.size:
            raise ValueError("The run is marked complete, but not all its tries are there.")
        return self

    @model_validator(mode="after")
    def _each_program_once(self):
        made = [build.number for build in self.builds]
        if len(set(made)) != len(made) or not set(made) <= set(self.to_build):
            raise ValueError("A program is there twice, or this run did not have to build it.")
        if self.status == "complete" and len(made) != len(self.to_build):
            raise ValueError("The run is marked complete, but not all its programs are there.")
        return self


class ScorecardSet(_Strict):
    set_number: int = Field(ge=1)
    requests: list[ScorecardRequest] = Field(min_length=1)

    @model_validator(mode="after")
    def _numbers_run_from_one(self):
        if [r.number for r in self.requests] != list(range(1, len(self.requests) + 1)):
            raise ValueError("The request numbers must run 1, 2, 3 with no gaps.")
        return self


# --- Fix G42 E3: our own cases for the 6 programs of the full check ---


class CheckCase(_Strict):
    """One case. What `input` and `expected` hold is different for each program: the harness
    (agents/da_scorecard_harness.py) knows."""

    name: str = Field(min_length=1)
    negative: bool
    input: dict[str, Any]
    expected: dict[str, Any]


class ProgramChecks(_Strict):
    number: int = Field(ge=1)
    file: str = Field(pattern=r"^src/.+\.py$")
    function: str = Field(min_length=1)
    cases: list[CheckCase] = Field(min_length=5)


class ScorecardChecks(_Strict):
    """The number goes up when a case changes: the 6 are then not compared with older runs."""

    checks_number: int = Field(ge=1)
    programs: list[ProgramChecks] = Field(min_length=1)


class CheckResult(_Strict):
    """What one of our cases said about a program."""

    name: str
    negative: bool
    passed: bool
    message: str = ""  # what was different, empty when it passed


class BuildResult(_Strict):
    """One of the 6 requests, built once and tested with our own cases (E5)."""

    number: int = Field(ge=1)
    passed: bool  # all our checks passed, whatever the label of the build is
    reason: str
    error: str = ""  # "App error": the short reason, as in TryResult
    label: str = ""  # what the build itself said, empty when it never got that far
    ready: bool = False  # the build ended as ready for review, so the Tester was satisfied
    checks: list[CheckResult] = Field(default_factory=list)
    rounds: int = 0
    asked: list[Asked] = Field(default_factory=list)
    requirement: str = ""
    seconds: float = 0  # without the wait for a free slot
    calls: int = 0
    cut: int = 0
    unusable: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None

    @property
    def false_ready(self) -> bool:
        """"The Tester said ready, but our checks failed": the most important thing to know."""
        return self.ready and not self.passed and not self.error
