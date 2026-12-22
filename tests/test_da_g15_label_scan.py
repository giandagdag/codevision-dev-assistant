"""G15-11 (AF-2): the new G15 screen words hold no raw field or setting names (DA_..., etc.)."""

from agents import da_error_text as words
from agents.da_admin_labels import raw_names_in
from pydantic_classes.da_build_models import ErrorFrame
from tests.test_da_admin_label_scan import CODE_NAMES


def test_g15_11_the_new_words_show_no_raw_names():
    frames = [
        ErrorFrame(file="cli.py", line=14, code="main()"),
        ErrorFrame(file="util.py", line=15, code="x"),
    ]
    lines = [
        words.OLD_ERROR_TEXT,
        words.NOT_AGREED_OLD,
        words.NOT_AGREED_YET,
        words.result_word("Error", "ValueError"),
        words.what_happened("ValueError", "INVALID INPUT"),
        words.evidence_sentence("ValueError", frames),
    ]

    assert all(lines)
    assert not [line for line in lines if raw_names_in(line, CODE_NAMES)]
