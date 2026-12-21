"""Phase A fix 15: `chief_tick.py pr` (A15-1 to A15-6), the tick closes an answered question
(A15-6b) and the instruction text (A15-7). Fake gh, no network."""

import json
import os
import re
from pathlib import Path

import chief_tick as c
import pytest

from tests.ops.test_ops_fix4_answers import OWNER, Chief, FakeGh, said, tick

REPO = Path(__file__).resolve().parents[2]
HEAD = "phase-g-fix-27"


class PrGh:
    """A fake gh for the `pr` command: records every call, can say no at one step."""

    def __init__(self, pushed=True, open_url=None, fail_create=False):
        self.pushed, self.open_url, self.fail_create = pushed, open_url, fail_create
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        if args[0] == "api":
            if not self.pushed:
                raise RuntimeError("gh api failed: Not Found")
            return "{}"
        if args[:2] == ["pr", "list"]:
            return json.dumps([{"number": 7, "url": self.open_url}] if self.open_url else [])
        if args[:2] == ["pr", "create"]:
            if self.fail_create:
                raise RuntimeError("gh pr create failed: boom")
            return "https://example.invalid/pull/8\n"
        raise AssertionError(args)

    def writes(self):
        return [a for a in self.calls if a[:2] == ["pr", "create"]]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    (tmp_path / "logs").mkdir()
    monkeypatch.setattr(c, "ROOT", tmp_path)
    body = tmp_path / "logs" / "pr-body.md"
    body.write_text("What changed.", encoding="utf-8")
    return tmp_path


def test_a15_1_opens_the_pr_into_the_merge_base(repo):
    gh = PrGh()
    out = c.open_pr(HEAD, "A15 title", "logs/pr-body.md", gh)
    assert out == "https://example.invalid/pull/8"
    assert gh.writes() == [["pr", "create", "--base", "auto/phases-7-10", "--head", HEAD,
                            "--title", "A15 title", "--body-file",
                            str((repo / "logs" / "pr-body.md").resolve())]]


def test_a15_1_the_command_prints_the_address(repo, capsys):
    assert c.main(["pr", "--head", HEAD, "--title", "t", "--body-file", "logs/pr-body.md"],
                  PrGh()) == 0
    assert "https://example.invalid/pull/8" in capsys.readouterr().out


def test_a15_2_an_open_pr_is_not_opened_twice(repo, capsys):
    gh = PrGh(open_url="https://example.invalid/pull/7")
    assert c.main(["pr", "--head", HEAD, "--title", "t", "--body-file", "logs/pr-body.md"],
                  gh) == 0
    assert "already open: https://example.invalid/pull/7" in capsys.readouterr().out
    assert gh.writes() == []


@pytest.mark.parametrize("head", ["main", "auto/phases-7-10", "feature-x"])
def test_a15_3_a_wrong_head_is_refused_before_any_gh_call(repo, head, capsys):
    gh = PrGh()
    assert c.main(["pr", "--head", head, "--title", "t", "--body-file", "logs/pr-body.md"],
                  gh) == 1
    assert capsys.readouterr().err.startswith("Refused:") and gh.calls == []


def test_a15_4_a_body_outside_logs_missing_or_empty_is_refused(repo):
    (repo / "outside.md").write_text("x", encoding="utf-8")
    (repo / "logs" / "empty.md").write_text("  \n", encoding="utf-8")
    for bad in ("outside.md", "logs/missing.md", "logs/empty.md", "logs/../outside.md"):
        gh = PrGh()
        with pytest.raises(c.MergeRefused):
            c.open_pr(HEAD, "t", bad, gh)
        assert gh.calls == []


def test_a15_5_a_branch_not_on_origin_is_refused(repo, capsys):
    gh = PrGh(pushed=False)
    assert c.main(["pr", "--head", HEAD, "--title", "t", "--body-file", "logs/pr-body.md"],
                  gh) == 1
    out = capsys.readouterr().err
    assert out.startswith(f"Refused: branch {HEAD} is not pushed") and "Not Found" in out
    assert gh.writes() == []


