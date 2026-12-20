"""What each Refine button does (Phase 8 step 16a). No Dash here: the callbacks stay thin (R12).

Two functions:
- `get_refine_bar`: for the situation the request is in, the note line, the buttons and whether the
  text box is open. The page draws it; a click comes back as a key.
- `perform_refine`: one key to one engine call (or a short chain, like the Phase 6 "starts by
  itself" steps). Returns an `Outcome`: the job the caller must start (`"build"` means call
  `build_runner.submit_build`) and a message for a chained step that failed.

AS400 picture: the command-key line (which keys are lit) and the function-key program (what each
key calls). The checks themselves stay in the engine functions built in steps 5 to 12.
"""

from collections.abc import Callable
from dataclasses import dataclass

from agents import da_build_flow as build_flow
from agents import da_criterion_change as criterion_change
from agents import da_refine_approach as approach
from agents import da_refine_bug as bug
from agents import da_refine_edit as edit
from agents import da_refine_explain as explain
from agents import da_refine_fixit as fixit
from agents import da_refine_flow as rflow
from agents import da_refine_help as help_
from agents import da_refine_lanes as lanes
from agents import da_refine_owntest as owntest
from agents import da_refine_picks as picks
from agents import da_refine_revision as revision
from agents import da_refine_rules as rules
from agents.da_disabled_reasons import REVISION_ANSWER_FIRST
from agents.da_discover_flow import (
    CONFIRM_OPTION,
    ESCALATE_OPTION,
    HINT_OPTION,
    HINT_QUESTION,
    get_discovery_view,
)
from agents.da_handoff_screen import CS1, CS3
from agents.da_refine_hooks import STEP_REQ_APPROACH, STEP_REQ_FINDINGS
from agents.da_refine_screen import RefineBox, get_refine_box
from configs.da_config import ConfigError
from db_table_functions.da_db import DatabaseBusyError, open_db
from db_table_functions.db_tbl_da_build import (
    ensure_build_tables,
    read_build_run,
    read_build_state,
    read_rounds,
)
from db_table_functions.db_tbl_da_refine import RefineError, read_refine_state, read_tested
from db_table_functions.db_tbl_da_requests import read_request
from db_table_functions.db_tbl_da_rulebook import RulebookError
from db_table_functions.db_tbl_da_tester import read_reviews
from db_table_functions.db_tbl_da_understand import (
    STALE_MESSAGE,
    StaleRevisionError,
    UnderstandError,
)
from db_table_functions.db_tbl_da_workspace import ensure_workspace_tables, read_workspace_state
from pydantic_classes.da_models import STATUS_CLARIFICATION, STATUS_NOT_PASSING, STATUS_REVISION

# Problems the developer can read. Anything else is a real bug and is allowed to stop loudly.
SHOWN_CHAIN_ERRORS = (UnderstandError, RulebookError, DatabaseBusyError, ConfigError)
BUILD_JOB = "build"
BROWSER_KEYS = (rflow.RESCAN_KEY, "restore_go")  # these run in the browser, never here
SEND_KEY = "send"
CANCEL_CHANGE_KEY, CANCEL_CHANGE_LABEL = "cancel_change", "Cancel the change"  # Fix G28 C6

# Labels of the buttons that are not defined next to their engine function.
LABELS = {
    "cancel": lanes.CANCEL_LABEL,
    "revise": "Try again",
    "discover": "Try again",
    "rev_approach": "Try again",
    "approach_change": "Try again",
    "findings_ok": CONFIRM_OPTION,
    "bug_fix": "Start the fix",
    "help": "Get help",
    "apply": picks.APPLY_LABEL,
}
LANE_KEYS = {
    "lane_requirement": "requirement",
    "lane_approach": "approach",
    "lane_bug": "bug",
}
PICK_LINE = lanes.PICK_LINE
EXPLAIN_KEY, DECIDE_KEY = "explain_simple", "decide_help"  # B2 S3
SUGGESTED_TAG = " (Suggested)"

