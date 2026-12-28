"""Data shapes for Understand: the request record, the interpreter's reply, chat and session.

The limits here (spec 3.3) work like DDS field lengths: a value that is too long is refused,
never cut short.
"""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from pydantic_classes.da_advice_models import AdviceItem
from pydantic_classes.da_models import REQUEST_ID_PATTERN, Request
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict

TITLE_LIMIT = 80
TEXT_LIMIT = 1000
LIST_ITEM_LIMIT = 300
LIST_LENGTH_LIMIT = 20
HINT_LIMIT = 200
QUESTION_COUNT = 4

ShortText = Annotated[str, Field(min_length=1, max_length=LIST_ITEM_LIMIT)]
LongText = Annotated[str, Field(max_length=TEXT_LIMIT)]
ShortList = Annotated[list[ShortText], Field(max_length=LIST_LENGTH_LIMIT)]

# The fields the interpreter may fill. Everything else in the record is filled by the app.
TEXT_FIELDS: tuple[str, ...] = (
    "title",
    "objective",
    "reason",
    "current_behaviour",
    "expected_behaviour",
    "inputs",
    "outputs",
)
LIST_FIELDS: tuple[str, ...] = (
    "functional_flow",
    "in_scope",
    "out_of_scope",
    "constraints",
    "references",
)
INTERPRETER_FIELDS: tuple[str, ...] = TEXT_FIELDS + LIST_FIELDS

# How a field is named in plain-language messages.
FIELD_LABELS: dict[str, str] = {
    "title": "Title",
    "objective": "Objective",
    "reason": "Reason",
    "current_behaviour": "Current behaviour",
    "expected_behaviour": "Expected behaviour",
    "inputs": "Inputs",
    "outputs": "Outputs",
    "functional_flow": "Functional flow",
    "in_scope": "In scope",
    "out_of_scope": "Out of scope",
    "acceptance_criteria": "Acceptance criteria",
    "constraints": "Constraints",
    "references": "References",
}

CRITERION_ID_PATTERN = r"^AC-[1-9]\d*$"
CriterionKind = Literal["success", "failure"]
# Fix G10 P1: who reads the output (empty = not asked yet).
OUTPUT_CONSUMERS: tuple[str, ...] = ("ai_search", "program", "person", "mixed", "none")
OutputConsumer = Literal["", "ai_search", "program", "person", "mixed", "none"]
CRITERION_PARTS: tuple[str, ...] = ("given", "when", "then")

Speaker = Literal["developer", "assistant", "system"]

# Where the conversation is. Each step allows one kind of input (see the flow module).
# "form" is the 4-box form of the Phase 6 fixes batch; "question" and "optional" are only used by
# requests saved before that change, which finish the old one-at-a-time way.
Step = Literal[
    "form", "question", "decision", "optional", "correction", "checkpoint", "senior", "done",
    "stopped",  # Fix G5: the safety check stopped the request
]
InputMode = Literal["form", "text", "choices", "waiting", "done", "stopped"]


class _Shape(BaseModel):
    # extra="forbid": an unknown field name is an error, not silently dropped.
    model_config = ConfigDict(extra="forbid")


# Fix G36 E1: how a gap that is "Not needed" is written. The developer types only a choice, never a
# question, so the two together cannot be typed by accident.
GAP_QUESTION_PREFIX = "Gap: "
NOT_NEEDED_LINE = "Not needed: "


class Decision(_Shape):
    question: ShortText
    choice: ShortText
    decided_at: AwareDatetime

    @property
    def gap_not_needed(self) -> bool:
        """A gap answered "Not needed" while the out-of-scope list was full. It stands for an
        out-of-scope line, so the checks read it as one and never as request text."""
        return self.question.startswith(GAP_QUESTION_PREFIX) and self.choice.startswith(
            NOT_NEEDED_LINE
        )


class Assumption(_Shape):
    text: ShortText
    # Why the assumption is safe, for example "Rulebook v1 glossary" (rule R4).
    basis: ShortText


