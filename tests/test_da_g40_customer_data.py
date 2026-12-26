"""Fix G40 Part C: an NRIC, FIN, card or account number in typed text is refused (C1 to C7, C9).

Every number here is made up: the NRICs all use 1234567, the cards are the public test numbers of
the card companies.
"""

import logging
import time
from types import SimpleNamespace

import pytest

from agents import da_approach_checks as approach_checks
from agents import da_discover_checks as discover_checks
from agents import da_enhance_flow as enhance
from agents import da_evidence_helper
from agents import da_refine_bug as bug
from agents import da_refine_edit as edit
from agents import da_refine_lanes as lanes
from agents import da_refine_owntest as own
from agents import da_refine_rules as refine_rules
from agents import da_safety_net_flow as net_flow
from agents import da_understand_answers as answers
from agents import da_understand_flow as flow
from agents.da_customer_data import (
    ACCOUNT_KIND,
    CARD_KIND,
    EXAMPLES,
    NRIC_KIND,
    find_customer_data,
)
from agents.da_understand_checks import developer_message_problem
from agents.da_understand_rules import ASK_EXCEPTION_PREFIX, NOT_NEEDED_PREFIX
from tests import test_da_understand_flow as understand_tests
from tests.da_play import ANSWERS, start, to_checkpoint, to_decision
from tests.da_refine_play import lane_reply, rev
from tests.da_stub_client import StubClient, stub_reply
from tests.test_da_advice_buttons import _advised
from tests.test_da_b1_conflict import conflicting  # noqa: F401  (a fixture)
from tests.test_da_refine_bug import Reproducer
from tests.test_da_refine_edit import not_passing, written_request
from tests.test_da_rule_exceptions import _at_conflict
from tests.test_da_understand_edit_assumption import checkpoint_with_two_assumptions
from tests.test_da_understand_gaps import _refused

NUMBERS = {
    "an NRIC or FIN": "S1234567D",
    "a card number": "4111 1111 1111 1111",
    "an account number": "account 602-418-7735",
}
KINDS = pytest.mark.parametrize(("kind", "number"), NUMBERS.items())


@pytest.fixture
def settings(make_settings, published_rulebook):
    return make_settings()


def _saved_bytes(settings) -> bytes:
    """Everything in the database, the audit trail included (and what is still in its journal)."""
    folder = settings.db_path.parent
    return b"".join(p.read_bytes() for p in folder.glob(settings.db_path.name + "*"))


def _nowhere(settings, caplog, number: str) -> None:
    assert number.encode() not in _saved_bytes(settings)
    assert number not in caplog.text


# --- the finder (C1 to C5) ---


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Customer S1234567D cannot log in", NRIC_KIND),
        ("NRIC: s1234567d.", NRIC_KIND),
        ("T1234567J, F1234567N or G1234567X", NRIC_KIND),
        ("Only (F1234567N) fails", NRIC_KIND),
        ("Only G1234567X/2 fails", NRIC_KIND),
        ("FIN M1234567Q is refused", NRIC_KIND),
        ("The first S1234567A passes, the second S1234567D fails", NRIC_KIND),
        ("Pay with 4111111111111111", CARD_KIND),
        ("Pay with 4111-1111-1111-1111.", CARD_KIND),
        ("Pay with 4111 1111 1111 1111, please", CARD_KIND),
        ("The card 5555 5555 5555 4444 is refused", CARD_KIND),
        ("The card 3782 822463 10005 is refused", CARD_KIND),
        ("An old card with 13 digits: 4222222222222", CARD_KIND),
        ("Test 2 4111 1111 1111 1111 12/26 123", CARD_KIND),
        ("Account 4111 1111 1111 1111 is refused", CARD_KIND),
        ("Account 602418773 is not found", ACCOUNT_KIND),
        ("the acct no: 602-418-773-5", ACCOUNT_KIND),
        ("A/C 6024187735 has no name", ACCOUNT_KIND),
        ("acc. 60241877351234", ACCOUNT_KIND),
        ("the account number of the customer is 602 418 7735.", ACCOUNT_KIND),
        ("account_no=6024187735", ACCOUNT_KIND),
        ("account 1234567890 works, account 6024187735 does not", ACCOUNT_KIND),
    ],
)
def test_real_looking_numbers_are_found(text, kind):
    assert find_customer_data(text) == kind
    problem = developer_message_problem(text)
    assert problem == (
        f"This message looks like it contains {kind}, so it was not saved or sent. "
        f"Use a made-up one instead, such as {EXAMPLES[kind]}."
    )