# step -> (note, buttons, text placeholder or "", Send label). The lane steps of spec sections 4-8.
CHECKPOINT_PROMPT = "Type a correction, or press Confirm v2."
BUG_PROMPT = "Describe the bug in your own words, then press Send."
LANE_STEPS: dict[str, tuple[str, list[tuple[str, str]], str, str]] = {
    lanes.STEP_REQ_REVISE: (
        "I could not work out the change yet.",
        [("revise", LABELS["revise"]), ("cancel", lanes.CANCEL_LABEL)],
        "",
        "Send",
    ),
    lanes.STEP_REQ_CHECKPOINT: (
        "Check the change above.",
        [("confirm_v2", lanes.CONFIRM_V2_LABEL), ("cancel", lanes.CANCEL_REVISION_LABEL)],
        CHECKPOINT_PROMPT,
        lanes.CORRECT_LABEL,
    ),
    lanes.STEP_REQ_DISCOVER: ("Discover on the new version.", [("discover", "Try again")], "", ""),
    # F4: the three Phase 3 buttons. Something's missing is the text box (Send); the cap is below.
    STEP_REQ_FINDINGS: (
        "Check the findings.",
        [("findings_ok", CONFIRM_OPTION), ("findings_escalate", ESCALATE_OPTION)],
        HINT_QUESTION,
        HINT_OPTION,
    ),
    STEP_REQ_APPROACH: (
        "Planning the changed request.", [("rev_approach", "Try again")], "", ""
    ),
    lanes.STEP_APPROACH: (
        "Changing the approach.",
        [("approach_change", "Try again"), ("cancel", lanes.CANCEL_LABEL)],
        "",
        "",
    ),
    lanes.STEP_APPROACH_REFUSED: (
        "That change touches a criterion.",
        [("switch", approach.SWITCH_LABEL), ("cancel", lanes.CANCEL_LABEL)],
        "",
        "",
    ),
    lanes.STEP_BUG: ("Describe the bug.", [("cancel", lanes.CANCEL_LABEL)], BUG_PROMPT, "Send"),
    lanes.STEP_BUG_CONFIRM: (
        "Is this the bug?",
        [
            ("repro_yes", bug.YES_LABEL),
            ("repro_no", bug.NO_LABEL),
            ("cancel", lanes.CANCEL_LABEL),
        ],
        "",
        "",
    ),
    lanes.STEP_BUG_HELP: (
        "I could not get a test that fails.",
        [("repro_no", bug.NO_LABEL), ("cancel", lanes.CANCEL_LABEL)],
        "",
        "",
    ),
    lanes.STEP_BUG_REBUILD: ("The test is saved.", [("bug_fix", LABELS["bug_fix"])], "", ""),
    owntest.STEP_OWN_CONFIRM: (
        "Your new test passes today.",
        [("own_add", owntest.ADD_LABEL), ("own_drop", owntest.DROP_LABEL)],
        "",
        "",
    ),
    owntest.STEP_OWN_FAILS: (
        owntest.FAILS_LINE,
        [("own_bug", owntest.YES_FIX_LABEL), ("own_drop", owntest.DROP_LABEL)],
        "",
        "",
    ),
    owntest.STEP_OWN_CONFLICT: (
        "Your test and a criterion disagree.",
        [
            ("own_change_req", owntest.CHANGE_REQ_LABEL),
            ("own_change_test", owntest.CHANGE_TEST_LABEL),
        ],
        "",
        "",
    ),
}
# Steps where Get help is added (the request is REVISION_IN_PROGRESS, spec section 10).
HELP_STATUSES = (STATUS_REVISION,)


@dataclass
class Outcome:
    job: str = ""  # "build": the caller starts the build runner
    message: str = ""  # a problem of a chained step; the first step is already saved


# --- 1. which buttons ---