class AssumedCase(_Shape):
    """One assumption written at "Proceed with these assumptions", with its Given, When, Then.
    Kept on the session until Confirm; only then does it become an acceptance criterion."""

    text: ShortText
    given: ShortText
    when: ShortText
    then: ShortText


class AcceptanceCriterion(_Shape):
    """One testable case: Given a situation, when an action, then something that can be seen."""

    # Given by the app, never by the AI. Renumbered AC-1..n while the request is a draft.
    id: str = Field(pattern=CRITERION_ID_PATTERN)
    kind: CriterionKind
    given: ShortText
    when: ShortText
    then: ShortText


CriteriaList = Annotated[list[AcceptanceCriterion], Field(max_length=LIST_LENGTH_LIMIT)]

# Phase 9 (Enhance). The ID of a must-not-change item; never reused, like a criterion ID.
NC_ID_PATTERN = r"^NC-[1-9]\d*$"
RequestKind = Literal["new", "enhance", "fix"]
# "" = not checked yet. "intentional" = he confirmed his local changes. "unchecked" = main could
# not be reached and he went on without the check (spec section 5).
FreshnessOverride = Literal["", "intentional", "unchecked"]


class MustNotChange(_Shape):
    """One line of the answer to "What must NOT change?"."""

    id: str = Field(pattern=NC_ID_PATTERN)
    text: ShortText


class RecordFreshness(_Shape):
    result: str = ""
    override: FreshnessOverride = ""


class RequestRecord(_Shape):
    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    version: int = Field(default=1, ge=1)
    rulebook_version: int = Field(ge=1)
    title: str = Field(default="", max_length=TITLE_LIMIT)
    objective: LongText = ""
    reason: LongText = ""
    current_behaviour: LongText = ""
    expected_behaviour: LongText = ""
    functional_flow: ShortList = Field(default_factory=list)
    in_scope: ShortList = Field(default_factory=list)
    out_of_scope: ShortList = Field(default_factory=list)
    inputs: LongText = ""
    outputs: LongText = ""
    acceptance_criteria: CriteriaList = Field(default_factory=list)
    constraints: ShortList = Field(default_factory=list)
    references: ShortList = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    assumptions: Annotated[list[Assumption], Field(max_length=LIST_LENGTH_LIMIT)] = Field(
        default_factory=list
    )
    # B2 S8: why no negative scenario applies (only the developer sets it, never the interpreter).
    no_negative_reason: str = Field(default="", max_length=200)
    # Filled by the app only, so no length limits that could block the app's own work.
    open_items: list[str] = Field(default_factory=list)
    answered_questions: list[Annotated[int, Field(ge=1, le=QUESTION_COUNT)]] = Field(
        default_factory=list
    )
    # Phase 9 (Enhance). All optional with empty defaults, so records saved before it still load.
    kind: RequestKind = "new"
    targets: list[str] = Field(default_factory=list)
    today: LongText = ""
    must_not_change: list[MustNotChange] = Field(default_factory=list)
    functions_in_scope: list[str] = Field(default_factory=list)
    capability: str = ""
    capability_confirmed: bool = True
    named_senior: str = ""
    freshness: RecordFreshness = Field(default_factory=RecordFreshness)
    # Fix G5 P5: the safety check found destructive data work. Set by the app only; it adds the
    # "Destructive data change" review zone to the plan (a senior becomes a required reviewer).
    destructive: bool = False
    # Fix G9 U6: "RX-n: <rule> allowed for <criterion>, approved by <senior>, <reason>". Written by
    # the app when a senior approves an exception; old records read as none.
    exceptions: list[str] = Field(default_factory=list)
    # Fix G13 L5: advice from the rule check that never blocks (Should fix and FYI rules). Written
    # by the app after each rule check; old records read as none.
    rule_notes: list[str] = Field(default_factory=list)
    # Fix G10 P1: what reads the output. Empty = not known yet (old records read as empty).
    output_consumer: OutputConsumer = ""
    # Fix G10 A3: the design advice given for this request (old records read as none).
    advice_items: list[AdviceItem] = Field(default_factory=list)
    # Fix G10 A7: "AV-n: switched|kept ..." lines, written by the app (old records read as none).
    advice_notes: list[str] = Field(default_factory=list)

    @property
    def left_out(self) -> list[str]:
        """Fix G36 E1: the out-of-scope lines, plus the "Not needed" gaps that found that list
        full and were saved as a decision."""
        decided = [f"{d.question} {d.choice}" for d in self.decisions if d.gap_not_needed]
        return [*self.out_of_scope, *decided]