@pytest.mark.parametrize(
    "text",
    [
        "Use S1234567A in the test",
        "Use T1234567D and F1234567D in the test",
        "Use S0000000J in the test",
        "The part XS1234567D9 is not an NRIC",
        "Card 1234 5678 9012 3456",
        "Card 4444 4444 4444 4444",
        "Card 4111 1111 1111 1112 has a wrong last digit",
        "account 1234567890",
        "account 123456789",
        "account no 000000000",
        "Reference 6024187735 is a long number alone",
        "The account limit is 6024187735",
        "account 12345678 is too short",
        "account with 602418773.50 dollars",
        "account 2026-12-25 10:30:15 was closed",
        "account of 25-12-2026 10:30:15 was closed",
        "Request CVDA-2026-0042 from 25 Dec 2026, 17:21",
        "Between 2026-12-25 and 2026-12-31 08:30",
        "The rows are from 31-05-2025 31-12-2026",  # as digits it would pass the card check
        "The time stamp is 20261225172130 or 1766654490123",
        "The time stamp is 2026-12-25T17:21:30.123456",
        "Python 3.14.2, library 5.6.2.1, port 8050",
        "The amount is SGD 4,111,111,111,111,111.00",
        "The amount is 1,250,000.00 for 3 accounts",
        "Accounts opened in 2025 and 2026",
        "Line 4111 of the file, column 72",
        "The accountant looks at 602418773 rows",
    ],
)
def test_t11_made_up_numbers_dates_and_amounts_pass(text):
    assert find_customer_data(text) is None
    assert developer_message_problem(text) is None


@pytest.mark.parametrize("example", EXAMPLES.values())
def test_every_example_in_a_message_passes_the_check_itself(example):
    assert developer_message_problem(f"Use account {example} instead") is None


def test_t12_the_test_result_helper_still_shows_sample_numbers():
    shown = " ".join(NUMBERS.values())
    assert not any(pattern.search(shown) for pattern in da_evidence_helper._SECRETS)


def test_a_long_message_of_digits_is_checked_quickly():
    started = time.perf_counter()
    find_customer_data(("4 " * 2000) + ("account no " * 300))
    assert time.perf_counter() - started < 2


# --- T10: the boxes that already had the check for passwords ---


@KINDS
def test_g40_5_a_new_request_with_a_number_is_not_saved(settings, caplog, kind, number):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(flow.UnderstandError) as refused:
        flow.create_understand_request(settings, f"Show {number} on the screen")

    assert f"it contains {kind}, so it was not saved or sent" in str(refused.value)
    assert number not in str(refused.value)
    _nowhere(settings, caplog, number)


@KINDS
def test_each_form_box_and_the_chat_box_refuse_a_number(settings, caplog, kind, number):
    caplog.set_level(logging.DEBUG)
    view = start(settings)
    for box in range(5):
        boxes = [*ANSWERS, ""]
        boxes[box] = f"The clerk types {number} here"
        with pytest.raises(flow.FormError) as refused:
            flow.submit_form(settings, view.request.request_id, boxes, view.revision)
        assert list(refused.value.problems) == [box + 1]
        assert kind in refused.value.problems[box + 1]

    view = to_checkpoint(settings)
    with pytest.raises(flow.UnderstandError, match=kind):
        flow.submit_answer(
            settings, view.request.request_id, f"Also for {number}", view.revision
        )
    _nowhere(settings, caplog, number)


def _no_negative_case(settings):
    """A request without a failure case, so the page asks for a reason."""
    empty = {"client": StubClient(*[stub_reply()] * 9)}
    view = understand_tests.start(settings, **empty)
    for _ in range(4):
        view = understand_tests.answer(settings, view, **empty)
    return flow.skip_optional(settings, view.request.request_id, view.revision)


