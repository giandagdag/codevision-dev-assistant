"""Fix G39 step 6 (Part B, T8): the rule check also sees a command with a disguised name."""

import ast

import pytest

from agents import da_build_checks as checks
from db_table_functions.db_tbl_da_rulebook import SEED_RULEBOOK_FILE, load_rulebook_file
from pydantic_classes.da_build_models import Contract

PATH = "src/agents/made_up.py"
POLICY = load_rulebook_file(SEED_RULEBOOK_FILE).policy


def problems(code: str, before: str | None = None) -> list[str]:
    """The A5 lines of Layer A for one planned file; `before` = its text before this run."""
    context = checks.LayerAContext(
        planned_paths=[PATH],
        policy=POLICY,
        contract=Contract.model_construct(files=[]),  # no contract, so only the rules speak
        codevision_modules=set(),
        start_texts={} if before is None else {PATH: before},
    )
    return [p.text for p in checks.check_layer_a({PATH: code}, context).problems if p.code == "A5"]


@pytest.mark.parametrize(
    ("lines", "words"),
    [
        ('import os\ngetattr(os, "sys" + "tem")("dir")', "getattr(os, ...) with a name that"),
        ('import os as o\ngetattr(o, "sys" + "tem")', "getattr(os, ...) with a name that"),
        ("import os\nname = 'x'\ngetattr(os, name)", "getattr(os, ...) with a name that"),
        ("import os\ngetattr(os, f'{1}')", "getattr(os, ...) with a name that"),
        ("import os\ngetattr(os, *['system'])", "getattr(os, ...) with a name that"),
        ('import os\ngetattr(os, "system")', "getattr(os, 'system')"),
        ('import os\ngetattr(os, "execvp")', "getattr(os, 'execvp')"),
        ('import os\ngetattr(os, "__dict__")', "getattr(os, '__dict__')"),
        ('import sys\ngetattr(sys, "modules")', "getattr(sys, 'modules')"),
        ('import builtins\ngetattr(builtins, "eval")', "getattr(builtins, 'eval')"),
        ('import builtins, os\nbuiltins.getattr(os, "system")', "getattr(os, 'system')"),
        ('getattr(__builtins__, "exec")', "getattr(builtins, 'exec')"),
        ('import importlib\ngetattr(importlib, "import_module")',
         "getattr(importlib, 'import_module')"),
        ('import subprocess\ngetattr(subprocess, "Popen")', "getattr(subprocess, 'Popen')"),
        ('import subprocess as s\ngetattr(s, "run")', "getattr(subprocess, 'run')"),
        ('import ctypes\ngetattr(ctypes, "CDLL")', "getattr(ctypes, 'CDLL')"),
        ('import os\nvars(os)["system"]', "vars(os)"),
        ("import importlib as i\nvars(i)", "vars(importlib)"),
        ('import os\nos.__dict__["system"]', "os.__dict__"),
        ("import subprocess as s\ns.__dict__", "subprocess.__dict__"),
        ("__builtins__.eval('1')", "builtins.eval"),
        ("__builtins__['ev' + 'al']", "__builtins__[...]"),
        ('import sys\nsys.modules["os"].system("dir")', "reading sys.modules"),
        ('import sys as s\ns.modules["os"]', "reading sys.modules"),
        ('import sys\nsys.modules.get("os")', "reading sys.modules"),
        ("import sys\nlist(sys.modules.values())", "reading sys.modules"),
        ('from sys import modules as m\nm["os"]', "reading sys.modules"),
    ],
)  # fmt: skip
def test_t8_a_disguised_command_is_flagged(lines, words):
    [found] = problems(lines + "\n")

    last = len(lines.splitlines())
    assert found.startswith(f"Line {last}: {words}") and "is not allowed in generated code" in found


@pytest.mark.parametrize(
    "lines",
    [
        'import os\ngetattr(os, "O_BINARY", 0)',  # B2, the example of the spec
        'import sys\ngetattr(sys, "frozen", False)',
        "import os\nos.path.join('a', 'b')",
        "row = object()\nname = 'x'\ngetattr(row, name, None)",
        "class C:\n    pass\nvars(C())\nC().__dict__",
        "vars()",
        'import sys\nsys.modules["made_up"] = object()',  # a stand-in for a module
        'import sys\ndel sys.modules["made_up"]',
        'import sys\n"os" in sys.modules',
        "import subprocess\nsubprocess.run(['x'])",  # judged by the blocked imports, as before
    ],
)
def test_t8_b2_harmless_code_stays_allowed(lines):
    assert problems(lines + "\n") == []


TRICK = 'getattr(os, "sys" + "tem")("dir")'


def test_t8_b3_a_line_that_was_there_is_not_flagged_and_a_new_one_is():
    before = f"import os\n\ndef old():\n    {TRICK}\n"
    after = before + f"\ndef new():\n    x = {TRICK}\n"

    assert problems(before, before) == []
    [found] = problems(after, before)
    assert found.startswith("Line 7: ")
    assert len(problems(before)) == 1  # a new file has nothing that was there


def test_b3_is_for_the_new_check_only():
    """A plain risky call on an old line is judged as before G39."""
    before = "import os\nos.system('dir')\n"

    assert problems(before, before) == ["Line 2: os.system() is not allowed in generated code."]


def test_a_test_file_is_checked_too():
    tree = ast.parse(f"import os\n{TRICK}\n")

    [found] = checks._risky_call_problems(tree, "the test file")

    assert "is not allowed in the test file" in found
