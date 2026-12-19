"""Fix G27 step 1: a finding is never stricter than the rule it cites (G27-1, G27-2, G27-3)."""

from agents import da_tester_review as review
from tests.da_approach_samples import sample_record
from tests.da_build_play import CREATE, make_approach
from tests.test_da_tester_review import reply

CODE = "def f():\n    raise ValueError('Bad input')\n    return 1\n"


def _run(rules, cites="CV-PY-001", severity="must_fix", capped=None):
    items = [reply(line=2, quote="raise ValueError('Bad input')", cites=cites, severity=severity)]
    return review.split_findings(
        items, {CREATE: CODE}, make_approach(), sample_record(), rules, [CREATE], 2, capped
    )


def _with_rule_severity(rules, severity):
    return [r.model_copy(update={"severity": severity}) if r.rule_id == "CV-PY-001" else r
            for r in rules]


def test_must_fix_on_a_fyi_rule_is_capped_to_fyi(seed_rulebook):
    rules = _with_rule_severity(seed_rulebook.rules, "fyi")
    capped = []
    result = _run(rules, capped=capped)
    assert result[0].severity == "fyi"
    assert capped == [(0, "CV-PY-001", "must_fix", "fyi")]


def test_must_fix_on_a_should_fix_rule_becomes_should_fix(seed_rulebook):
    rules = _with_rule_severity(seed_rulebook.rules, "should_fix")
    assert _run(rules)[0].severity == "should_fix"


def test_a_cite_that_is_not_a_rule_stays_must_fix(seed_rulebook):
    rules = _with_rule_severity(seed_rulebook.rules, "fyi")
    capped = []
    assert _run(rules, cites="DD-1", capped=capped)[0].severity == "must_fix"
    assert capped == []


def test_the_prompt_shows_each_rule_severity_and_the_never_higher_line(seed_rulebook):
    from tests.test_da_tester_review import make_input

    rules = _with_rule_severity(seed_rulebook.rules, "fyi")
    prompt = review.build_review_prompt(make_input(seed_rulebook, rules=rules))
    line = next(x for x in prompt.splitlines() if x.startswith("- CV-PY-001:"))
    assert line.endswith("(severity: fyi)")
    assert "Never give a finding a higher severity than the rule it cites" in prompt


def test_a_fyi_finding_is_never_raised(seed_rulebook):
    assert _run(seed_rulebook.rules, severity="fyi")[0].severity == "fyi"
