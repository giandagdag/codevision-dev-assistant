"""H-23 (AF-2): the new Upgrade H screen words hold no raw field or setting names.

The words come from constants, so the scan reads the constants and the lines built from them."""

from agents import da_rule_impact_job as job
from agents.da_admin_labels import raw_names_in
from agents.da_rule_publish import ASK_WITHOUT_REPORT
from callbacks.screen_callbacks.da_admin_page_callbacks import UNDO_ONLY_NEWEST
from layouts import da_admin_draft as draft
from layouts import da_admin_history_tab as history
from tests.test_da_admin_label_scan import CODE_NAMES


def test_h_23_the_new_screen_words_show_no_raw_names():
    lines = [
        draft.CHECK_IMPACT_LABEL,
        draft.EDIT_BAR_DRAFT_TEXT,
        draft.FIND_PATTERN_HINT,
        draft.DRAFT_MARK,
        draft.RUN_REPORT_LABEL,
        draft.DOWNLOAD_LABEL,
        draft.HISTORY_REPORT_LABEL,
        draft.DRAFT_SAVED.format(base=8),
        draft.DISCARDED,
        draft.REPLACE_LABEL,
        draft.publish_label(8),
        *draft.REPORT_WORDS.values(),
        ASK_WITHOUT_REPORT,
        job.WAITING_REASON,
        job.FAILED_LINE,
        job.NOT_CHECKED_TEXT.format(item="Rule UI-3 title"),
        UNDO_ONLY_NEWEST,
        history.OLD_UNDO_TAG,
        history.SUMMARY_LABEL,
    ]

    assert all(lines)
    assert not [line for line in lines if raw_names_in(line, CODE_NAMES)]
