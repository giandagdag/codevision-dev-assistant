"""Data shapes for Approach (Phase 4): the plan, the test plan, the working state and the view.

The limits here (spec section 3 and 5) work like DDS field lengths: a value that is too long is
refused, never cut short. The AI never fills the fields the app computes (warnings, zones, IDs).
"""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from pydantic_classes.da_approach_text import make_label, unique_labels
from pydantic_classes.da_discovery_models import DiscoveryResult
from pydantic_classes.da_enhance_models import SafetyCase
from pydantic_classes.da_models import REQUEST_ID_PATTERN, Request
from pydantic_classes.da_request_record_models import (
    CRITERION_ID_PATTERN,
    ChatMessage,
    RequestRecord,
)

SUMMARY_LIMIT = 300
PATH_LIMIT = 200
TEXT_LIMIT = 200
OPTION_LIMIT = 300  # G7: the full option text; its button label is at most 60 (da_approach_text)
LIBRARY_LIMIT = 50
FILE_COUNT_LIMIT = 12
NEEDS_PEOPLE_LIMIT = 5
REUSE_COUNT_LIMIT = 3
REUSE_DECISION_LIMIT = 10
DESIGN_CHOICE_LIMIT = 3
LIBRARY_COUNT_LIMIT = 12
OPTION_COUNT_MIN = 2
OPTION_COUNT_MAX = 3

TEST_COUNT_LIMIT = 30
TEST_TEXT_LIMIT = 300
MAX_TESTER_CASES_PER_CRITERION = 3
MAX_DEVELOPER_CASES = 5

# Typed-text limits (spec section 1).
CUSTOM_ANSWER_LIMIT = 300
CHANGE_LIMIT = 1000
LIMIT_REASON_MIN = 10
LIMIT_REASON_LIMIT = 300
CASE_TEXT_LIMIT = 500
MAX_CHANGES = 3

FileAction = Literal["create", "modify"]
ReuseChoice = Literal["reuse", "extend", "ignore"]
ApproachSource = Literal["proposal", "settled", "change", "revision", "refine"]
CaseSource = Literal["tester", "developer"]
PlanChangeSource = Literal["tester_plan", "developer_case", "revision", "refine"]

# Where the Approach conversation is. "start" is not stored: it means no state row yet.
ApproachStep = Literal[
    "start",
    "choices",
    "review",
    "change",
    "limit_reason",
    "criterion_confirm",  # G28 C1: asked "go back to Understand?", answered by two buttons
    "tests_pending",
    "tests",
    "case_text",
    "case_check",
    "done",
    "escalated",
]


class _Shape(BaseModel):
    # extra="forbid": an unknown field name is an error, not silently dropped.
    model_config = ConfigDict(extra="forbid")


# --- the Generator's reply ---


class PlannedFile(_Shape):
    path: str = Field(min_length=1, max_length=PATH_LIMIT)
    action: FileAction
    purpose: str = Field(min_length=1, max_length=TEXT_LIMIT)
    # Discover hit numbers this file reuses.
    reuses: list[int] = Field(default_factory=list, max_length=REUSE_COUNT_LIMIT)
    # Upgrade I B1: the planner's pick from the architecture rules, and one line why. Empty with
    # no rules and in plans saved before Upgrade I.
    component: str = Field(default="", max_length=TEXT_LIMIT)
    component_reason: str = Field(default="", max_length=TEXT_LIMIT)


class NeedsPerson(_Shape):
    path: str = Field(min_length=1, max_length=PATH_LIMIT)
    reason: str = Field(min_length=1, max_length=TEXT_LIMIT)


class ReuseDecision(_Shape):
    hit_id: int
    decision: ReuseChoice
    reason: str = Field(min_length=1, max_length=TEXT_LIMIT)


