"""Fix G10 step 8: Switch and Keep (A6 buttons, G10-4, G10-5)."""

import json

import pytest

from agents import da_understand_advice as advice
from agents import da_understand_flow as flow
from agents.da_llm_client import LLMClientError, LLMReply
from tests.test_da_understand_advice import (
    AdviceClient,
    _checkpoint,
    _events,
    _proceed,
    rid,
)

pytestmark = pytest.mark.usefixtures("published_rulebook")
TEXT = "It writes the report as markdown"


@pytest.fixture
def settings(make_settings):
    return make_settings()


class RewordClient(AdviceClient):
    """Also answers the reword prompt: with a wording, an empty one (fake script), or a failure."""

    def __init__(self, wording="It writes the report as JSON", reword_fails=False):
        super().__init__()
        self.wording, self.reword_fails, self.reword_calls = wording, reword_fails, 0

    def complete(self, prompt, system=None):
        if not prompt.startswith("You are the wording helper"):
            return super().complete(prompt, system)
        self.reword_calls += 1
        if self.reword_fails:
            raise LLMClientError("down")
        return LLMReply(text=json.dumps({"wording": self.wording}), provider="fake", model="fake")


def _advised(settings):
    view = _checkpoint(settings, outputs=TEXT, consumer="program")
    return _proceed(settings, view, RewordClient())  # ADV-1 advice: markdown -> json


def test_g10_2_the_advice_is_a_popup_question_not_chat_buttons(settings):
    # G13 Q3 changes this exact behaviour: Switch and Keep moved from chat buttons to the popup.
    after = _advised(settings)

    assert "Switch to json" not in after.choices and "Keep markdown" not in after.choices
    assert after.open_questions == 1 and after.popup_open


def test_g10_4_switch_rewords_runs_the_rule_check_and_records_av_1(settings):
    after = _advised(settings)
    client = RewordClient()

    done = flow.choose_option(settings, rid(after), "Switch to json", after.revision, client=client)

    assert done.record.expected_behaviour == "It writes the report as JSON"
    assert client.reword_calls == 1
    assert client.other_calls == 1  # the G9 rule check ran again
    assert done.record.advice_notes == ["AV-1: switched markdown to json for SUMMARY (ADV-1)"]
    assert "advice_switched" in _events(settings, done)
    assert "Switch to json" not in done.choices


def test_the_fake_script_has_no_wording_so_plain_code_swaps_the_word(settings):
    after = _advised(settings)

    done = flow.choose_option(
        settings, rid(after), "Switch to json", after.revision, client=RewordClient(wording="")
    )

    assert done.record.expected_behaviour == "It writes the report as json"


def test_a_failed_reword_call_keeps_the_advice_open_and_changes_nothing(settings):
    after = _advised(settings)

    failed = flow.choose_option(
        settings, rid(after), "Switch to json", after.revision,
        client=RewordClient(reword_fails=True),
    )  # fmt: skip

    assert failed.record.expected_behaviour == TEXT
    assert failed.record.advice_notes == []
    line = advice.SWITCH_FAILED.format(suggest="json", about="SUMMARY")
    assert line in [m.text for m in failed.messages]
    assert failed.open_questions == 1  # G13 Q3: still asked in the popup, not as a chat button
    assert "advice_switched" not in _events(settings, failed)


def test_g10_5_keep_needs_ten_characters_then_records_av_1_and_confirm_works(settings):
    after = _advised(settings)

    with pytest.raises(flow.UnderstandError):  # no reason at the button
        flow.choose_option(settings, rid(after), "Keep markdown", after.revision)
    with pytest.raises(flow.UnderstandError):  # 4 characters
        flow.keep_advice(settings, rid(after), "Keep markdown", "okay", after.revision)
    kept = flow.keep_advice(
        settings, rid(after), "Keep markdown", "The wiki needs markdown", after.revision
    )

    assert kept.record.advice_notes == [
        "AV-1: kept markdown for SUMMARY, suggested json (ADV-1), reason: The wiki needs markdown"
    ]
    event = [e for e in _events(settings, kept) if e == "advice_kept"]
    assert event
    assert flow.is_keep_button(settings, rid(kept), "Keep markdown", kept.revision) is False
    done = _proceed(settings, kept, AdviceClient())
    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"  # kept advice is not given again
    assert done.record.advice_notes == kept.record.advice_notes


def test_the_audit_holds_short_labels_never_the_keep_reason(settings):
    from db_table_functions.db_tbl_da_audit import list_audit_events

    after = _advised(settings)
    kept = flow.keep_advice(
        settings, rid(after), "Keep markdown", "The wiki needs markdown", after.revision
    )

    events = [
        e for e in list_audit_events(settings.db_path, rid(kept)) if e.event_type == "advice_kept"
    ]
    text = json.dumps([e.details for e in events])
    assert "wiki" not in text
    assert "markdown" in text