def get_refine_bar(settings, request_id: str) -> RefineBox:
    """The Refine controls for the step the request is at. `offered` False means none."""
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)
        ensure_workspace_tables(conn)
        conn.execute("BEGIN")
        request = read_request(conn, request_id)
        build = read_build_state(conn, request_id)
        state = read_refine_state(conn, request_id)
        workspace = read_workspace_state(conn, request_id)
        run = read_build_run(conn, request_id, build.build_number) if build else None
        passing = _passing_check(conn, request_id, build, run) if request and build else None
    rev = state.revision if state else 0
    step = state.step if state else lanes.STEP_START
    if (
        request is not None
        and state is not None
        and state.criterion_change
        and request.status == STATUS_CLARIFICATION
        and step in (lanes.STEP_REQ_REVISE, lanes.STEP_REQ_CHECKPOINT)
    ):
        return _criterion_change_bar(step, rev, state)
    if request is not None and state is not None and state.criterion_change and build is None:
        # G28 C4: after Confirm v2 there is still no build; the lane's later steps show as usual.
        if step == STEP_REQ_FINDINGS:
            return _findings_bar(settings, request_id, rev)
        if step == STEP_REQ_APPROACH:
            return _lane_bar(step, request.status, rev, state)
    if request is None or build is None or build.build_number == 0:
        return RefineBox()
    if build.step == picks.STEP:
        note = "Pick Keep mine or Take the AI's for each place, then press Apply my choices."
        return RefineBox(
            offered=True, lane=True, note=note, refine_revision=rev,
            buttons=[("apply", LABELS["apply"])],
        )
    if step == lanes.STEP_LANE_CHOICE:
        return _lane_choice_bar(state, rev)
    if step == STEP_REQ_FINDINGS:
        return _findings_bar(settings, request_id, rev)
    if step in LANE_STEPS:
        box = _lane_bar(step, request.status, rev, state)
        if step == lanes.STEP_REQ_CHECKPOINT and state and request.status == STATUS_REVISION:
            # G24 V6: conflicts and gaps are on the question card; only Try again, the could-not-run
            # line and the advice lines stay here. V5: Confirm v2 is off while a question is open.
            box.buttons = [*rules.checkpoint_buttons(state), *box.buttons]
            lines = [box.note, rules.checkpoint_note(state)]
            if any(rules.open_items(state)):
                box.disabled_keys.append("confirm_v2")
                lines.append(REVISION_ANSWER_FIRST)
            box.note = "\n".join(part for part in lines if part)
        return box
    mode = workspace.mode if workspace else "picker"
    box = get_refine_box(settings, request_id, request.status, build.step, mode)
    if not box.offered or step != lanes.STEP_START:
        return box
    box.refine_revision = rev
    restore, browser = _restore_buttons(settings, request_id, state, box)
    check = [item for item in box.buttons if item[0] == rflow.CHECK_KEY]
    # In this order: the R3 buttons, Check my edits, then the Restore ones.
    # The R3 buttons and the merged line belong to C-S1 only (C-S3: Run tests, Discard, Get help).
    on_cs1 = box.screen == CS1
    box.buttons = [*(_edit_buttons(request.status, run) if on_cs1 else []), *check, *restore]
    box.browser_buttons = [*box.browser_buttons, *browser]
    box.note = box.note or box.line  # a Restore step's own note wins over the screen's line
    if passing and on_cs1:
        if box.restore_build and box.restore_build != build.build_number:
            with open_db(settings.db_path) as conn:  # P1 asks about the build being restored now
                pick_run = read_build_run(conn, request_id, box.restore_build)
        else:
            pick_run = None  # no restore pending, or Undo back to the tested set itself
        _lead_with_must_fix(box, passing, restore, pick_run)
    return box