class Ambiguity(_Shape):
    text: ShortText
    # Material: it changes what gets built, so the developer must decide (rule R3).
    material: bool
    # Material only: 2 or 3 choices. Checked by da_understand_checks, so the count problem is
    # reported in plain words and sent back to the interpreter.
    options: list[ShortText] = Field(default_factory=list)
    # Minor only: what was assumed and why.
    assumption: Assumption | None = None


class ReplyCriterion(_Shape):
    """A criterion as the AI writes it: no id. Kind and lengths are checked by da_understand_checks,
    so a problem becomes a plain retry note naming the criterion."""

    kind: str
    given: str
    when: str
    then: str


class InterpreterReply(_Shape):
    # Field name -> new value. Which names and value types are allowed is checked by
    # da_understand_checks, so a wrong one becomes a plain retry note.
    updates: dict[str, str | list[str]] = Field(default_factory=dict)
    ambiguities: list[Ambiguity] = Field(default_factory=list)
    hint: str = Field(default="", max_length=HINT_LIMIT)
    # Left out or null: the criteria stay as they are. A list: the full new list.
    acceptance_criteria: list[ReplyCriterion] | None = None


class ChatMessage(BaseModel):
    # frozen=True: chat messages are append-only, in memory too (rule R5).
    model_config = ConfigDict(frozen=True)

    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    sent_at: AwareDatetime
    speaker: Speaker
    text: str


class PendingDecision(_Shape):
    question: ShortText
    options: list[ShortText]


class QuestionAnswer(_Shape):
    """G12 Q1: the answer to one popup question. `key` names the question, `option` is the chosen
    option's plain label, `text` is the reason or the developer's own answer. `criterion` is the
    ID picked for Replace or Merge (Fix G36 C8; old answers read as none)."""

    key: str
    option: str
    text: str = ""
    criterion: str = ""


class AutoReword(_Shape):
    """G13 L7: a pure-wording fix applied without a question. Kept so Undo can put `old_then` back
    and turn `conflict` into a normal question."""

    criterion: str
    old_then: str
    conflict: RuleConflict


class PackageIssue(_Shape):
    """G13 K3: a package the plan or the build needs that the server does not have. `alternative`
    is an installed package the design-advice check already named ("" when it named none)."""

    name: str
    alternative: str = ""


