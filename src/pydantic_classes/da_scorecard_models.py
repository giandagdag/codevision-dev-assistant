"""Fix G41: the shapes of the AI scorecard. First the test set (the 20 requests with their prepared
answers), later the saved results.

AS400 picture: the record formats of the test case file and of the result file."""

from typing import Literal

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
    """One key point. `words` are wordings; "a+b" means both words must be there."""

    name: str = Field(min_length=1)
    words: list[str] = Field(min_length=1)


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


class ScorecardSet(_Strict):
    set_number: int = Field(ge=1)
    requests: list[ScorecardRequest] = Field(min_length=1)

    @model_validator(mode="after")
    def _numbers_run_from_one(self):
        if [r.number for r in self.requests] != list(range(1, len(self.requests) + 1)):
            raise ValueError("The request numbers must run 1, 2, 3 with no gaps.")
        return self
