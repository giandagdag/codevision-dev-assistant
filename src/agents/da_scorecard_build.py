"""Fix G42 Part E: one of the 6 requests of the full check, from the first message to a tested
program.

It calls the same flow functions as the screen: Understand, Discover, the safety net of a bug fix,
Approach, the folder check, the build with the Tester, and the write into a pretend folder. Then our
own cases judge the program. The AI never sees those cases.

AS400 picture: a test job that compiles a program into a work library and calls it with a fixed set
of parameters. Nothing reaches a production library."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace

from agents import da_approach_flow as approach
from agents import da_build_flow as build
from agents import da_build_loop as loop
from agents import da_safety_net_flow as net_flow
from agents import da_workspace_flow as workspace
from agents.da_build_agent import get_build_client
from agents.da_build_runner import free_scorecard_slot, take_scorecard_slot
from agents.da_discover_flow import confirm_discovery, start_discovery
from agents.da_enhance_flow import get_enhance_view
from agents.da_sandbox import START_FAILED
from agents.da_scorecard_checks import ChecksNotRun, checks_for, run_checks
from agents.da_scorecard_person import AGREED, CheckFailed, RunStopped, Talk
from agents.da_scorecard_set import SAMPLE_CODE, sample_index
from agents.da_scorecard_space import Space
from agents.da_scorecard_try import ENDS, agree, in_own_database, requirement_text
from agents.da_tester_flow import get_build_view
from configs.da_config import Settings
from db_table_functions.db_tbl_da_approach import ApproachError
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_rulebook import get_active_version
from db_table_functions.db_tbl_da_understand import get_session
from pydantic_classes.da_build_models import LABEL_READY, LABEL_UNABLE, LABEL_WITH_WARNINGS
from pydantic_classes.da_models import STATUS_READY_TO_BUILD
from pydantic_classes.da_rulebook_models import Rulebook
from pydantic_classes.da_scorecard_models import BuildResult, ScorecardRequest
from web.da_fake_browser_folder import FakeBrowserFolder

LOOK_AGAIN_SECONDS = 2
TRIES = 2  # a plan, an answer or a test plan that failed is tried once more
MANY_FILES_REASON = "The request needs these files. Made-up reason of the scorecard."
AI_NOT_REACHED = "The AI could not be reached."
# How the build loop says that it is not the fault of the AI's code: the sandbox did not start, or
# the app itself had an error.
APP_FAULTS = (START_FAILED, "An unexpected error stopped the build", "The build could not start")


class _NotPassed(Exception):
    """The request did not become a program, because of what the AI gave."""


def run_build_try(
    space: Space,
    settings: Settings,
    rulebook: Rulebook,
    item: ScorecardRequest,
    stop: Callable[[], bool] = lambda: False,
    waiting: Callable[[bool], None] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> BuildResult:
    """Build one of the 6 and test it. The caller has set `space` with in_space. `waiting` is called
    with True at each look for a free slot and with False when there is one: it is also the sign of
    life. RunStopped is the only error that comes out."""
    live = get_active_version(settings.db_path)
    policy = (live.rulebook if live else rulebook).policy  # the limit is the server's own
    job = _Build(space, rulebook, item, stop, policy.build_max_parallel)
    job.waiting = waiting or (lambda _on: space.beat())
    job.clock, job.sleep = clock, sleep
    fields = in_own_database(space, settings, rulebook, item, job.run, clock)
    fields["seconds"] = round(fields["seconds"] - job.waited, 1)
    return BuildResult(**(job.made | fields))


class _Build:
    """The steps of one build. `made` is filled on the way, so it is kept when an error ends it."""

    def __init__(self, space, rulebook, item, stop, limit: int):
        self.space, self.rulebook, self.stop, self.limit = space, rulebook, stop, limit
        # The fixed file, function, input and output go into the last box of the form.
        form = [*item.form[:-1], "\n".join(item.contract)]
        self.item: ScorecardRequest = item.model_copy(update={"form": form})
        self.made: dict = {}
        self.waited = 0.0
        self.waiting: Callable[[bool], None]
        self.clock: Callable[[], float]
        self.sleep: Callable[[float], None]
        self.settings: Settings
        self.request_id = ""

    def run(self, settings: Settings, talk: Talk) -> dict:
        self.settings = replace(settings, sandbox_source_dir=SAMPLE_CODE)
        try:
            self._agree(talk)
            self._discover()
            if self.item.flow != "new":
                self._safety_net()
            self._plan()
            folder = self._check_folder()
            with self._slot():
                self._build(folder)
                return self._judge(folder)
        except _NotPassed as error:
            return {"passed": False, "reason": str(error)}
        except ChecksNotRun as error:
            raise CheckFailed(f"Our own checks could not run. {error}") from error

    # --- up to the plan ---

    def _agree(self, talk: Talk) -> None:
        self.request_id = agree(self.settings, self.item, self.stop, talk)
        record = get_session(self.settings.db_path, self.request_id).record
        self.made["requirement"] = requirement_text(record)
        if talk.end != AGREED:
            raise _NotPassed(f"There was nothing to build. {ENDS[talk.end]}")

    def _discover(self) -> None:
        self._look_at_stop()
        view = start_discovery(self.settings, self.request_id, 0, index=sample_index())
        confirm_discovery(self.settings, self.request_id, view.revision)

    def _safety_net(self) -> None:
        self._look_at_stop()
        revision = get_enhance_view(self.settings, self.request_id).revision
        with self._slot():
            view = net_flow.run_safety_net(self.settings, self.request_id, revision)
        if view.step != "s_review":
            events = list_audit_events(self.settings.db_path, self.request_id)
            kinds = [e.details.get("kind") for e in events if e.event_type == "safety_net_unable"]
            if kinds and kinds[-1] in ("unreachable", "no_sandbox"):
                raise CheckFailed("The safety net could not be made: the AI or the sandbox failed.")
            raise _NotPassed("The AI gave no usable safety net.")
        net_flow.accept_safety_net(self.settings, self.request_id, view.revision)

    def _plan(self) -> None:
        """Approach, as a developer who presses the first option of each design choice, accepts the
        plan and the test plan, and gives a fixed reason for many files."""
        settings, request_id = self.settings, self.request_id
        view = self._again(lambda _v: approach.start_approach(settings, request_id, 0), "start")
        while view.step == "choices":
            view = self._again(
                lambda v: approach.choose_design_option(
                    settings, request_id, v.buttons[0][1], v.revision
                )
            )
        if view.step == "review":
            view = self._again(
                lambda v: approach.accept_approach(settings, request_id, v.revision)
            )
        if view.step == "limit_reason":
            view = self._again(
                lambda v: approach.submit_text(
                    settings, request_id, MANY_FILES_REASON, v.revision
                )
            )
        if view.step == "tests_pending":
            self._look_at_stop()
            view = approach.write_test_plan_again(settings, request_id, view.revision)
        if view.step == "tests":
            view = approach.accept_test_plan(settings, request_id, view.revision)
        if view.request.status != STATUS_READY_TO_BUILD:
            self._ai_was_reached()
            raise _NotPassed("The AI gave no usable plan or test plan.")

    def _again(self, action, failed_step: str = ""):
        """Do one action of Approach, and once more when it was refused or stayed at that step."""
        problem = "The AI gave no usable plan."
        for _ in range(TRIES):
            self._look_at_stop()
            try:
                view = action(approach.get_approach_view(self.settings, self.request_id))
            except ApproachError as error:
                problem = f"The plan could not be made. {error}"
                continue
            if view.step != failed_step:
                return view
        self._ai_was_reached()
        raise _NotPassed(problem)

    # --- the folder, the build and our own checks ---

    def _check_folder(self) -> FakeBrowserFolder:
        """The folder check of the Build tab, on a pretend copy of the sample code."""
        settings, request_id = self.settings, self.request_id
        view = workspace.get_workspace_view(settings, request_id)
        files = {
            path.relative_to(SAMPLE_CODE).as_posix(): path.read_text(encoding="utf-8")
            for path in SAMPLE_CODE.rglob("*.py")
        }
        folders = {*view.markers, *self.rulebook.policy.allowed_folders}
        folder = FakeBrowserFolder(files=files, folders=folders)
        facts = self._facts(folder, view)
        judged = workspace.judge_facts(settings, request_id, facts, view.revision)
        if judged.job is None:
            blocker = judged.view.check.blockers[0]
            raise _NotPassed(f"The plan does not fit the folder. {blocker.text}")
        report = folder.run_job(judged.job)
        workspace.save_check(settings, request_id, facts, report, view.revision)
        return folder

    def _facts(self, folder: FakeBrowserFolder, view):
        return folder.facts(view.planned_paths, view.markers, self.request_id, view.max_file_kb)

    def _build(self, folder: FakeBrowserFolder) -> None:
        """The build loop in this thread, then the write into the pretend folder."""
        self._look_at_stop()
        settings, request_id = self.settings, self.request_id
        facts = self._facts(folder, workspace.get_workspace_view(settings, request_id))
        revision = build.get_revision(settings, request_id)
        build.start_build(settings, request_id, revision, facts=facts)
        outcome = loop.run_build(settings, request_id, client_factory=self._client)
        self._look_at_stop()  # the loop turns a Stop into "cancelled"
        shown = get_build_view(settings, request_id)
        self.made["rounds"] = shown.run.rounds_used if shown.run else 0
        if outcome == "unable":
            self.made["label"] = LABEL_UNABLE
            raise _NotPassed(f"There is no program. {shown.state.message}")
        if outcome != "done":
            self._ai_was_reached()
            message = shown.state.message
            if message.startswith(APP_FAULTS):
                raise CheckFailed(message)
            raise _NotPassed(f"The build did not end. {message}")
        self.made["label"] = shown.label
        # Not the status: that is the same when the Tester's review could not be used.
        self.made["ready"] = shown.label in (LABEL_READY, LABEL_WITH_WARNINGS)
        revision = build.get_revision(settings, request_id)
        report = folder.run_job(build.prepare_write(settings, request_id, revision))
        build.save_write(settings, request_id, report, revision)

    def _client(self, settings: Settings, role: str, **named):
        """The loop asks for a client before each AI task. That is where it can see Stop."""
        if self.stop():
            raise loop._Cancelled
        return get_build_client(settings, role, **named)

    def _judge(self, folder: FakeBrowserFolder) -> dict:
        """E5: it passes when all our checks pass, whatever the label of the build is."""
        checks = run_checks(
            self.settings, self.rulebook.policy, checks_for(self.item.number), folder.files
        )
        self.made["checks"] = checks
        failed = [check.name for check in checks if not check.passed]
        if not failed:
            return {"passed": True, "reason": f"All {len(checks)} of our checks passed."}
        reason = f"{len(failed)} of our {len(checks)} checks failed: {'; '.join(failed)}."
        return {"passed": False, "reason": reason}

    # --- Stop, the slot, and the AI that does not answer ---

    def _look_at_stop(self) -> None:
        if self.stop():
            raise RunStopped

    def _ai_was_reached(self) -> None:
        """A step that failed because the last call got no answer says nothing about the model."""
        if self.space.failed_in_a_row:
            raise CheckFailed(AI_NOT_REACHED)

    @contextmanager
    def _slot(self) -> Iterator[None]:
        """E7: one of the slots of the builds, only when no developer waits for one. The wait does
        not count in the minutes of the build."""
        began = None
        while not take_scorecard_slot(self.limit):
            began = self.clock() if began is None else began
            self._look_at_stop()
            self.waiting(True)
            self.sleep(LOOK_AGAIN_SECONDS)
        try:
            if began is not None:
                self.waited += self.clock() - began
                self.waiting(False)
            yield
        finally:
            free_scorecard_slot()
