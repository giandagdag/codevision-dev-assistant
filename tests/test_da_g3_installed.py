"""Fix G3 step 2, changed by G13 K2 (spec K2, K5): a library the server lacks (Layer A and the
Approach prompt). Plain checks with made-up names. No process is started: the installed list is
handed in."""

from agents import da_build_checks as checks
from agents import da_installed_packages as pk
from agents import da_sandbox_python
from agents.da_approach_agent import ApproachContext, build_prompt, format_policy
from agents.da_approach_checks import PROPOSE
from pydantic_classes.da_build_models import Contract, ContractFile, ContractItem
from tests.da_approach_samples import sample_discovery, sample_record

PATH = "src/agents/excel_to_md.py"
CODE = "from openpyxl import load_workbook\n\n\ndef convert(path):\n    return load_workbook(path)\n"  # noqa: E501


def make_context(policy, **changes):
    item = ContractItem(name="convert", kind="function", args=["path"], summary="converts")
    contract = Contract(files=[ContractFile(path=PATH, items=[item])])
    return checks.LayerAContext([PATH], policy, contract, {"agents"}, **changes)


def installed(monkeypatch, *names):
    found = pk.InstalledList(tuple(pk.Package(n, n, "1") for n in names), 1.0)
    monkeypatch.setattr(pk, "_settings", object())
    monkeypatch.setattr(pk, "installed_packages", lambda settings, force=False: found)


def test_g3_5_a_library_that_is_not_installed_fails_layer_a(seed_rulebook, monkeypatch):
    installed(monkeypatch, "pandas")
    ctx = make_context(seed_rulebook.policy, python_where="CodeVision .venv")

    result = checks.check_layer_a({PATH: CODE}, ctx)

    [problem] = result.problems
    assert problem.code == "A4"
    assert problem.text == (
        "Line 1: 'openpyxl' is not installed on the server (CodeVision .venv); "
        "use the standard library or an installed package."
    )
    # the AI reads it in the next round's failure report
    report = checks.build_failure_report(result, None, [], "", [PATH])
    assert "not installed on the server" in checks.report_for_generator(report)


def test_g3_6_the_same_library_installed_passes(seed_rulebook, monkeypatch):
    installed(monkeypatch, "openpyxl")
    result = checks.check_layer_a({PATH: CODE}, make_context(seed_rulebook.policy))
    assert result.problems == []


def test_a_blocked_library_stays_blocked_not_reported_as_missing(seed_rulebook, monkeypatch):
    installed(monkeypatch, "openpyxl")
    policy = seed_rulebook.policy.model_copy(update={"build_blocked_imports": ["openpyxl"]})
    [problem] = checks.check_layer_a({PATH: CODE}, make_context(policy)).problems
    assert "blocked" in problem.text


def test_g3_7_the_approach_prompt_says_any_installed_package(seed_rulebook):
    text = format_policy(seed_rulebook.policy)

    line = next(line for line in text.splitlines() if line.startswith("- Libraries"))
    assert "any installed package or the standard library is allowed" in line
    assert "subprocess" in line and "openpyxl" not in line  # blocked shown, no long list


def test_the_full_prompt_carries_the_line(seed_rulebook):
    context = ApproachContext(
        charter=seed_rulebook.charter, record=sample_record(), discovery=sample_discovery(),
        policy=seed_rulebook.policy,
    )  # fmt: skip
    assert "any installed package or the standard library is allowed" in build_prompt(
        PROPOSE, context
    )


def test_approved_not_installed_asks_in_import_form(monkeypatch):
    asked = []
    monkeypatch.setattr(
        da_sandbox_python, "missing_libraries",
        lambda python, names: asked.append(names) or {"dash_iconify"},
    )  # fmt: skip

    found = da_sandbox_python.approved_not_installed(None, ["Dash-Iconify", "flask", "flask"])

    # asked as written (the import lookup is case-sensitive), answered in lower case
    assert asked == [["Dash_Iconify", "flask"]] and found == frozenset({"dash_iconify"})