class DesignChoice(_Shape):
    question: str = Field(min_length=1, max_length=TEXT_LIMIT)
    # What changes depending on the answer.
    impact: str = Field(min_length=1, max_length=TEXT_LIMIT)
    # The full text of each option (G7: this is what is saved as the developer's choice). No
    # recommended option: the developer decides (the same principle as rule R3 in Understand).
    options: list[Annotated[str, Field(min_length=1, max_length=OPTION_LIMIT)]] = Field(
        min_length=OPTION_COUNT_MIN, max_length=OPTION_COUNT_MAX
    )
    # G7: the short button text of each option, in the same order. Empty in plans saved before G7.
    labels: list[str] = Field(default_factory=list, max_length=3)
    # G7: the uncut text of a field that was cut (question, impact, option_N), for the tooltip.
    full_text: dict[str, str] = Field(default_factory=dict)

    def button_labels(self) -> list[str]:
        """What the buttons say. Old plans have no labels: they are made from the options."""
        if len(self.labels) == len(self.options):
            return self.labels
        return unique_labels([make_label(option) for option in self.options])


class ApproachReply(_Shape):
    """The Generator's one JSON reply (first call, settle call and change)."""

    summary: str = Field(min_length=1, max_length=SUMMARY_LIMIT)
    files: list[PlannedFile] = Field(default_factory=list, max_length=FILE_COUNT_LIMIT)
    needs_people: list[NeedsPerson] = Field(default_factory=list, max_length=NEEDS_PEOPLE_LIMIT)
    reuse_decisions: list[ReuseDecision] = Field(
        default_factory=list, max_length=REUSE_DECISION_LIMIT
    )
    # The policy limit (3 in the starter rulebook) is checked by da_approach_checks.
    design_choices: list[DesignChoice] = Field(default_factory=list, max_length=DESIGN_CHOICE_LIMIT)
    libraries: list[Annotated[str, Field(min_length=1, max_length=LIBRARY_LIMIT)]] = Field(
        default_factory=list, max_length=LIBRARY_COUNT_LIMIT
    )
    # Phase 8 approach lane: true when the asked change would need an acceptance criterion changed.
    # The app then refuses the reply and points to the requirement lane.
    changes_criteria: bool = False
    # G7: the uncut text of a field that was cut (summary, purpose_N), for the tooltip. Set by the
    # app, never by the AI.
    full_text: dict[str, str] = Field(default_factory=dict)
    # G19 L1: file path -> hit numbers the app cut for the per-file limit. Set by the app only.
    reuses_trimmed: dict[str, list[int]] = Field(default_factory=dict)


class ApproachDecision(_Shape):
    """A design choice the developer answered."""

    question: str
    choice: str
    custom: bool
    decided_at: AwareDatetime


class ApproachVersion(_Shape):
    """One saved version of the approach (a row in da_approach_versions). Append-only."""

    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    approach_version: int = Field(ge=1)
    source: ApproachSource
    record_version: int = Field(ge=1)
    rulebook_version: int = Field(ge=1)
    discovery_round: int = Field(ge=1)
    plan: ApproachReply
    decisions: list[ApproachDecision] = Field(default_factory=list)
    # Computed by the app, never by the AI.
    warnings: list[str] = Field(default_factory=list)
    zones_touched: list[str] = Field(default_factory=list)
    model: str = ""
    index_build: int | None = Field(default=None, ge=1)  # G5e: None = not recorded
    created_at: AwareDatetime | None = None


# --- the Tester's replies and the saved test plan ---


class TestCaseReply(_Shape):
    __test__ = False  # not a pytest class, whatever the name looks like

    criterion_id: str = Field(pattern=CRITERION_ID_PATTERN)
    given: str = Field(min_length=1, max_length=TEST_TEXT_LIMIT)
    expect: str = Field(min_length=1, max_length=TEST_TEXT_LIMIT)


class TestPlanReply(_Shape):
    __test__ = False

    cases: list[TestCaseReply] = Field(min_length=1, max_length=TEST_COUNT_LIMIT)


class TestCaseDraftReply(_Shape):
    """The Tester's answer to "Add a test case": one case, or null with a reason."""

    __test__ = False

    case: TestCaseReply | None = None
    note: str = Field(default="", max_length=TEST_TEXT_LIMIT)


class TestCase(_Shape):
    __test__ = False

    test_id: str = Field(pattern=r"^T-[1-9]\d*$")
    criterion_id: str = Field(pattern=CRITERION_ID_PATTERN)
    given: str
    expect: str
    source: CaseSource
    # Phase 8: written by the Tester for a new or changed criterion in the requirement lane.
    new: bool = False


