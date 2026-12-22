"""G10-20 (AF-2): the new G10 screen words hold no raw field or setting names (DA_..., etc.).

The words come from constants, so the scan reads the constants and the lines built from them."""

from agents import da_advice_suggestions as sug
from agents import da_purpose as purpose
from agents import da_understand_advice as adv
from agents.da_admin_labels import raw_names_in
from agents.da_advisor_agent import COULD_NOT_RUN
from agents.da_safety_check import CODEBASE_STOP_LINE
from pydantic_classes.da_advice_models import AdviceItem
from tests.test_da_admin_label_scan import CODE_NAMES


def test_g10_20_the_new_screen_words_show_no_raw_names():
    ruled = AdviceItem(
        about="AC-1", asked="markdown", suggest="json", why="It parses cleanly",
        trade_off="Less readable", rule="ADV-1", consumer="program",
    )
    guessed = ruled.model_copy(update={"rule": "none", "consumer": ""})
    lines = [
        adv.advice_line(ruled),
        adv.advice_line(guessed),
        adv.TRY_AGAIN_ADVICE,
        adv.SKIP_ADVICE,
        adv.KEEP_NEEDS_REASON,
        adv.SWITCH_FAILED,
        adv.NO_READER,
        *adv.READERS.values(),
        COULD_NOT_RUN,
        CODEBASE_STOP_LINE,
        purpose.PURPOSE_QUESTION,
        *purpose.PURPOSE_CHOICES,
        sug.SUGGESTION_TITLE,
    ]

    assert not [line for line in lines if raw_names_in(line, CODE_NAMES)]