def _criterion_change_bar(step: str, rev: int, state) -> RefineBox:
    """Fix G28 C3: the requirement lane's box inside Understand, before any build. The edit box
    starts with the criterion's text; the only way out besides Confirm v2 is Cancel the change."""
    mark = state.criterion_change
    cancel = (CANCEL_CHANGE_KEY, CANCEL_CHANGE_LABEL)
    if step == lanes.STEP_REQ_REVISE:
        return RefineBox(
            offered=True, lane=True, refine_revision=rev, step=step, buttons=[cancel],
            note=f"Edit {mark.criterion_id} below, then press Send.",
            text_open=True, placeholder=mark.prefill, prefill=mark.prefill, send_label="Send",
        )
    box = _lane_bar(step, STATUS_CLARIFICATION, rev, state)
    kept = [b for b in box.buttons if b[0] != "cancel"]
    box.buttons = [*rules.checkpoint_buttons(state), *kept, cancel]
    lines = [box.note, rules.checkpoint_note(state)]
    if any(rules.open_items(state)):
        box.disabled_keys.append("confirm_v2")
        lines.append(REVISION_ANSWER_FIRST)
    box.note = "\n".join(part for part in lines if part)
    return box


def _passing_check(conn, request_id: str, build, run) -> tuple[int, int] | None:
    """G15 P2: (tests passed, open Must fix count) when the build is NOT_PASSING only because the
    Tester's review of a passing check run still has a Must fix; else None."""
    if run is None or run.kind != "check" or run.result_status != STATUS_NOT_PASSING:
        return None
    tested = read_tested(conn, request_id)["last_tested_build"]
    if tested and tested != build.build_number:
        return None  # a restore put another build back: that check run is not about these files
    rounds = read_rounds(conn, request_id, build.build_number)
    reviews = read_reviews(conn, request_id, build.build_number)
    layer_b = rounds[-1].layer_b if rounds else None
    if layer_b is None or not layer_b.ok or not reviews:
        return None
    must = [f for f in reviews[-1].findings if f.kept and f.severity == "must_fix"]
    return (len(layer_b.tests), len(must)) if must else None


def _lead_with_must_fix(box: RefineBox, passing: tuple[int, int], restore: list, pick_run) -> None:
    """G15 P2: the bar says what is left, and the restore list stands alone (it opens only from
    Restore an earlier version). P1: restoring a build that did not pass asks first."""
    tests, must = passing
    keys = [key for key, _ in restore]
    if "restore_cancel" in keys:  # the restore list or the warning is open
        box.buttons = list(restore)
    else:
        # G17 C-S1b: one merged line (the G15 note and the handoff line), all five buttons stay.
        box.note = f"Your edits pass all tests. {box.unlock} See the Tests tab."
    if pick_run is not None and pick_run.result_status == STATUS_NOT_PASSING:
        box.note = (
            f"Build {pick_run.build_number} did not pass. Your edits passed all {tests} tests and "
            f"have {must} Must fix. Restore build {pick_run.build_number} anyway?"
        )
        box.buttons = [("restore_cancel", "Keep my edits")]


def _edit_buttons(status: str, run) -> list:
    """After a failed check run two of the R3 buttons (G17 C-S1b: "I'll fix it myself" is gone,
    Re-scan already says it; the server action stays for old windows)."""
    if status == STATUS_NOT_PASSING and run is not None and run.kind == "check":
        return [
            (edit.FIX_EDIT_KEY, edit.FIX_EDIT_LABEL),
            (edit.EDIT_RIGHT_KEY, edit.EDIT_RIGHT_LABEL),
        ]
    return []


def _restore_buttons(settings, request_id: str, state, box: RefineBox):
    """(server buttons, browser buttons). The three parts of the Restore flow: the plain button,
    the list of builds, or the warning with Restore build N (browser) and Cancel."""
    pick = state.restore_pick if state else 0
    versions = rflow.list_versions(settings, request_id)
    others = [v for v in versions if not v.is_last_tested]
    tested = next((v.build_number for v in versions if v.is_last_tested), 0)
    # G17 C3: edits waiting (C-S3) means the tested set can be put back with Discard my changes.
    undo = bool(tested) and box.screen == CS3
    if pick == tested and not undo:
        pick = 0  # the restore is done: the choice is used up
    if undo and pick != tested:
        pick = 0  # a list or preview left open before his edits were found must not hide Discard
    cancel = ("restore_cancel", lanes.CANCEL_LABEL)
    if pick == -1 and others:
        listed = [(f"restore_pick:{v.build_number}", f"Restore build {v.build_number}")
                  for v in reversed(others[-5:])]
        box.note = "Pick the build to go back to."
        return [*listed, cancel], []
    if pick > 0:
        box.note = f"Restore build {pick}: read the chat, then press the button."
        box.restore_build = pick
        return [cancel], [("restore_go", f"Restore build {pick}")]
    if undo:  # one click, same restore write and the same preview as a confirm
        return [(f"restore_pick:{tested}", rflow.DISCARD_LABEL)], []
    # C5: only when more than one tested version exists (an edit run, a Fix it, a lane, a typed
    # change or the B9 rebuild after a write stop makes a second one). Never in C-S3 (above).
    if len(versions) > 1:
        return [(rflow.RESTORE_KEY, rflow.RESTORE_LABEL)], []
    return [], []


