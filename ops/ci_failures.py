"""Read the failing tests of the latest CI run on a branch, without a login (Fix CI-1, part C2).

The chief and the builders cannot read GitHub CI logs (`gh run view` is refused). Since Fix CI-1
the CI job writes each failed test as a public error annotation (`.github/scripts/ci_annotate.py`).
This script reads those annotations from the public GitHub API, standard library only.

Usage: .venv/Scripts/python ops/ci_failures.py <branch> [--repo owner/name]
AS400 comparison: reading the last batch job's joblog yourself, not phoning the operator.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable

REPO = "giandagdag/codevision-dev-assistant"
API = "https://api.github.com"
NO_LINES = "no failure lines found"
# Annotations every failed job has, which say nothing about the test that failed.
NOISE = ("Process completed with exit code", "Node.js 20 is deprecated", "is deprecated")

Fetch = Callable[[str], object]


def fetch_json(url: str) -> object:
    request = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "devassist-chief"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def latest_runs(branch: str, repo: str, fetch: Fetch) -> list[dict]:
    """All CI runs (push and pull_request) for the newest commit on the branch."""
    data = fetch(f"{API}/repos/{repo}/actions/runs?branch={branch}&per_page=20")
    runs = data.get("workflow_runs", []) if isinstance(data, dict) else []
    if not runs:
        return []
    newest = max(runs, key=lambda r: r.get("created_at", ""))
    return [r for r in runs if r.get("head_sha") == newest.get("head_sha")]


def failure_lines(run: dict, repo: str, fetch: Fetch) -> list[str]:
    jobs = fetch(f"{API}/repos/{repo}/actions/runs/{run['id']}/jobs")
    lines = []
    for job in jobs.get("jobs", []) if isinstance(jobs, dict) else []:
        if job.get("conclusion") not in ("failure", "timed_out", "cancelled"):
            continue
        if job.get("conclusion") == "timed_out":
            lines.append(f"job '{job.get('name')}' hit the CI time limit (timed out)")
        notes = fetch(f"{API}/repos/{repo}/check-runs/{job['id']}/annotations")
        for note in notes if isinstance(notes, list) else []:
            message = (note.get("message") or "").strip()
            if note.get("annotation_level") != "failure" or not message:
                continue
            if any(noise in message for noise in NOISE) and not note.get("title"):
                continue
            title = note.get("title") or ""
            lines.append(f"FAILED {title}: {message}" if title else f"FAILED {message}")
    return lines


def flaky_count(run: dict, repo: str, fetch: Fetch) -> int:
    """Tests that passed only on retry in a green run (Fix G21 B2): annotations titled FLAKY.

    Any error reading the jobs or annotations counts as 0, so a green run never looks red.
    """
    try:
        jobs = fetch(f"{API}/repos/{repo}/actions/runs/{run['id']}/jobs")
        count = 0
        for job in jobs.get("jobs", []) if isinstance(jobs, dict) else []:
            notes = fetch(f"{API}/repos/{repo}/check-runs/{job['id']}/annotations")
            for note in notes if isinstance(notes, list) else []:
                if (note.get("title") or "").strip() == "FLAKY":
                    count += 1
        return count
    except Exception:  # spec: any error = 0
        return 0


def report(branch: str, repo: str = REPO, fetch: Fetch = fetch_json) -> str:
    try:
        runs = latest_runs(branch, repo, fetch)
    except (urllib.error.URLError, OSError, ValueError) as error:
        return f"could not reach GitHub ({error}); {NO_LINES}"
    if not runs:
        return f"no CI runs found for {branch}; {NO_LINES}"
    out = [f"CI on {branch} at {runs[0].get('head_sha', '')[:7]}:"]
    found = False
    for run in sorted(runs, key=lambda r: r.get("event", "")):
        state = run.get("conclusion") or run.get("status")
        out.append(f"- {run.get('event')} run {run.get('id')}: {state}")
        if run.get("conclusion") in ("failure", "timed_out"):
            try:
                lines = failure_lines(run, repo, fetch)
            except (urllib.error.URLError, OSError, ValueError) as error:
                lines = [f"could not read the annotations ({error})"]
            found = found or any(line.startswith("FAILED") or "timed out" in line for line in lines)
            out.extend(f"  {line}" for line in lines)
        elif run.get("conclusion") == "success":
            flaky = flaky_count(run, repo, fetch)
            if flaky:
                out.append(f"  FLAKY: {flaky}")
    if not found:
        out.append(NO_LINES)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    repo = REPO
    if "--repo" in args:
        i = args.index("--repo")
        repo = args[i + 1] if i + 1 < len(args) else REPO
        del args[i:i + 2]
    if not args:
        print("usage: python ops/ci_failures.py <branch> [--repo owner/name]")
        return 2
    print(report(args[0], repo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
