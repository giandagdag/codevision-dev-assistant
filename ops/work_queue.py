"""The fix queue bar on the Team status board (17 Nov): how much of the agreed fix list is done.

AS400 comparison: a job queue display. Each entry is a fix batch; the bar shows the share of the
whole queue that has ended normally, plus how far the running entry is.

The list lives in `ops/work_queue.json`. Claude chat or Gian edit it; the builder never does (guard
files). Both copies are read: the working folder (where the chat adds new fixes, often before they
are committed) and `origin/auto/phases-7-10` (a newer pushed list). The copy with MORE entries wins,
the working folder on a tie (29 Nov: the board said "12 of 12 done" from the old pushed copy while
the laptop's list had 20 entries and two still to build). Entries are only added, never removed.

An entry is done when its JSON says `"done": true`, or its branch is merged into the merge base
(`merge-base --is-ancestor`), or a merge commit on the merge base names its branch (the branch may
be deleted after the merge). Plain Python, zero tokens, reads only. Any failure means "no bar".
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

Git = Callable[[list[str]], str]
QUEUE_PATH = "ops/work_queue.json"
# Shares of the running entry: spec and plan 10, build 70 (by steps), review 5 per round (max 15).
SHARE_START, SHARE_BUILD, SHARE_PER_REVIEW, SHARE_REVIEW_MAX = 10, 70, 5, 15


@dataclass
class Entry:
    name: str
    branch: str
    size: int
    plan: str = ""
    done: bool = False


@dataclass
class QueueView:
    title: str
    percent: int
    done_count: int
    total_count: int
    now: str = ""  # the running entry, "" when all are done
    now_detail: str = ""
    upcoming: tuple[str, ...] = ()
    now_percent: int = 0  # 29 Nov: the running entry's own bar, for the board's Now row
    now_branch: str = ""

    def row(self, bar: Callable[[int], str], short: bool = False) -> str:
        """`short`: the Now row already shows the running entry's steps, so name it only."""
        detail = f" ({self.now_detail})" if self.now_detail and not short else ""
        tail = f" · now: {self.now}{detail}" if self.now else " · all done"
        return (f"| {self.title} | `{bar(self.percent)}` {self.percent}% · "
                f"{self.done_count} of {self.total_count} done{tail} |")

    def next_row(self) -> str | None:
        return f"| Then | {', '.join(self.upcoming)} |" if self.upcoming else None


def _try(git: Git, args: list[str]) -> str | None:
    try:
        return git(args)
    except Exception:  # noqa: BLE001 - any git failure means "cannot say"
        return None


def load(git: Git, root: Path, base: str) -> tuple[str, list[Entry]] | None:
    try:
        local = _parse((root / QUEUE_PATH).read_text(encoding="utf-8"))
    except OSError:
        local = None
    found = [q for q in (local, _parse(_try(git, ["show", f"origin/{base}:{QUEUE_PATH}"]))) if q]
    # max() keeps the first of equals, so the working folder wins a tie
    return max(found, key=lambda q: len(q[1])) if found else None


def _parse(text: str | None) -> tuple[str, list[Entry]] | None:
    if text is None:
        return None
    try:
        data = json.loads(text)
        entries = [Entry(str(e["name"]), str(e["branch"]), max(1, int(e.get("size", 1))),
                         str(e.get("plan", "")), bool(e.get("done", False)))
                   for e in data["items"]]
        return str(data.get("title", "Fix queue")), entries
    except (ValueError, KeyError, TypeError):
        return None


def _merged(git: Git, entry: Entry, base: str, merge_subjects: str) -> bool:
    if entry.done:
        return True
    for ref in (f"origin/{entry.branch}", entry.branch):
        for target in (f"origin/{base}", base):
            if _try(git, ["merge-base", "--is-ancestor", ref, target]) is not None:
                return True
    return any(line.rstrip().endswith(("/" + entry.branch, " " + entry.branch))
               for line in merge_subjects.splitlines())


def _plan_steps(git: Git, root: Path, entry: Entry) -> int:
    """Steps under '## Steps' in the entry's plan file (branch copy first)."""
    return len(_plan_ids(git, root, entry))


def _plan_ids(git: Git, root: Path, entry: Entry) -> list[str]:
    """The step IDs of the entry's plan file (branch copy first)."""
    if not entry.plan:
        return []
    text = None
    for ref in (f"origin/{entry.branch}", entry.branch):
        text = _try(git, ["show", f"{ref}:{entry.plan}"])
        if text is not None:
            break
    if text is None:
        try:
            text = (root / entry.plan).read_text(encoding="utf-8")
        except OSError:
            return []
    return _plan_step_ids(text)