class TestPlanVersion(_Shape):
    __test__ = False

    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    plan_version: int = Field(ge=1)
    # The approach version this plan was written for.
    approach_version: int = Field(ge=1)
    cases: list[TestCase]
    source_of_change: PlanChangeSource
    model: str = ""
    created_at: AwareDatetime | None = None


# --- the working state and the view ---


class DraftAnswer(_Shape):
    """G17 A4: one design answer picked in the question card, kept until Finish."""

    question: str
    option: str
    text: str = ""


class ApproachState(_Shape):
    """The working state of one request in Approach (a row in da_approach_state)."""

    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    step: ApproachStep = "review"
    # Design choices not answered yet, first in the list first.
    pending_choices: list[DesignChoice] = Field(default_factory=list)
    decisions: list[ApproachDecision] = Field(default_factory=list)
    accepted_approach_version: int = Field(default=0, ge=0)
    accepted_plan_version: int = Field(default=0, ge=0)
    change_count: int = Field(default=0, ge=0)
    # "Help requested: <question>" or "Escalated in Approach: <step>", else empty.
    open_item: str = ""
    limit_reason: str = ""
    draft_case: TestCaseReply | None = None
    # True when "Change the approach" was pressed on the tests step (G4: not counted in G9).
    change_from_tests: bool = False
    revision: int = Field(default=1, ge=1)
    # Upgrade I B1: the developer's component choice per planned file path.
    placements: dict[str, str] = Field(default_factory=dict)
    # G17 A4: answers picked in the card and not yet applied; empty in rows saved before G17.
    draft_answers: list[DraftAnswer] = Field(default_factory=list)
    draft_index: int = Field(default=0, ge=0)


class GateCheck(_Shape):
    name: str
    passed: bool
    detail: str = ""


class Clash(_Shape):
    """G23 U5 / G28 C1: one design decision that clashes with an accepted criterion.
    `from_approach` is False for an Understand decision, which Approach cannot ask again."""

    decision_label: str
    decision_text: str
    criterion_id: str
    sentence: str
    from_approach: bool


class ApproachView(BaseModel):
    """Everything the screen needs to show Approach for one request."""

    request: Request
    record: RequestRecord
    messages: list[ChatMessage]
    status_label: str
    step: ApproachStep
    # The latest round Discover saved (for the reuse table), or None.
    discovery: DiscoveryResult | None
    approach: ApproachVersion | None
    plan: TestPlanVersion | None
    gate: list[GateCheck]
    # (key, label) pairs in screen order; the key says which action a button stands for.
    buttons: list[tuple[str, str]]
    # What the text box is for at this step, or "" when it is closed.
    text_prompt: str
    # The label of the Send button: at the review and tests steps it is the action itself.
    send_label: str = "Send"
    note: str
    open_item: str
    draft_case: TestCaseReply | None
    change_count: int
    developer_case_count: int
    tests_folder: str
    # The soft limit of code files from the pinned rulebook (decision D-C).
    file_limit: int
    failed_first_call: bool
    # G7: every problem the checks found in the last failed plan (from the audit), for the tab.
    failed_problems: list[str] = Field(default_factory=list)
    # G7: button label -> the full option text, shown on hover and keyboard focus.
    option_hints: dict[str, str] = Field(default_factory=dict)
    revision: int
    demo_mode: bool
    # Phase 9: the accepted safety-net tests, shown read-only in the test plan ("Accepted in the
    # safety net"). Empty for a new-program request.
    safety_net_cases: list[SafetyCase] = Field(default_factory=list)
    # G15 E1: "How errors are reported", read only. Plain lines from the frozen contract, or one
    # sentence (`error_note`) when there is no agreement to show.
    error_lines: list[str] = Field(default_factory=list)
    error_note: str = ""
    # Upgrade I B1/B5: component names of the pinned rules, the resolved choice per file path, and
    # the line above the file table. All empty-ish when no rules are set.
    arch_components: list[str] = Field(default_factory=list)
    placements: dict[str, str] = Field(default_factory=dict)
    where_line: str = ""
    # G30 W1: "path: Agent: NAME (from the agent list)" per workflow and step file in the plan.
    agent_lines: list[str] = Field(default_factory=list)
    # G28 C1: the clash card at the review step (None = no clash), and whether the card may offer
    # "Change the criterion" (before the first build, and the clash is about an Approach decision).
    clash: Clash | None = None
    can_change_criterion: bool = False