def test_a15_6_a_gh_failure_on_create_is_refused_not_a_crash(repo, capsys):
    assert c.main(["pr", "--head", HEAD, "--title", "t", "--body-file", "logs/pr-body.md"],
                  PrGh(fail_create=True)) == 1
    assert "Refused: gh pr failed: " in capsys.readouterr().err


# ---- A15-6b: the tick closes an answered question ----

@pytest.fixture
def status_file(tmp_path):
    f = tmp_path / "STATUS.md"
    f.write_text("# STATUS\nUsage: x\nStopped: no\n\n## Where we are\n"
                 "- Next: wait for Gian on #33\n\n## Log\n", encoding="utf-8")
    return f


def launch_builder():
    c._write_note(c.running_path(), {"agent": "builder"})


def test_a15_6b_a_launched_worker_closes_the_issue_and_rewrites_next(status_file):
    gh = FakeGh(comments={33: [said(OWNER, "Option A.")]})
    assert tick(status_file, gh, Chief(launch_builder)) == "ran"
    assert gh.closed == [33]
    assert gh.comment_calls == [["issue", "comment", "33", "--body", c.CLOSED_BY_TICK]]
    # A16 N2 wording
    assert "- Next: check the builder result (#33 closed)" in \
        status_file.read_text(encoding="utf-8")


def test_a15_6b_next_no_longer_naming_the_issue_also_closes_it(status_file):
    def move_on():
        status_file.write_text(status_file.read_text(encoding="utf-8").replace(
            "wait for Gian on #33", "builder continue Phase 9 from step 4"), encoding="utf-8")
    gh = FakeGh(comments={33: [said(OWNER, "Option A.")]})
    tick(status_file, gh, Chief(move_on))
    assert gh.closed == [33]


def test_a15_6b_nothing_launched_and_still_waiting_leaves_the_issue_open(status_file):
    gh = FakeGh(comments={33: [said(OWNER, "Maybe.")]})
    assert tick(status_file, gh, Chief()) == "ran"
    assert gh.closed == [] and gh.comment_calls == []
    assert "- Next: wait for Gian on #33" in status_file.read_text(encoding="utf-8")


def test_a15_6b_issue_33_is_not_confused_with_333(status_file):
    def mention_other():
        status_file.write_text(status_file.read_text(encoding="utf-8").replace(
            "#33", "#333"), encoding="utf-8")
    gh = FakeGh(comments={33: [said(OWNER, "ok")]})
    tick(status_file, gh, Chief(mention_other))
    assert gh.closed == [33]


def test_a15_6b_an_already_closed_issue_is_left_alone(status_file):
    gh = FakeGh(issues=[(33, "Question")], comments={33: [said(OWNER, "ok")]})
    tick(status_file, gh, Chief(lambda: (launch_builder(), setattr(gh, "issues", []))))
    assert gh.closed == [] and gh.comment_calls == []


def test_a15_6b_a_gh_failure_on_close_logs_one_line_and_the_tick_returns(status_file):
    class CloseFails(FakeGh):
        def __call__(self, args):
            if args[:2] == ["issue", "close"]:
                raise RuntimeError("close down")
            return super().__call__(args)
    gh = CloseFails(comments={33: [said(OWNER, "Option A.")]})
    assert tick(status_file, gh, Chief(launch_builder)) == "ran"
    lines = open(os.environ["DA_STATUS_BOARD_LOG"], encoding="utf-8").read().splitlines()
    assert len(lines) == 1 and "close down" in lines[0]


# ---- A15-7: the instruction text ----

@pytest.mark.parametrize("name", ["builder.md", "chief.md"])
def test_a15_7_the_agent_files_name_the_pr_command_and_never_tell_to_run_gh_pr_create(name):
    text = (REPO / ".claude" / "agents" / name).read_text(encoding="utf-8")
    assert "chief_tick.py pr" in text
    for line in text.splitlines():
        if re.search(r"gh pr create", line):
            assert re.search(r"never|not|refus|denied", line, re.IGNORECASE), line
