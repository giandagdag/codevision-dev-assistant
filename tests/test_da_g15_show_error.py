"""Fix G15 R2 and R4 (step 9, G15-7): an Error shows its type, where it was raised, the tail."""

from agents import da_error_text as words
from agents.da_test_report import _row
from agents.da_test_report_pdf import _section_rows
from layouts import da_build_panel as panel
from pydantic_classes.da_build_models import ErrorFrame, FailureItem, TestOutcome, TestRow

FRAMES = [
    ErrorFrame(file="<sandbox>/tests/T7/test_t.py", line=9, code="main()"),
    ErrorFrame(file="<sandbox>/src/word_count_cli.py", line=14, code="count(path)"),
    ErrorFrame(file="<sandbox>/src/word_count_util.py", line=15, code="raise ValueError(x)"),
]
OUTCOME = TestOutcome(
    name="test_t6_ac1", result="error", message="INVALID INPUT", exception_type="ValueError",
    traceback_tail=["  File \"C:/Temp/da_sandbox_x/src/word_count_util.py\", line 15, in count",
                    "ValueError: INVALID INPUT"],
    frames=FRAMES,
)


def _text(component) -> str:
    return str(component.to_plotly_json())


def test_the_words():
    assert words.what_happened("ValueError", "INVALID INPUT") == (
        "ValueError: INVALID INPUT (raised, not printed)")
    assert words.result_word("error", "ValueError") == "Error: ValueError"
    assert words.evidence_sentence("ValueError", FRAMES) == (
        "Test stopped before it could record evidence: ValueError raised in "
        "word_count_util.py line 15, called from word_count_cli.py line 14")
    assert "type not recorded: built before 9 Dec" in words.result_word("error", "")


def test_the_build_tab_what_happened_cell_with_show_details():
    item = FailureItem(
        test_id="T-6", criterion_id="AC-1", expected="x", message="INVALID INPUT", result="error",
        exception_type="ValueError", traceback_tail=OUTCOME.traceback_tail, frames=FRAMES,
    )
    text = _text(panel._what_happened_cell(item))
    assert "ValueError: INVALID INPUT (raised, not printed)" in text
    assert "Show details" in text and "C:/Temp" not in text
    assert "<sandbox>/src/word_count_util.py" in text


def test_a_plain_fail_or_an_old_report_keeps_the_message():
    fail = FailureItem(
        test_id="T-1", criterion_id="", expected="x", message="1 != 2", result="fail"
    )
    old = FailureItem(test_id="T-1", criterion_id="", expected="x", message="boom")
    assert "1 != 2" in _text(panel._what_happened_cell(fail))
    assert "boom" in _text(panel._what_happened_cell(old))


def test_the_tests_tab_result_and_evidence():
    row = TestRow(test_id="T-6", criterion_id="AC-1", description="d", result="error",
                  exception_type="ValueError", frames=FRAMES)
    assert "Error: ValueError" in _text(panel._result_cell(row))
    assert "raised in word_count_util.py line 15, called from word_count_cli.py line 14" in _text(
        panel._evidence_cell(row))
    old = row.model_copy(update={"exception_type": "", "frames": []})
    assert "type not recorded" in _text(panel._result_cell(old))


def test_the_pdf_rows_carry_type_message_and_tail_without_a_server_path():
    row = _row(OUTCOME, None, "")
    lines = [line for line in _section_rows([row]) if isinstance(line, str)]
    joined = "\n".join(lines)
    assert "Error: ValueError" in joined and "Message: INVALID INPUT" in joined
    assert "ValueError: INVALID INPUT" in joined  # the tail
    assert "C:/Temp" not in joined and "<sandbox>" in joined
