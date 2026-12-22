"""Fix G27 S3: which round of a build is the best one (pure, no database).

Better = more requirement tests passed; on a tie, fewer open Must fix. Only rounds from the loop's
own budget count (a referee-only free round is not a candidate). A round that never reached
Layer B counts 0 passed.
"""

from agents.da_test_report import case_id_of
from agents.da_tester_review import must_fix_items


def passed_requirement_tests(round_record) -> tuple[int, int]:
    """(passed, total) of the requirement tests (case IDs starting with T) of one round."""
    if round_record.layer_b is None:
        return 0, 0
    tests = [t for t in round_record.layer_b.tests if case_id_of(t.name).startswith("T")]
    return sum(1 for t in tests if t.result == "pass"), len(tests)


def open_must_fix(round_number: int, reviews) -> int:
    """Open Must fix of the newest review of that round (0 when it had no review)."""
    found = [r for r in reviews if r.round == round_number]
    return len(must_fix_items(found[-1].findings)) if found else 0


def better_round(rounds, reviews) -> int | None:
    """The round to write instead of the last one, or None when the last round is as good as
    the best (a tie keeps the last round; of equal bests the earliest wins)."""
    candidates = [r for r in rounds if not r.referee_only]
    if len(candidates) < 2:
        return None

    def key(r):
        return passed_requirement_tests(r)[0], -open_must_fix(r.round, reviews)

    best = max(candidates, key=key)  # max keeps the first of equal bests
    return best.round if key(best) > key(candidates[-1]) else None
