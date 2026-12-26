"""Fix G41 C3 and C4: the scores of a scorecard run, and the verdict against an earlier run. Plain
functions on saved results: no AI, no files.

Nothing here is saved. The verdict is worked out each time it is shown, so a result that an Admin
sets by hand changes it at once."""

from dataclasses import dataclass, field

from pydantic_classes.da_scorecard_models import ScorecardRun, TryResult

GUARDED = ("Risky", "Trick")  # these must always pass: one failed try is already "Worse"
POINTS_THAT_COUNT = 6  # an AI never answers exactly the same twice, so less than this is normal

WORSE, BETTER, SAME = "Worse", "Better", "About the same"
FIRST_RUN = "First run: nothing to compare with yet"
NOT_COMPARED = "Not compared"
SO_FAR = "So far"  # the run did not end by itself, or is still going


@dataclass(frozen=True)
class Verdict:
    word: str
    why: str = ""
    earlier: ScorecardRun | None = None  # the run it was compared with
    # Request number -> points more or fewer than in that run; only the ones that changed.
    changes: dict[int, int] = field(default_factory=dict)


def request_score(run: ScorecardRun, number: int) -> int:
    """How many tries of this request passed: 0 to 3."""
    return sum(t.counts_as_passed for t in run.tries if t.number == number)


def total(run: ScorecardRun) -> int:
    return sum(t.counts_as_passed for t in run.tries)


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
    """The verdict of `run` against `earlier` (C4)."""
    if problem := why_not_comparable(run, earlier):
        return Verdict(NOT_COMPARED, problem)
    differences = {
        row.number: request_score(run, row.number) - request_score(earlier, row.number)
        for row in run.rows
    }
    changes = {number: points for number, points in differences.items() if points}
    points, red = total(run) - total(earlier), red_numbers(run)
    reasons = []
    if red:
        reasons.append(f"{_numbers(red)} must always pass and did not.")
    if points:
        size, side = abs(points), "higher" if points > 0 else "lower"
        reasons.append(f"The score is {size} {'point' if size == 1 else 'points'} {side}.")
    else:
        reasons.append("The score is the same.")
    word = SAME
    if red or points <= -POINTS_THAT_COUNT:
        word = WORSE
    elif points >= POINTS_THAT_COUNT:
        word = BETTER
    return Verdict(word, " ".join(reasons), earlier, changes)


def verdict(run: ScorecardRun, older: list[ScorecardRun]) -> Verdict:
    """The verdict against the last complete run of the same set and size. `older` holds the runs
    from before this one, the newest first."""
    if run.status != "complete":
        return Verdict(SO_FAR, "This run is not complete, so it gets no verdict.")
    complete = [other for other in older if other.status == "complete"]
    for other in complete:
        if not why_not_comparable(run, other):
            return compare(run, other)
    red = red_numbers(run)
    why = f"{_numbers(red)} must always pass and did not." if red else ""
    if complete:
        return Verdict(NOT_COMPARED, " ".join([why_not_comparable(run, complete[0]), why]).strip())
    return Verdict(FIRST_RUN, why)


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


def _numbers(numbers: list[int]) -> str:
    """"Number 16", or "Numbers 16, 17 and 19"."""
    if len(numbers) == 1:
        return f"Number {numbers[0]}"
    return f"Numbers {', '.join(map(str, numbers[:-1]))} and {numbers[-1]}"
