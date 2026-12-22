"""Fix G15 R1 (step 8): the runner records the exception type and the last frames of an error."""

import json
import unittest

from agents import da_sandbox
from agents import da_sandbox_runner as runner
from agents.da_load_errors import clean_result
from pydantic_classes.da_build_models import LayerBResult, TestOutcome


class _Raises(unittest.TestCase):
    __test__ = False  # run on purpose by the tests below

    def test_t6(self):
        raise ValueError("INVALID INPUT")

    def test_t7(self):
        self.assertEqual(1, 2)


def _run(tmp_path) -> dict:
    result = runner.RecordingResult(str(tmp_path))
    unittest.TestLoader().loadTestsFromTestCase(_Raises).run(result)
    return {row["name"]: row for row in result.outcomes}


def test_the_runner_row_has_the_type_and_the_frames(tmp_path):
    rows = _run(tmp_path)

    error = rows["test_t6"]
    assert error["exception_type"] == "ValueError"
    last = error["frames"][-1]
    assert last["code"] == 'raise ValueError("INVALID INPUT")'
    assert last["file"].endswith("test_da_g15_record_error.py") and last["line"] > 0
    assert all(os_unittest not in frame["file"] for frame in error["frames"]
               for os_unittest in ("\\unittest\\", "/unittest/"))
    assert rows["test_t7"]["exception_type"] == "AssertionError"


def test_the_row_loads_and_a_frame_path_comes_out_as_sandbox(tmp_path):
    rows = _run(tmp_path)
    rows["test_t6"]["frames"][-1]["file"] = "C:/Temp/da_sandbox_ab12/src/agents/da_util.py"
    (tmp_path / "results.json").write_text(json.dumps({"tests": list(rows.values())}))

    tests, _ = da_sandbox._read_outcomes(tmp_path / "results.json")
    result = LayerBResult(tests=tests)
    clean_result(result)

    frame = result.tests[0].frames[-1]
    assert frame.file == "<sandbox>/src/agents/da_util.py"
    assert result.tests[0].exception_type == "ValueError"


def test_a_secret_in_a_code_line_is_hidden():
    result = LayerBResult(tests=[TestOutcome.model_validate({
        "name": "t", "result": "error", "exception_type": "KeyError",
        "frames": [{"file": "a.py", "line": 1, "code": 'password = "hunter2-longsecret"'}],
    })])
    clean_result(result)
    assert "hunter2" not in result.tests[0].frames[0].code


def test_an_old_row_with_no_type_still_loads():
    row = TestOutcome.model_validate({"name": "t", "result": "error", "message": "x"})
    assert row.exception_type == "" and row.frames == []
