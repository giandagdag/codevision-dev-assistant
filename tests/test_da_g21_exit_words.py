"""Fix G21 A1 (G21-1, G21-6): code that exits Python reads 'Could not test', in plain words."""

from agents import da_error_text as words
from agents.da_build_flow import _failed_banner
from agents.da_build_loop import _finish_text, _round_failed_text
from agents.da_load_errors import reason_lines
from agents.da_test_report import _row, build_report
from agents.da_test_report_pdf import _section_rows
from layouts import da_build_panel as panel
from pydantic_classes.da_build_models import (
    ErrorFrame,
    FailureItem,
    LayerAResult,
    LayerBResult,
    LoadError,
    RoundRecord,
    TestOutcome,
    TestRow,
)

SENTENCE = (
    "Code stopped the program (sys.exit or command-line parsing) at "
    "username_validator.py line 43, so this test could not run."
)
FRAMES = [
    ErrorFrame(file="<sandbox>/tests/T7/test_t.py", line=9, code="check('x')"),
    ErrorFrame(file="<sandbox>/src/username_validator.py", line=43, code="sys.exit(1)"),
]
EXIT = TestOutcome(
    name="test_t1_ac1", result="error", message="1", exception_type="SystemExit", frames=FRAMES,
    traceback_tail=["SystemExit: 1"],
)
LOAD = LoadError(
    kind="import", error_type="SystemExit", message="1",
    traceback_tail=[
        '  File "<sandbox>/tests/T7/test_t.py", line 3, in <module>',
        '  File "<sandbox>/src/username_validator.py", line 43, in <module>',
        "SystemExit: 1",
    ],
)
LOAD_SENTENCE = (
    "Code stopped the program (sys.exit or command-line parsing) at "
    "username_validator.py line 43, so the tests could not run."
)


def _text(component) -> str:
    return str(component.to_plotly_json())


def test_the_words_for_an_exit():
    assert words.result_word("error", "SystemExit") == "Could not test"
    assert words.result_word("error", "KeyboardInterrupt") == "Could not test"
    assert words.evidence_sentence("SystemExit", FRAMES) == SENTENCE
    assert "<sandbox>" not in words.evidence_sentence("SystemExit", FRAMES)
    assert words.what_happened("SystemExit", "1") == (
        "Code stopped the program (sys.exit or command-line parsing), so this test could not run."
    )
    no_frames = words.evidence_sentence("SystemExit", [])
    assert no_frames.endswith("parsing), so this test could not run.")


def test_the_tests_tab_says_could_not_test_with_the_sentence():
    row = TestRow(test_id="T-1", criterion_id="AC-1", description="d", result="error",
                  exception_type="SystemExit", frames=FRAMES)
    assert "Could not test" in _text(panel._result_cell(row))
    assert "Error: SystemExit" not in _text(panel._result_cell(row))
    assert SENTENCE in _text(panel._evidence_cell(row))


def test_the_build_tab_cell_uses_the_plain_sentence():
    item = FailureItem(test_id="T-1", criterion_id="AC-1", expected="x", message="1",
                       result="error", exception_type="SystemExit", frames=FRAMES)
    assert "Code stopped the program" in _text(panel._what_happened_cell(item))
    assert "raised, not printed" not in _text(panel._what_happened_cell(item))


def test_the_pdf_says_could_not_test_with_file_and_line():
    lines = _section_rows([_row(EXIT, None, "")])
    flat = "\n".join(str(line) for line in lines)
    assert "Could not test" in flat and SENTENCE in flat
    assert "Error: SystemExit" not in flat and "<sandbox>" not in flat


def test_the_chat_round_line_and_banner_when_every_test_exited():
    layer_b = LayerBResult(tests=[EXIT.model_copy(update={"name": f"test_t{i}_ac1"})
                                  for i in range(1, 8)])
    line = _round_failed_text(1, LayerAResult(), layer_b, 7, ["src/username_validator.py"])
    assert line == (
        "Round 1: 7 of 7 tests could not run: the code stopped the program (sys.exit or "
        "command-line parsing). Fixing only username_validator.py."
    )
    record = RoundRecord(request_id="CVDA-2026-0023", build_number=1, round=1,
                         layer_a=LayerAResult(), layer_b=layer_b)
    assert "could not run: the code stopped the program" in _failed_banner(record, 7, 3)


def test_an_exit_at_import_time_is_named_everywhere():
    layer_b = LayerBResult(load_error=LOAD, tests=[])
    assert reason_lines(layer_b)[0] == LOAD_SENTENCE
    report = build_report({}, [], [], [], {}, "", False, [], [], load_error=LOAD)
    assert report["load_error"]["text"] == LOAD_SENTENCE
    last = RoundRecord(request_id="CVDA-2026-0023", build_number=1, round=1,
                       layer_a=LayerAResult(), layer_b=layer_b)
    text = _finish_text(False, 3, "Not passing", [last], 7)
    assert "still stopped the program (sys.exit or command-line parsing)" in text


def test_other_errors_keep_the_g15_wording():
    frames = [ErrorFrame(file="<sandbox>/src/a.py", line=15, code="raise ValueError(x)")]
    assert words.result_word("error", "ValueError") == "Error: ValueError"
    assert words.what_happened("ValueError", "bad") == "ValueError: bad (raised, not printed)"
    assert words.evidence_sentence("ValueError", frames) == (
        "Test stopped before it could record evidence: ValueError raised in a.py line 15"
    )
    failed = LayerBResult(tests=[TestOutcome(name="test_t1_ac1", result="error",
                                             exception_type="ValueError")])
    assert "1 of 7 tests failed" in _round_failed_text(1, LayerAResult(), failed, 7, ["a.py"])
    plain = LoadError(kind="import", error_type="ImportError", message="boom")
    assert reason_lines(LayerBResult(load_error=plain))[0] == (
        "The test file could not load. ImportError: boom"
    )


def test_the_stop_text_names_an_exit_once():
    text = words.stalled_text(["test_t1_ac1"], EXIT)
    assert text.count("Code stopped the program") == 1
    assert SENTENCE in text
