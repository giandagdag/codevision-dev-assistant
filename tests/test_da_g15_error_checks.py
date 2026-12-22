"""G15 E3: Layer A checks for the error contract (C1 to C3), pure AST, no AI."""

from agents.da_error_contract_checks import find_error_contract_problems
from pydantic_classes.da_build_models import Contract


def _contract(callee_rule="raises ValueError", caller_rule="returns None") -> Contract:
    def item(name, rule):
        return {"name": name, "kind": "function", "summary": "x", "error_contract": rule}

    return Contract.model_validate({"files": [
        {"path": "src/check.py", "items": [item("count_words", callee_rule)]},
        {"path": "src/cli.py", "items": [item("main", caller_rule)]},
    ]})  # fmt: skip


CALLEE = (
    "def count_words(text):\n"
    "    if not text:\n"
    "        raise ValueError('INVALID INPUT')\n"
    "    return len(text.split())\n"
)


def _run(cli: str, callee: str = CALLEE, contract: Contract | None = None):
    texts = {"src/check.py": callee, "src/cli.py": cli}
    return find_error_contract_problems(texts, contract or _contract())


def test_c1_a_call_that_can_raise_is_not_caught():
    cli = "from check import count_words\n\ndef main(t):\n" \
          "    print(count_words(t))\n"  # fmt: skip
    found = _run(cli)
    assert [p.code for p in found] == ["C1"]
    assert found[0].path == "src/cli.py"
    assert found[0].text == (
        "cli.py line 4 calls count_words, which raises ValueError, without catching it."
    )


def test_c1_is_quiet_when_the_error_or_a_parent_class_is_caught():
    for catch in ("ValueError", "Exception", "(KeyError, ValueError)"):
        cli = (
            "def main(t):\n    try:\n        print(count_words(t))\n"
            f"    except {catch}:\n        print('INVALID INPUT')\n"
        )
        assert _run(cli) == [], catch
    bare = "def main(t):\n    try:\n        count_words(t)\n    except:\n        pass\n"
    assert _run(bare) == []
    wrong = (
        "def main(t):\n    try:\n        count_words(t)\n"
        "    except KeyError:\n        pass\n"
    )
    assert [p.code for p in _run(wrong)] == ["C1"]


def test_c2_a_none_test_on_a_callee_that_raises():
    cli = (
        "def main(t):\n    try:\n        n = count_words(t)\n"
        "    except ValueError:\n        return\n    if n is None:\n        print('NONE')\n"
    )
    found = _run(cli)
    assert [p.code for p in found] == ["C2"]
    assert found[0].text.startswith("cli.py line 6 checks for None, but count_words")


def test_c3_a_callee_raises_a_type_not_in_its_contract():
    callee = CALLEE.replace("ValueError", "KeyError")
    found = _run("def main(t):\n    pass\n", callee)
    assert [p.code for p in found] == ["C3"]
    assert found[0].path == "src/check.py"
    assert "raises KeyError, but its contract says raises ValueError" in found[0].text
    # a child of the contract's type is fine, and a raise caught inside the function is fine
    child = CALLEE.replace("ValueError", "UnicodeError")
    assert _run("def main(t):\n    pass\n", child) == []
    guarded = (
        "def count_words(text):\n    try:\n        raise KeyError('x')\n"
        "    except KeyError:\n        raise ValueError('INVALID INPUT')\n"
    )
    assert _run("def main(t):\n    pass\n", guarded) == []


def test_c3_a_returns_contract_that_raises():
    contract = _contract(callee_rule="returns None")
    found = _run("def main(t):\n    pass\n", CALLEE, contract)
    assert [p.code for p in found] == ["C3"]


def test_skipped_with_no_contract_and_for_unreadable_code():
    old = Contract.model_validate({"files": [
        {"path": "src/check.py", "items": [{"name": "f", "kind": "function", "summary": "x"}]},
    ]})  # fmt: skip
    assert _run("print(count_words(1))\n", contract=old) == []
    assert _run("def (:\n") == []