def _lane_choice_bar(state, rev: int) -> RefineBox:
    buttons = [(f"lane_{lane}", label) for lane, label in lanes.LANE_LABELS.items()]
    suggested = f"lane_{state.suggested_lane}" if state and state.suggested_lane else ""
    buttons.sort(key=lambda item: item[0] != suggested)  # the suggestion first, he still decides
    if suggested and not state.lane_unusable:
        buttons[0] = (suggested, buttons[0][1] + SUGGESTED_TAG)
    buttons += [(EXPLAIN_KEY, explain.EXPLAIN_LABEL), (DECIDE_KEY, explain.DECIDE_LABEL)]
    note = (state.suggested_reason + " " if state and state.suggested_reason else "") + PICK_LINE
    if state and state.lane_unusable:
        note = lanes.NO_SUGGESTION_LINE
    return RefineBox(
        offered=True, lane=True, note=note, refine_revision=rev,
        buttons=[*buttons, ("cancel", lanes.CANCEL_LABEL)],
    )


def _findings_bar(settings, request_id: str, rev: int) -> RefineBox:
    """The findings step after a revision: the Phase 3 buttons and the Phase 3 round cap."""
    view = get_discovery_view(settings, request_id)
    note, buttons, prompt, send = LANE_STEPS[STEP_REQ_FINDINGS]
    if not view.can_hint:
        note = view.cap_message or note
        prompt = ""
    else:
        note = f"{note} Round {view.rounds_used} of {view.max_rounds}."
    return RefineBox(
        offered=True, lane=True, note=note, buttons=list(buttons), refine_revision=rev,
        text_open=bool(prompt), placeholder=prompt, send_label=send, step=STEP_REQ_FINDINGS,
    )


def _lane_bar(step: str, status: str, rev: int, state=None) -> RefineBox:
    note, buttons, prompt, send = LANE_STEPS[step]
    buttons = list(buttons)
    if step == lanes.STEP_REQ_REVISE and state and state.revise_unclear:
        # G23 R4: not a technical failure, so no Try again; the text box is open for the answer.
        buttons = [item for item in buttons if item[0] != "revise"]
        prompt, note = lanes.REVISE_UNCLEAR_LINE, "Say what to change."
    if status in HELP_STATUSES:
        buttons.append(("help", LABELS["help"]))
    return RefineBox(
        offered=True, lane=True, note=note, buttons=buttons, refine_revision=rev,
        text_open=bool(prompt), placeholder=prompt, send_label=send or "Send", step=step,
    )


# --- 2. what a key does ---


@dataclass
class _Call:
    key: str
    settings: object
    request_id: str
    refine_revision: int
    build_revision: int
    text: str
    arg: str

    def rr(self) -> int:
        """The Refine revision now. Used by the second step of a chain."""
        return lanes.get_refine_revision(self.settings, self.request_id)

    def br(self) -> int:
        return build_flow.get_revision(self.settings, self.request_id)


