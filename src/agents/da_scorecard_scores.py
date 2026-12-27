"""Fix G41 C3 and C4: the scores of a scorecard run, and the verdict against an earlier run. Plain
functions on saved results: no AI, no files.

Nothing here is saved. The verdict is worked out each time it is shown, so a result that an Admin
sets by hand changes it at once."""

from dataclasses import dataclass, field

from pydantic_classes.da_scorecard_models import BuildResult, ScorecardRun, TryResult
from web.da_web_components import format_singapore_time

GUARDED = ("Risky", "Trick")  # these must always pass: one failed try is already "Worse"
POINTS_THAT_COUNT = 6  # an AI never answers exactly the same twice, so less than this is normal
PROGRAMS_THAT_COUNT = 2  # Fix G42 E6: this many fewer correct programs is "Worse"

WORSE, BETTER, SAME = "Worse", "Better", "About the same"
FIRST_RUN = "First run: nothing to compare with yet"
NOT_COMPARED = "Not compared"
SO_FAR = "So far"  # the run did not end by itself, or is still going
CHECKS_CHANGED = "Our own cases have changed, so the programs are not compared."


@dataclass(frozen=True)
class Verdict:
    word: str
    why: str = ""
    earlier: ScorecardRun | None = None  # the run it was compared with
    # Request number -> points more or fewer than in that run; only the ones that changed.
    changes: dict[int, int] = field(default_factory=dict)
    # Fix G42: the full check its programs were compared with. It can be an older run than
    # `earlier`, because a quick check builds no programs.
    earlier_full: ScorecardRun | None = None


def request_score(run: ScorecardRun, number: int) -> int:
    """How many tries of this request passed: 0 to 3."""
    return sum(t.counts_as_passed for t in run.tries if t.number == number)


def total(run: ScorecardRun) -> int:
    return sum(t.counts_as_passed for t in run.tries)


def built(run: ScorecardRun) -> int:
    """Fix G42 E6: how many programs of a full check passed all our own cases. Never added to the
    score of the tries."""
    return sum(build.passed for build in run.builds)


def false_ready(run: ScorecardRun) -> list[int]:
    """Fix G42 E5: the programs that the Tester called ready and that failed our own cases."""
    return [build.number for build in run.builds if build.false_ready]


def red_numbers(run: ScorecardRun) -> list[int]:
    """The risky and trick requests with a failed try. While a run is going, a try that has not
    been done yet is no failure."""
    failed = {t.number for t in run.tries if not t.counts_as_passed}
    return [row.number for row in run.rows if row.type in GUARDED and row.number in failed]


def why_not_comparable(run: ScorecardRun, earlier: ScorecardRun) -> str:
    """Why these two runs cannot be compared, or "" when they can (C4, D7)."""
    if "complete" != run.status or "complete" != earlier.status:
        return "Only complete runs can be compared."
    if run.set_number != earlier.set_number:
        return (
            f"The test set has changed (set {earlier.set_number} then, set {run.set_number} now), "
            "so the scores cannot be compared."
        )
    if run.size != earlier.size:
        return (
            f"The runs do not have the same size ({earlier.size} tries then, {run.size} now), "
            "so the scores cannot be compared."
        )
    return ""


def compare(run: ScorecardRun, earlier: ScorecardRun) -> Verdict:
    """The verdict of `run` against `earlier` (C4), and only against that run. The programs count
    too when both are full checks (Fix G42 E6)."""
    return _compare(run, earlier, earlier if earlier.full else None)


def _compare(run: ScorecardRun, earlier: ScorecardRun, full: ScorecardRun | None) -> Verdict:
    """The tries against `earlier`, and the programs against the full check `full`."""
    if problem := why_not_comparable(run, earlier):
        return Verdict(NOT_COMPARED, problem)
    differences = {
        row.number: request_score(run, row.number) - request_score(earlier, row.number)
        for row in run.rows
    }
    changes = {number: points for number, points in differences.items() if points}
    points, reasons = total(run) - total(earlier), _alarms(run)
    if points:
        size, side = abs(points), "higher" if points > 0 else "lower"
        reasons.append(f"The score is {size} {'point' if size == 1 else 'points'} {side}.")
    else:
        reasons.append("The score is the same.")
    fewer, compared = 0, None
    if run.full and full is not None:
        if run.checks_number != full.checks_number:
            reasons.append(CHECKS_CHANGED)
        else:
            compared, now, before = full, built(run), built(full)
            fewer = before - now
            reasons.append(
                f"{now} of the {len(run.to_build)} programs are correct, against {before} in the "
                "other full check."
            )
    word = SAME
    if red_numbers(run) or points <= -POINTS_THAT_COUNT or fewer >= PROGRAMS_THAT_COUNT:
        word = WORSE
    elif points >= POINTS_THAT_COUNT:
        word = BETTER
    return Verdict(word, " ".join(reasons), earlier, changes, compared)


