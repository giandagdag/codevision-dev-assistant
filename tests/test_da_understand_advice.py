"""Fix G10 step 7: the advisor in Understand (A6 line, A8, G10-7, G10-11, G10-12)."""

import json
from datetime import UTC, datetime

import pytest

from agents import da_understand_advice as advice
from agents import da_understand_flow as flow
from agents.da_llm_client import LLMClientError, LLMReply
from db_table_functions.db_tbl_da_audit import list_audit_events
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")


class AdviceClient:
    """Answers the advisor prompt (and counts the calls); rule check prompts get no conflicts."""

    model = "fake"

    def __init__(self, items=(), fail=False):
        self.items, self.fail, self.advisor_calls, self.other_calls = list(items), fail, 0, 0

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            self.advisor_calls += 1
            if self.fail:
                raise LLMClientError("down")
            body = {"advice": self.items}
        else:
            self.other_calls += 1
            body = {"conflicts": []}
        return LLMReply(text=json.dumps(body), provider="fake", model="fake")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _checkpoint(settings, outputs="", consumer="program"):
    """The scripted conversation at its checkpoint, then the output text and reader are set."""
    view = da_play.to_checkpoint(settings)
    changes = {"output_consumer": consumer, "expected_behaviour": outputs or "A plain result"}
    with flow._turn(settings.db_path, rid(view), view.revision, datetime.now(UTC)) as turn:
        turn.session.record = turn.session.record.model_copy(update=changes)
    view = flow.get_understand_view(settings, rid(view))
    assert view.input_mode == "choices", view.prompt
    return view


def rid(view):
    return view.request.request_id


def _proceed(settings, view, client):
    return flow.choose_option(
        settings, rid(view), flow.PROCEED_OPTION, view.revision, client=client
    )


def _events(settings, view):
    return [e.event_type for e in list_audit_events(settings.db_path, rid(view))]


def test_g10_7_no_how_word_means_no_advisor_call(settings, monkeypatch):
    # The scripted conversation talks about Excel, so the "no how" case is forced here; the word
    # lists themselves are tested in test_da_advisor_checks.
    monkeypatch.setattr(advice, "how_matches", lambda record: [])
    view = _checkpoint(settings)
    client = AdviceClient()

    done = _proceed(settings, view, client)

    assert client.advisor_calls == 0
    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"


def test_g10_11_ai_advice_blocks_confirm_with_the_constant_line(settings):
    view = _checkpoint(settings, outputs="It writes the report as markdown", consumer="person")
    item = {"about": "SUMMARY", "asked": "markdown", "suggest": "html", "why": "Opens anywhere",
            "trade_off": "Bigger file", "rule": "none"}  # fmt: skip
    client = AdviceClient([item])

    after = _proceed(settings, view, client)

    chat = after.messages[-1].text
    assert (
        "You asked for markdown (SUMMARY). Since a person reads the output, I suggest html: "
        "Opens anywhere. Trade-off: Bigger file. (AI suggestion, no rule)"
    ) in chat
    assert after.request.status != "CONFIRMED_FOR_DISCOVERY"
    assert client.other_calls == 0  # the rule check waits for the advice (order A8)
    assert [a.suggest for a in after.record.advice_items] == ["html"]
    assert "advice_check" in _events(settings, after)


def test_rule_backed_advice_names_the_rule_even_when_the_ai_says_nothing(settings):
    view = _checkpoint(settings, outputs="It writes the report as markdown", consumer="program")

    after = _proceed(settings, view, AdviceClient())

    assert "I suggest json" in after.messages[-1].text
    assert "(Rule ADV-1)" in after.messages[-1].text


def test_the_excel_demo_names_an_input_format_so_no_rule_advice(settings):
    view = _checkpoint(settings, outputs="", consumer="program")  # the script uploads Excel files
    client = AdviceClient()

    done = _proceed(settings, view, client)

    assert client.advisor_calls == 1  # Excel is a "how" word, so the AI is asked
    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"


def test_one_advisor_call_per_round(settings):
    view = _checkpoint(settings, outputs="It writes the report as markdown", consumer="program")
    client = AdviceClient()

    after = _proceed(settings, view, client)
    session_view = flow.get_understand_view(settings, rid(after))

    assert client.advisor_calls == 1
    assert session_view.record.advice_items == after.record.advice_items


def test_g10_12_failure_blocks_until_try_again_or_skip_and_skip_is_audited(settings):
    view = _checkpoint(settings, outputs="It writes the report as markdown", consumer="person")

    after = _proceed(settings, view, AdviceClient(fail=True))

    assert "The design advice check could not run: Try again or Skip" in after.messages[-1].text
    assert advice.TRY_AGAIN_ADVICE in after.choices
    assert advice.SKIP_ADVICE in after.choices
    skipped = flow.choose_option(
        settings, rid(after), advice.SKIP_ADVICE, after.revision, client=AdviceClient()
    )
    assert "advice_skipped" in _events(settings, skipped)
    done = _proceed(settings, skipped, AdviceClient(fail=True))
    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"  # advice never blocks for good


def test_try_again_runs_the_advisor_again(settings):
    view = _checkpoint(settings, outputs="It writes the report as markdown", consumer="person")
    after = _proceed(settings, view, AdviceClient(fail=True))
    client = AdviceClient()

    again = flow.choose_option(
        settings, rid(after), advice.TRY_AGAIN_ADVICE, after.revision, client=client
    )

    assert client.advisor_calls == 1
    assert advice.TRY_AGAIN_ADVICE not in again.choices
    assert again.input_mode == "choices"


def test_old_sessions_and_records_read_without_advice(settings):
    view = _checkpoint(settings)

    assert view.record.advice_items == []
    assert advice.gate_lines(flow._load_session(settings.db_path, rid(view), view.revision)) == []