def perform_refine(
    settings,
    key: str,
    request_id: str,
    refine_revision: int,
    text: str = "",
    arg: str = "",
    build_revision: int = 0,
) -> Outcome:
    """Call the one engine function a key stands for. An old window is refused by the engine.
    `build_revision` is only used by the keys that work on the build (check, re-scan, restore)."""
    call = _Call(key, settings, request_id, refine_revision, build_revision, text or "", arg)
    if key.startswith("restore_pick:"):  # the build number rides in the button key
        call.key, call.arg = "restore_pick", key.partition(":")[2]
    if key.startswith(rules.KEY_PREFIX):  # F5: "rc:use:1", the action and number ride in the key
        call.key, call.arg = "rule", key
    handler = HANDLERS.get(call.key)
    if handler is None:
        raise RefineError("That button runs in your browser or does not exist.")
    # An old window is refused first, before the step is looked at (a second click would
    # otherwise get "not possible at this step" instead of the stale-window message, rule F2).
    if call.rr() != refine_revision:
        raise StaleRevisionError(STALE_MESSAGE)
    return handler(call)


def _chain(call: _Call, step: Callable[[], object]) -> Outcome:
    """The step that starts by itself after the click (like Discover after Proceed). A problem is
    shown as a message and the screen offers Try again; the first step stays saved."""
    try:
        step()
    except SHOWN_CHAIN_ERRORS as error:
        return Outcome(message=str(error))
    return Outcome(job=_job(call))


def _job(call: _Call) -> str:
    step = build_flow.get_state(call.settings, call.request_id).step
    return BUILD_JOB if step == "b_running" else ""


def _send(call: _Call) -> Outcome:
    state = lanes.get_refine_state(call.settings, call.request_id)
    step = state.step if state else lanes.STEP_START
    s, r, rr = call.settings, call.request_id, call.refine_revision
    if step in (lanes.STEP_REQ_CHECKPOINT, lanes.STEP_REQ_REVISE):  # REVISE: only when it is open
        lanes.revise(s, r, rr, correction=call.text)
    elif step == lanes.STEP_BUG:
        bug.start_repro(s, r, rr, description=call.text)
    elif step == STEP_REQ_FINDINGS:
        revision.add_findings_hint(s, r, rr, call.text)
        return Outcome()
    elif step == lanes.STEP_START:
        lanes.suggest(s, r, call.text, rr)
    else:
        raise RefineError("That is not possible at this step of the Refine.")
    return Outcome()


