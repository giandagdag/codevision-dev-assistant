"""Fix G27 step 3: which round is the best one (G27-4, G27-5, ties, free rows)."""

from types import SimpleNamespace as NS

from agents.da_best_round import better_round, open_must_fix, passed_requirement_tests


def _round(number, passed, total=10, referee_only=False, with_b=True):
    names = [f"T.test_t{n}_ac1_x" for n in range(1, total + 1)]
    tests = [NS(name=name, result="pass" if n < passed else "fail") for n, name in enumerate(names)]
    return NS(
        round=number,
        referee_only=referee_only,
        layer_b=NS(tests=tests) if with_b else None,
    )


def _review(number, must):
    finding = NS(kept=True, severity="must_fix")
    return NS(round=number, findings=[finding] * must)


def test_6_10_6_writes_round_2_and_6_8_10_keeps_round_3():  # G27-4 and G27-5
    assert better_round([_round(1, 6), _round(2, 10), _round(3, 6)], []) == 2
    assert better_round([_round(1, 6), _round(2, 8), _round(3, 10)], []) is None


def test_a_tie_keeps_the_last_round():
    assert better_round([_round(1, 8), _round(2, 10), _round(3, 10)], []) is None


def test_on_equal_tests_fewer_open_must_fix_wins():
    reviews = [_review(1, 0), _review(2, 4)]
    assert better_round([_round(1, 8), _round(2, 8)], reviews) == 1


def test_the_earliest_of_equal_bests_wins():
    assert better_round([_round(1, 10), _round(2, 10), _round(3, 4)], []) == 1


def test_a_free_referee_row_is_not_a_candidate():
    rounds = [_round(1, 10), _round(2, 6, referee_only=True)]
    assert better_round(rounds, []) is None


def test_a_round_without_layer_b_counts_zero_and_only_requirement_tests_count():
    assert passed_requirement_tests(_round(1, 5, with_b=False)) == (0, 0)
    safety = _round(1, 3)
    safety.layer_b.tests.append(NS(name="S.test_s1_ac1_x", result="pass"))
    assert passed_requirement_tests(safety) == (3, 10)  # the safety-net test is not counted


def test_open_must_fix_of_a_round_without_review_is_zero():
    assert open_must_fix(3, [_review(1, 2)]) == 0
