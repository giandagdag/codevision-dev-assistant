"""Fix queue bar on the Team status board (17 Nov). No real git: a scripted fake."""

import json

import status_board as sb
import work_queue as wq

BASE = "auto/phases-7-10"
QUEUE = {
    "title": "Fix queue",
    "items": [
        {"name": "Batch B1", "branch": "auto/phase-b1-fixes", "size": 10, "done": True},
        {"name": "Batch C", "branch": "phase-c-fixes", "size": 10, "plan": "specs/c-plan.md"},
        {"name": "Fix D1", "branch": "phase-d1-test-report", "size": 20},
    ],
}
PLAN = "# Plan\n\n## Steps\n\n1. one\n2. two\n3. three\n4. four\n\n## Risks\n1. not a step\n"


class FakeGit:
    def __init__(self, queue=QUEUE, ancestors=(), merges="", logs=None, plan=PLAN):
        self.queue, self.ancestors, self.merges = queue, set(ancestors), merges
        self.logs, self.plan = logs or {}, plan

    def __call__(self, args):
        if args[0] == "show" and args[1] == f"origin/{BASE}:ops/work_queue.json":
            if self.queue is None:
                raise RuntimeError("no file")
            return json.dumps(self.queue) if isinstance(self.queue, dict) else self.queue
        if args[0] == "show" and args[1].endswith(":specs/c-plan.md"):
            return self.plan
        if args[:2] == ["merge-base", "--is-ancestor"] and args[2] in self.ancestors:
            return ""
        if args[0] == "log" and "--merges" in args:
            return self.merges
        if args[0] == "log" and args[1] in self.logs:
            assert "--no-merges" in args
            return self.logs[args[1]]
        raise RuntimeError("not scripted")


def test_done_flag_counts_and_running_entry_shows_steps(tmp_path):
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes":
                        "C3: step 2 done\nFix batch C: steps 1 and 2\nreview round 1 fixes\n"})
    v = wq.view(git, tmp_path, BASE)
    # B1 10 done; C: 10 + 70*2/4 + 5 = 50% of 10 = 5 -> 15 of 40 = 37%
    assert v.percent == 37
    assert (v.done_count, v.total_count, v.now) == (1, 3, "Batch C")
    assert v.now_detail == "step 2 of 4, review round 1"
    assert v.upcoming == ("Fix D1",)


def test_branch_merged_by_ancestor_or_by_merge_subject(tmp_path):
    git = FakeGit(ancestors={"origin/phase-c-fixes"},
                  merges="Merge pull request #90 from giandagdag/phase-d1-test-report\n")
    v = wq.view(git, tmp_path, BASE)
    assert v.percent == 100 and v.done_count == 3 and v.now == ""


def test_step_ids_at_the_start_of_subjects_count_once(tmp_path):
    subjects = "C3: three\nC1/C2: one and two\nC3: again\n"
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": subjects})
    assert wq.view(git, tmp_path, BASE).now_detail == "step 3 of 4"


def test_running_entry_never_reaches_100_before_merge(tmp_path):
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": "step 4\nreview round 3\n"})
    v = wq.view(git, tmp_path, BASE)
    assert v.percent == int((10 + 9.5) * 100 / 40)


def test_missing_or_broken_file_means_no_bar(tmp_path):
    assert wq.view(FakeGit(queue=None), tmp_path, BASE) is None
    assert wq.view(FakeGit(queue="{not json"), tmp_path, BASE) is None


def test_local_file_used_when_origin_has_none(tmp_path):
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "work_queue.json").write_text(json.dumps(QUEUE), encoding="utf-8")
    assert wq.view(FakeGit(queue=None), tmp_path, BASE).total_count == 3


def test_row_text():
    v = wq.QueueView("Fix queue", 37, 1, 3, "Batch C", "step 2 of 4", ("Fix D1",))
    expected = "| Fix queue | `▓▓▓░░░░░░░` 37% · 1 of 3 done · now: Batch C (step 2 of 4) |"
    assert v.row(sb.bar) == expected
    assert v.next_row() == "| Then | Fix D1 |"


def test_board_body_shows_the_queue_rows():
    i = sb.Inputs(result="idle", now=1_800_000_000.0,
                  queue=wq.QueueView("Fix queue", 37, 1, 3, "Batch C", "", ("Fix D1",)))
    body = sb.build_body(i)
    assert "| Fix queue | `▓▓▓░░░░░░░` 37% · 1 of 3 done · now: Batch C |" in body
    assert "| Then | Fix D1 |" in body


