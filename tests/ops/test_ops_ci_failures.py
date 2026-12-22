"""Fix CI-1 part C2: the chief reads CI failure lines without a login."""

import urllib.error

import ci_failures

RUNS = {"workflow_runs": [
    {"id": 1, "event": "push", "head_sha": "abc1234ff", "status": "completed",
     "conclusion": "failure", "created_at": "2026-11-30T03:25:06Z"},
    {"id": 2, "event": "pull_request", "head_sha": "abc1234ff", "status": "completed",
     "conclusion": "success", "created_at": "2026-11-30T03:25:09Z"},
    {"id": 3, "event": "push", "head_sha": "old0000", "status": "completed",
     "conclusion": "failure", "created_at": "2026-11-29T03:25:06Z"},
]}
JOBS = {"jobs": [{"id": 77, "name": "checks", "conclusion": "failure"}]}
NOTES = [
    {"annotation_level": "warning", "title": "", "message": "Node.js 20 is deprecated."},
    {"annotation_level": "failure", "title": "tests/test_x.py::test_y",
     "message": "PermissionError: [Errno 13] Permission denied"},
    {"annotation_level": "failure", "title": "", "message": "Process completed with exit code 1."},
]


def fake(table):
    def fetch(url):
        for key, value in table.items():
            if key in url:
                return value
        raise AssertionError(url)
    return fetch


def test_a_red_run_prints_the_failed_test_and_its_message():
    text = ci_failures.report("b", "o/r", fake(
        {"/actions/runs?": RUNS, "/runs/1/jobs": JOBS, "/check-runs/77/annotations": NOTES}))
    assert "at abc1234" in text
    assert "FAILED tests/test_x.py::test_y: PermissionError" in text
    assert "push run 1: failure" in text and "pull_request run 2: success" in text
    assert "exit code" not in text and "Node.js" not in text
    assert ci_failures.NO_LINES not in text


def test_only_the_newest_commit_counts():
    text = ci_failures.report("b", "o/r", fake(
        {"/actions/runs?": RUNS, "/runs/1/jobs": JOBS, "/check-runs/77/annotations": NOTES}))
    assert "run 3" not in text


def test_a_green_run_says_no_failure_lines():
    green = {"workflow_runs": [dict(RUNS["workflow_runs"][1])]}
    text = ci_failures.report("b", "o/r", fake({"/actions/runs?": green}))
    assert text.endswith(ci_failures.NO_LINES)


def test_a_red_run_without_test_annotations_says_no_failure_lines():
    noise_only = [NOTES[0], NOTES[2]]
    text = ci_failures.report("b", "o/r", fake(
        {"/actions/runs?": RUNS, "/runs/1/jobs": JOBS, "/check-runs/77/annotations": noise_only}))
    assert text.endswith(ci_failures.NO_LINES)


def test_a_time_out_is_named():
    jobs = {"jobs": [{"id": 77, "name": "checks", "conclusion": "timed_out"}]}
    text = ci_failures.report("b", "o/r", fake(
        {"/actions/runs?": RUNS, "/runs/1/jobs": jobs, "/check-runs/77/annotations": []}))
    assert "timed out" in text and ci_failures.NO_LINES not in text


def test_no_runs_and_no_network_never_crash():
    assert ci_failures.NO_LINES in ci_failures.report("b", "o/r", fake({"/actions/runs?": {}}))

    def down(url):
        raise urllib.error.URLError("offline")
    assert "could not reach GitHub" in ci_failures.report("b", "o/r", down)


def test_main_needs_a_branch(capsys):
    assert ci_failures.main([]) == 2
    assert "usage" in capsys.readouterr().out


def test_a_green_run_counts_flaky_tests():
    green = {"workflow_runs": [dict(RUNS["workflow_runs"][1])]}
    notes = [
        {"annotation_level": "warning", "title": "FLAKY", "message": "FLAKY (passed on retry): t1"},
        {"annotation_level": "warning", "title": "FLAKY", "message": "FLAKY (passed on retry): t2"},
        {"annotation_level": "warning", "title": "", "message": "Node.js 20 is deprecated."},
    ]
    text = ci_failures.report("b", "o/r", fake({
        "/actions/runs?": green, "/runs/2/jobs": {"jobs": [{"id": 88, "conclusion": "success"}]},
        "/check-runs/88/annotations": notes}))
    assert "  FLAKY: 2" in text
    assert text.endswith(ci_failures.NO_LINES)


def test_flaky_count_is_zero_on_any_error_and_without_flaky_notes():
    run = RUNS["workflow_runs"][1]
    assert ci_failures.flaky_count(run, "o/r", fake({})) == 0
    clean = fake({"/runs/2/jobs": {"jobs": [{"id": 88}]}, "/check-runs/88/annotations": [NOTES[0]]})
    assert ci_failures.flaky_count(run, "o/r", clean) == 0
    text = ci_failures.report("b", "o/r", fake({"/actions/runs?": {"workflow_runs": [dict(run)]}}))
    assert "FLAKY" not in text