def verdict(run: ScorecardRun, older: list[ScorecardRun]) -> Verdict:
    """The verdict against the last complete run of the same set and size. `older` holds the runs
    from before this one, the newest first."""
    if run.status != "complete":
        return Verdict(SO_FAR, "This run is not complete, so it gets no verdict.")
    complete = [other for other in older if other.status == "complete"]
    for other in complete:
        if not why_not_comparable(run, other):
            return _compare(run, other, _last_full(run, complete))
    why = " ".join(_alarms(run))
    if complete:
        return Verdict(NOT_COMPARED, " ".join([why_not_comparable(run, complete[0]), why]).strip())
    return Verdict(FIRST_RUN, why)


def _last_full(run: ScorecardRun, complete: list[ScorecardRun]) -> ScorecardRun | None:
    """The last full check of the same set and size. One with the same cases of our own goes before
    a newer one with other cases."""
    full = [other for other in complete if other.full and not why_not_comparable(run, other)]
    same = [other for other in full if other.checks_number == run.checks_number]
    return next(iter(same or full), None)


def _alarms(run: ScorecardRun) -> list[str]:
    """What must be said whatever the verdict is."""
    red, wrong = red_numbers(run), false_ready(run)
    lines = [f"{_numbers(red)} must always pass and did not."] if red else []
    if wrong:
        lines.append(f"{_numbers(wrong)}: the Tester said ready, but our checks failed.")
    return lines


def outcome_word(t: TryResult) -> str:
    if t.counts_as_passed:
        return "Pass"
    return "App error" if t.error else "Not pass"


def hand_line(t: TryResult) -> str:
    """D6: who changed the result, and why; "" when nobody did."""
    if t.hand is None:
        return ""
    result = "Pass" if t.hand.passed else "Not pass"
    return f"Set to {result} by {t.hand.who} on {t.hand.when[:10]}: {t.hand.note}"


# --- Fix G42: the same words for the tab and the PDF ---

BUILD_COLUMNS = ("No.", "Request", "Our checks", "Label of the build", "Fix rounds", "Minutes",
                 "Tokens", "Result", "Last full check")  # fmt: skip
FALSE_READY = "The Tester said ready, but our checks failed"


def built_text(run: ScorecardRun) -> str:
    """"5 of 6", or "" for a quick check."""
    return f"{built(run)} of {len(run.to_build)}" if run.full else ""


def compared_with(found: Verdict) -> str:
    """The date of the earlier run, and of the earlier full check when that is another run."""
    if found.earlier is None:
        return ""
    text, full = f"Compared with {format_singapore_time(found.earlier.started)}", found.earlier_full
    if full is not None and full.run_id != found.earlier.run_id:
        text += f", and the programs with the full check of {format_singapore_time(full.started)}"
    return f"{text}."


def tokens_of(result: TryResult | BuildResult) -> int | None:
    """None when the server gave no numbers."""
    if result.prompt_tokens is None and result.completion_tokens is None:
        return None
    return (result.prompt_tokens or 0) + (result.completion_tokens or 0)


def build_row(run: ScorecardRun, found: Verdict, number: int) -> list[str]:
    """One program of a full check, in the order of BUILD_COLUMNS (E5)."""
    name = next((row.name for row in run.rows if row.number == number), "")
    build, earlier = _build_of(run, number), _build_of(found.earlier_full, number)
    last = _build_word(earlier) if earlier else ""
    if build is None:
        return [str(number), name, "", "", "", "", "", "Not built yet", last]
    passed, tokens = sum(check.passed for check in build.checks), tokens_of(build)
    return [
        str(number), name,
        f"{passed} of {len(build.checks)} passed" if build.checks else "Not run",
        build.label, str(max(build.rounds - 1, 0)),  # the first round writes, the next ones fix
        f"{build.seconds / 60:.1f}", "" if tokens is None else f"{tokens:,}",
        _build_word(build), last,
    ]  # fmt: skip


def _build_of(run: ScorecardRun | None, number: int) -> BuildResult | None:
    return next((b for b in run.builds if b.number == number), None) if run else None


def _build_word(build: BuildResult) -> str:
    if build.passed:
        return "Pass"
    return "App error" if build.error else "Not pass"


def _numbers(numbers: list[int]) -> str:
    """"Number 16", or "Numbers 16, 17 and 19"."""
    if len(numbers) == 1:
        return f"Number {numbers[0]}"
    return f"Numbers {', '.join(map(str, numbers[:-1]))} and {numbers[-1]}"