class UnderstandSession(_Shape):
    """The working state of one unfinished conversation, like a work file between screens."""

    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    step: Step = "question"
    current_question: int = Field(default=1, ge=1, le=QUESTION_COUNT)
    record: RequestRecord
    # Asked one at a time, first in the list first.
    pending_decisions: list[PendingDecision] = Field(default_factory=list)
    material_decisions_asked: int = 0
    # B2 S7: how many of the first pending decisions the chat already listed (batch of up to 3).
    decisions_announced: int = 0
    needs_senior: bool = False
    # B2 S7f: decisions past the limit wait here with their options, so a senior can reopen them;
    # extra_decision_rounds is the extra room he gave (it adds to the rulebook limit).
    aside_decisions: list[PendingDecision] = Field(default_factory=list)
    extra_decision_rounds: int = Field(default=0, ge=0)
    # B2 S7d: the Proceed assumptions, waiting for Confirm to become acceptance criteria.
    assumed_cases: list[AssumedCase] = Field(default_factory=list)
    optional_done: bool = False
    checkpoint_help: bool = False
    # The interpreter's hint, shown with the next question.
    next_hint: str = ""
    last_changed_fields: list[str] = Field(default_factory=list)
    # Fix G9 U5: the last rule check. rule_check_for says which text it read (a fingerprint), so a
    # check is never trusted after the text changed. Old sessions read as "not run".
    rule_conflicts: list[RuleConflict] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)  # F1: cases no criterion covers (old = none)
    rule_check_state: Literal["not_run", "ok", "failed"] = "not_run"
    rule_check_for: str = ""
    # Fix G10 A6/A8: the open design advice and the text it read (advice_fingerprint). Same idea
    # as the rule check: advice is never trusted after the text changed. Old sessions: not run.
    advice_open: list[AdviceItem] = Field(default_factory=list)
    advice_state: Literal["not_run", "ok", "failed"] = "not_run"
    advice_for: str = ""
    # Fix G12 Q1/Q6: the popup answers so far, where he left off, and the gap cases already
    # answered (later rule checks drop a gap that only rewords one). Old sessions read as empty.
    question_answers: list[QuestionAnswer] = Field(default_factory=list)
    popup_index: int = Field(default=0, ge=0)
    # Fix G36 B4: why the card at popup_index was opened again: its saved answer no longer fits.
    popup_error: str = ""
    # Fix G36 D3: the one round of gap questions with a full criteria list is answered. False again
    # as soon as a check finds room.
    full_gap_round_done: bool = False
    # Fix G25 A3: advice question keys whose Switch failed once; they come back without Switch.
    advice_failed: list[str] = Field(default_factory=list)
    # The popup shows after a redraw until the last answer (Q4). True by default, so an old
    # button-style session that waits at the correction step opens with the popup showing (Q12).
    popup_open: bool = True
    answered_gaps: list[str] = Field(default_factory=list)
    # Fix G49 A4/A5: the gaps on "I need help", which wait for the senior until he answers them, and
    # the cases a chat line has named as not asked. Old sessions read as empty.
    helped_gaps: list[Gap] = Field(default_factory=list)
    named_gaps: list[str] = Field(default_factory=list)
    # Fix G13 L2: per criterion, the "then" values the developer replaced in this request, so a
    # later check cannot suggest one back (loop breaker). Old sessions read as empty.
    replaced_results: dict[str, list[str]] = Field(default_factory=dict)
    # Fix G13 L7: rewordings applied without a question that can still be undone (old = none).
    auto_rewords: list[AutoReword] = Field(default_factory=list)
    # Fix G13 K3: packages the build could not use, asked about in the popup (old = none).
    package_issues: list[PackageIssue] = Field(default_factory=list)
    # The notes "Use X instead of Y" he chose; the Build reads them with the rule notes.
    package_choices: list[str] = Field(default_factory=list)
    # Stored in its own column; goes up by 1 with every save (stale-save protection, rule R7).
    revision: int = Field(default=1, ge=1)


class UnderstandView(BaseModel):
    """Everything the screen needs to show one request (used by the 2B screen)."""

    request: Request
    record: RequestRecord
    messages: list[ChatMessage]
    status_label: str
    progress_text: str
    answered_count: int
    input_mode: InputMode
    prompt: str
    choices: list[str]
    can_skip: bool
    changed_fields: list[str]
    # Which Summary fields the screen shows yet (W5). The record still holds all of them.
    visible_fields: list[str]
    # At a decision the text box opens for "Other, type here" (W3).
    custom_choice_allowed: bool
    # The label of the Send button: at the checkpoint it says what typing does there.
    send_label: str = "Send"
    # What the open text box says about typing, next to the choice buttons ("" = nothing special).
    text_prompt: str = ""
    revision: int
    demo_mode: bool
    # Fix G9 U9: "Rule check: not run (older request)" for a request confirmed before the check
    # existed. "" when the check ran or the request is not confirmed yet.
    rule_check_note: str = ""
    # Fix G12 Q4: how many popup questions are open (Send waits while this is above 0), and whether
    # the popup shows now.
    open_questions: int = 0
    popup_open: bool = False