def _lane(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    lane = LANE_KEYS[call.key]
    lanes.choose_lane(s, r, lane, call.refine_revision)
    if lane == "requirement":
        return _chain(call, lambda: lanes.revise(s, r, call.rr()))
    if lane == "approach":
        return _chain(call, lambda: approach.start_approach_change(s, r, call.rr()))
    return _chain(call, lambda: bug.start_repro(s, r, call.rr()))


def _plain(function: Callable) -> Callable[[_Call], Outcome]:
    """A key that calls `function(settings, request_id, refine_revision)` and nothing else."""

    def run(call: _Call) -> Outcome:
        function(call.settings, call.request_id, call.refine_revision)
        return Outcome()

    return run


def _with_build_revision(function: Callable) -> Callable[[_Call], Outcome]:
    def run(call: _Call) -> Outcome:
        function(call.settings, call.request_id, call.build_revision)
        return Outcome(job=_job(call))

    return run


def _confirm_v2(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    state = lanes.confirm_revision(s, r, call.refine_revision)
    if state.step != lanes.STEP_REQ_DISCOVER:  # G24 V4/V5: blocked or repeated, nothing to chain
        return Outcome()
    if state.criterion_change and criterion_change.skip_discover_if_unchanged(s, r, call.rr()):
        # G28 C4: only criteria changed, the Discover results are kept; go straight to the Approach
        return _chain(call, lambda: revision.start_revision_approach(s, r, call.rr()))
    return _chain(call, lambda: revision.run_discover(s, r, call.rr()))


def _rule(call: _Call) -> Outcome:
    rules.perform_rule_button(
        call.settings, call.request_id, call.refine_revision, call.arg, call.text
    )
    return Outcome()


def _findings_ok(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    revision.confirm_findings(s, r, call.refine_revision)
    return _chain(call, lambda: revision.start_revision_approach(s, r, call.rr()))


def _switch(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    approach.switch_to_requirement(s, r, call.refine_revision)
    return _chain(call, lambda: lanes.revise(s, r, call.rr()))


def _edit_right(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    edit.edit_right(s, r, call.refine_revision)
    return _chain(call, lambda: lanes.revise(s, r, call.rr()))


def _repro_yes(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    bug.confirm_repro(s, r, call.refine_revision)
    return _chain(call, lambda: bug.start_bug_fix(s, r, call.rr()))


def _own_add(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    owntest.confirm_own_test(s, r, call.refine_revision)
    return _chain(call, lambda: rflow.start_check(s, r, call.br(), after_new_test=True))


def _own_bug(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    owntest.treat_as_bug(s, r, call.refine_revision)
    return _chain(call, lambda: bug.start_bug_fix(s, r, call.rr()))


def _own_change_req(call: _Call) -> Outcome:
    s, r = call.settings, call.request_id
    owntest.change_what_it_does(s, r, call.refine_revision)

    def start_lane():
        lanes.choose_lane(s, r, "requirement", call.rr())
        lanes.revise(s, r, call.rr())

    return _chain(call, start_lane)


def _fix_edit(call: _Call) -> Outcome:
    edit.fix_edit(call.settings, call.request_id, call.refine_revision)
    return Outcome(job=_job(call))


def _bug_fix(call: _Call) -> Outcome:
    bug.start_bug_fix(call.settings, call.request_id, call.refine_revision)
    return Outcome(job=_job(call))


def _fix_it(call: _Call) -> Outcome:
    fixit.fix_it(call.settings, call.request_id, call.refine_revision, call.arg)
    return Outcome(job=_job(call))


def _add_case(call: _Call) -> Outcome:
    owntest.add_test_case(call.settings, call.request_id, call.refine_revision, call.arg, call.text)
    return Outcome()


def _restore_pick(call: _Call) -> Outcome:
    edit.pick_restore(call.settings, call.request_id, int(call.arg), call.refine_revision)
    return Outcome()


def perform_pick(
    settings, request_id: str, path: str, conflict_id: str, choice: str, build_revision: int
) -> None:
    """Keep mine or Take the AI's for one conflict (the build revision is the window's)."""
    picks.pick(settings, request_id, path, conflict_id, choice, build_revision)


HANDLERS: dict[str, Callable[[_Call], Outcome]] = {
    SEND_KEY: _send,
    "check_edits": _with_build_revision(lambda s, r, br: rflow.start_check(s, r, br)),
    "restore": _plain(edit.open_restore),
    "restore_pick": _restore_pick,
    "restore_cancel": _plain(edit.close_restore),
    "fix_edit": _fix_edit,
    "edit_right": _edit_right,
    "fix_myself": _with_build_revision(rflow.fix_myself),
    "cancel": _plain(lanes.cancel),
    CANCEL_CHANGE_KEY: _plain(criterion_change.cancel_criterion_change),
    "revise": _plain(lanes.revise),
    "confirm_v2": _confirm_v2,
    "rule": _rule,
    "discover": _plain(revision.run_discover),
    "findings_ok": _findings_ok,
    "findings_escalate": _plain(help_.escalate_findings),
    "rev_approach": _plain(revision.start_revision_approach),
    "approach_change": _plain(approach.start_approach_change),
    "switch": _switch,
    "repro_no": _plain(bug.reject_repro),
    "repro_yes": _repro_yes,
    "bug_fix": _bug_fix,
    "own_add": _own_add,
    "own_drop": _plain(owntest.drop_own_test),
    "own_bug": _own_bug,
    "own_change_req": _own_change_req,
    "own_change_test": _plain(owntest.change_my_test),
    "help": _plain(help_.request_help),
    "apply": _with_build_revision(picks.apply_choices),
    "fixit": _fix_it,
    "add_case": _add_case,
    EXPLAIN_KEY: _plain(explain.explain_simply),
    DECIDE_KEY: _plain(explain.help_decide),
    **{key: _lane for key in LANE_KEYS},
}