def _plan_step_ids(text: str) -> list[str]:
    """Step IDs under '## Steps': numbered lines ("1. ...") or table rows ("| 9a | ...", 8 Dec:
    the G13 plan is a table and the board said "planning" all morning)."""
    ids, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.lower().startswith("## steps")
        elif inside and (m := re.match(r"(\d+)\.\s", line)
                         or re.match(r"\|\s*(\d+[a-z]?)\s*\|", line)):
            ids.append(m.group(1).lower())
    return ids


# 8 Dec: "plan review round 2" is not a code review round (the board said "code review round 2 of 3"
# while G13 was still at step 6).
CODE_REVIEW = re.compile(r"\b(?<!plan )review (?:round )?(\d+)\b", re.IGNORECASE)


def _running(git: Git, root: Path, entry: Entry, base: str) -> tuple[Fraction, str]:
    """(share of this entry done, short text). Steps and review rounds from its own commits."""
    # origin/ first: the laptop's local base branch can be stale, and then commits that are
    # already merged (another batch's "C1/C2:" or "review round 1") would be counted here.
    out = None
    for ref in (f"origin/{entry.branch}", entry.branch):
        for target in (f"origin/{base}", base):
            out = _try(git, ["log", f"{target}..{ref}", "--no-merges", "--format=%s", "-300"])
            if out is not None:
                break
        if out is not None:
            break
    if not out:
        return Fraction(0), "not started"
    # 8 Dec: plan commits ("G13 plan: steps 0 to 16") name the plan's steps, not built ones
    out = "\n".join(s for s in out.splitlines() if not re.search(r"\bplan\s*:", s, re.IGNORECASE))
    steps = [int(n) for s in out.splitlines()
             for m in [re.search(r"\bsteps? (\d+)(?: (?:and|to) (\d+))?", s, re.IGNORECASE)] if m
             for n in m.groups() if n]
    # Also "C1/C2: ..." style subjects: each step ID named at the start counts once.
    ids = {i for s in out.splitlines()
           for m in [re.match(r"([A-Z]+\d+[a-z]?(?:/[A-Z]+\d+[a-z]?)*):", s)] if m
           for i in m.group(1).split("/")}
    steps.append(len(ids))
    reviews = [int(m.group(1)) for s in out.splitlines() if (m := CODE_REVIEW.search(s))]
    total = _plan_steps(git, root, entry)
    done = min(max(steps, default=0), total) if total else 0
    ids = _plan_ids(git, root, entry)
    if ids and not all(i.isdigit() for i in ids):  # lettered steps (9a): count rows, not numbers
        named_step = re.compile(r"\bsteps? (\d+[a-z]?)(?: (?:and|to) (\d+[a-z]?))?", re.IGNORECASE)
        named = {i.lower() for s in out.splitlines()
                 for m in [named_step.search(s)] if m for i in m.groups() if i}
        top = max((int(re.match(r"\d+", i).group()) for i in named), default=-1)
        done = sum(1 for i in ids if i in named or int(re.match(r"\d+", i).group()) < top)
    share = Fraction(SHARE_START)
    if total:
        share += Fraction(SHARE_BUILD * done, total)
    review = max(reviews, default=0)
    share += min(SHARE_REVIEW_MAX, SHARE_PER_REVIEW * review)
    share = min(share, Fraction(95))  # 100 only when merged
    parts = [f"step {done} of {total}" if total else "planning"]
    if review:
        parts.append(f"review round {review}")
    return share / 100, ", ".join(parts)


def view(git: Git, root: Path, base: str) -> QueueView | None:
    """The bar, or None when the queue file is missing or broken (the board then skips it)."""
    loaded = load(git, root, base)
    if not loaded:
        return None
    title, entries = loaded
    if not entries:
        return None
    subjects = ""
    for target in (f"origin/{base}", base):
        got = _try(git, ["log", target, "--merges", "--format=%s", "-500"])
        if got is not None:
            subjects = got
            break
    finished = [_merged(git, e, base, subjects) for e in entries]
    total = sum(e.size for e in entries)
    done_size = Fraction(sum(e.size for e, f in zip(entries, finished, strict=True) if f))
    waiting = [e for e, f in zip(entries, finished, strict=True) if not f]
    now, detail, now_percent, now_branch = "", "", 0, ""
    if waiting:
        share, detail = _running(git, root, waiting[0], base)
        done_size += share * waiting[0].size
        now, now_percent, now_branch = waiting[0].name, int(share * 100), waiting[0].branch
    return QueueView(title, int(done_size * 100 / total), sum(finished), len(entries), now,
                     detail, tuple(e.name for e in waiting[1:]), now_percent, now_branch)