def test_board_body_without_queue_is_unchanged():
    body = sb.build_body(sb.Inputs(result="idle", now=1_800_000_000.0))
    assert "Fix queue" not in body


def test_origin_base_is_used_before_a_stale_local_base(tmp_path):
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": "C step 1\n",
                        f"{BASE}..phase-c-fixes": "C1/C2/C3/C4: old batch\nreview round 3\n"})
    assert wq.view(git, tmp_path, BASE).now_detail == "step 1 of 4"


# ---- 29 Nov: the laptop's list wins over an older pushed copy --------------------------------


def _local(tmp_path, queue):
    (tmp_path / "ops").mkdir(exist_ok=True)
    (tmp_path / "ops" / "work_queue.json").write_text(json.dumps(queue), encoding="utf-8")


def test_the_longer_local_list_wins_over_the_pushed_copy(tmp_path):
    longer = {**QUEUE, "items": [*QUEUE["items"], {"name": "Fix G11", "branch": "g11", "size": 5}]}
    _local(tmp_path, longer)
    v = wq.view(FakeGit(), tmp_path, BASE)  # origin has only the 3 entries of QUEUE
    assert v.total_count == 4
    assert v.upcoming == ("Fix D1", "Fix G11")


def test_a_longer_pushed_copy_still_wins(tmp_path):
    _local(tmp_path, {**QUEUE, "items": QUEUE["items"][:2]})
    assert wq.view(FakeGit(), tmp_path, BASE).total_count == 3


def test_on_a_tie_the_local_list_is_used(tmp_path):
    local = json.loads(json.dumps(QUEUE))
    local["items"][1]["done"] = True  # the chat marked Batch C done on the laptop only
    _local(tmp_path, local)
    assert wq.view(FakeGit(), tmp_path, BASE).done_count == 2


def test_the_running_entry_carries_its_own_percent_and_branch(tmp_path):
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": "Batch C step 2\nreview round 1\n"})
    v = wq.view(git, tmp_path, BASE)
    assert (v.now_percent, v.now_branch) == (50, "phase-c-fixes")  # 10 + 70*2/4 + 5


def test_the_short_row_names_the_running_entry_without_its_steps(tmp_path):
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": "Batch C step 2\n"})
    v = wq.view(git, tmp_path, BASE)
    assert "now: Batch C (step 2 of 4)" in v.row(sb.bar)
    assert v.row(sb.bar, short=True).endswith("· now: Batch C |")


# --- 8 Dec (Phase A fix 12): a table plan with lettered steps, and "plan review" commits ---
TABLE_PLAN = (
    "# Plan\n\n## Steps\n\n"
    "| # | Step | Touch | Proof |\n|---|---|---|---|\n"
    "| 0 | phase | a | b |\n| 1 | baseline | a | b |\n| 2 | pins | a | b |\n"
    "| 9a | popup | a | b |\n"
    "| 9b | help | a | b |\n| 10 | advice | a | b |\n\n"
    "## Notes\n| 1 | not a step | x | y |\n"
)
G13_LOG = (
    "G13 step 2: pinned tests\nG13 step 0 and 1: baseline\n"
    "G13 plan: round 2 real file names, plan review 0 Must fix\n"
    "G13 plan: steps 0 to 16 (plan review round 2 still open)\nG13: add spec\n"
)


def test_a_table_plan_with_lettered_steps_is_counted(tmp_path):
    assert wq._plan_step_ids(TABLE_PLAN) == ["0", "1", "2", "9a", "9b", "10"]


def test_plan_review_commits_are_not_code_review_rounds(tmp_path):
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": G13_LOG}, plan=TABLE_PLAN)
    v = wq.view(git, tmp_path, BASE)
    assert v.now_detail.startswith("step 3 of 6")
    assert "review" not in v.now_detail


def test_a_lettered_step_counts_only_itself(tmp_path):
    log = G13_LOG + "G13 step 9a: popup\n"
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": log}, plan=TABLE_PLAN)
    assert wq.view(git, tmp_path, BASE).now_detail.startswith("step 4 of 6")


def test_a_real_code_review_round_still_counts(tmp_path):
    log = G13_LOG + "G13 code review round 1: 2 Must fix fixed\n"
    git = FakeGit(logs={f"origin/{BASE}..origin/phase-c-fixes": log}, plan=TABLE_PLAN)
    assert wq.view(git, tmp_path, BASE).now_detail.endswith("review round 1")


def test_the_board_now_row_ignores_plan_review_commits():
    assert wq.CODE_REVIEW.search("G13 plan: plan review round 2 still open") is None
    assert wq.CODE_REVIEW.search("G12 review round 2: same Given").group(1) == "2"