# box: (how the request gets to it, the call that takes the text in)
OTHER_BOXES = {
    "own decision": (to_decision, lambda s, i, text, r: flow.submit_answer(s, i, text, r)),
    "keep advice": (
        _advised, lambda s, i, text, r: flow.keep_advice(s, i, "Keep markdown", text, r)
    ),
    "no negative case": (
        _no_negative_case, lambda s, i, text, r: flow.set_no_negative_reason(s, i, text, r)
    ),
    "exception": (
        lambda s: _at_conflict(s)[0],
        lambda s, i, text, r: flow.ask_for_exception(s, i, f"{ASK_EXCEPTION_PREFIX}1", text, r),
    ),
    "not needed": (
        lambda s: _refused(s)[0],
        lambda s, i, text, r: flow.gap_not_needed(s, i, f"{NOT_NEEDED_PREFIX}1", text, r),
    ),
    "edit assumption": (
        checkpoint_with_two_assumptions,
        lambda s, i, text, r: flow.edit_assumption(
            s, i, f"{flow.EDIT_ASSUMPTION_PREFIX}1", text, r
        ),
    ),
    "question popup": (
        lambda s: _refused(s)[0], lambda s, i, text, r: answers.popup_next(s, i, "", text, r)
    ),
}  # fmt: skip


@KINDS
@pytest.mark.parametrize("box", OTHER_BOXES)
def test_every_other_box_of_understand_refuses_a_number(settings, caplog, box, kind, number):
    caplog.set_level(logging.DEBUG)
    get_there, send = OTHER_BOXES[box]
    view = get_there(settings)
    request_id = view.request.request_id

    with pytest.raises(flow.UnderstandError, match=kind):
        send(settings, request_id, f"The clerk needs {number} here", view.revision)

    after = flow.get_understand_view(settings, request_id)
    assert after.revision == view.revision and after.messages == view.messages
    _nowhere(settings, caplog, number)
    # The same step takes the text without the number, so the refusal was about the number only.
    send(settings, request_id, "The clerk needs this one here", view.revision)


@KINDS
def test_the_boxes_of_discover_approach_enhance_and_refine_refuse_a_number(kind, number):
    text = f"It goes wrong for {number} every time"
    for check in (
        approach_checks.custom_answer_problem, approach_checks.change_text_problem,
        approach_checks.limit_reason_problem, approach_checks.case_text_problem,
        discover_checks.hint_problem,
    ):  # fmt: skip
        assert kind in check(text), check.__name__
    # Refused before anything is read, so no request is needed to show it.
    for call in (
        lambda: enhance._accept_text(text),
        lambda: lanes.suggest(None, "CVDA-1", text, 0),
        lambda: lanes.revise(None, "CVDA-1", 0, correction=text),
        lambda: bug.start_repro(None, "CVDA-1", 0, description=text),
        lambda: own.add_test_case(None, "CVDA-1", 0, "AC-1", text),
        lambda: refine_rules._reason(text, "needs a reason"),
    ):
        with pytest.raises(Exception, match=kind):
            call()


@KINDS
def test_a_correction_of_the_safety_net_refuses_a_number(monkeypatch, kind, number):
    monkeypatch.setattr(net_flow, "_load_state", lambda *a: SimpleNamespace(corrections_used=0))
    monkeypatch.setattr(
        net_flow, "_policy", lambda *a: SimpleNamespace(safety_net_max_corrections=2)
    )
    with pytest.raises(enhance.EnhanceError, match=kind):
        net_flow.correct_safety_net(None, "CVDA-1", f"Use {number}", 0)


# --- C9 and old text: what the app itself passes on is not typed text ---


def test_my_edit_is_right_works_when_the_test_result_holds_a_number(settings, monkeypatch):
    """The app writes this feedback from the test results; the person cannot remove a number."""
    request_id = not_passing(settings)
    words = "My edit is intended: TC-1 expects the old behaviour. It expects: account 602418773"
    monkeypatch.setattr(edit._Failure, "pre_filled", lambda self: words)

    state = edit.edit_right(
        settings, request_id, rev(settings, request_id), StubClient(lane_reply("requirement"))
    )

    assert state.step == "req_revise" and state.pending_feedback == words


def test_change_my_test_still_works_for_a_text_saved_before_g40(
    settings, monkeypatch, conflicting  # noqa: F811
):
    request_id, _ = written_request(settings)
    with monkeypatch.context() as before_g40:
        before_g40.setattr(own, "developer_message_problem", lambda *a, **k: None)
        old = "Check the book file of account 602418773"
        own.add_test_case(
            settings, request_id, rev(settings, request_id), "AC-1", old, Reproducer()
        )

    state = own.change_my_test(settings, request_id, rev(settings, request_id), Reproducer())

    assert state.step in (own.STEP_OWN_CONFIRM, own.STEP_OWN_FAILS)


def test_the_password_check_stays_and_comes_first():
    problem = developer_message_problem("password=Summer2026 for S1234567D")
    assert "a password or key" in problem
