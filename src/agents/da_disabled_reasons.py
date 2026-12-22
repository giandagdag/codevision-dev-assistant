"""Fix G13 U1: every disabled button says why it is off. Plain code, the words are constants.

Like the message line of a 5250 screen that says why a key is not allowed right now: a greyed
button with no word is a puzzle, so each known cause has one sentence here, and a cause nobody
named logs one line (request ID and button, never AI text) and shows a code to send to the team.
"""

import uuid

from da_logging import get_logger

logger = get_logger(__name__)

WAITING_FOR_SENIOR = "while the request waits for a senior"
BUILD_RUNNING = "while the build is running"
AI_WORKING = "while the AI is working on this request"
WRONG_STAGE = "at this stage of the request"
NOT_REVIEWED = "because the tests did not pass, so the Tester did not review"
QUESTIONS_OPEN = "while questions are open: answer them in the popup first"
CHOOSE_FIRST = "until you choose one of the buttons"
# G16 C9: while questions are open, the buttons that move the request on stay off and say why.
# A test pins these words to the constants of the flows that draw the buttons.
ANSWER_FIRST = "Answer the open questions first"
REVISION_ANSWER_FIRST = "Answer the questions above first."  # G24 V5: Confirm v2 is off
STEP_BUTTON_LABELS = (
    "Proceed with this understanding",  # Confirm
    "Build",
    "Dispute",
    "Accept test plan",
)
SEND_TO_SENIOR_START, SEND_TO_SENIOR_END = "Send ", "my senior"  # "Send 2 disputes to my senior"

ESCALATION_STATUS = "ESCALATION_REQUIRED"


def off_line(button: str, why: str) -> str:
    return f"{button} is off {why}."


def tests_reason(step_ok: bool, status: str, status_ok: bool, reviewed: bool) -> str:
    """Why the Tests tab buttons are off ("" when they are on): the same three conditions that
    switch them off, in the order a developer would meet them."""
    if status == ESCALATION_STATUS:
        return WAITING_FOR_SENIOR
    if not step_ok:
        return BUILD_RUNNING
    if not status_ok:
        return WRONG_STAGE
    return "" if reviewed else NOT_REVIEWED


def unknown_reason(request_id: str, button: str) -> str:
    """A disabled button nobody can explain: log who and which (no AI text), show a code."""
    code = f"DA-E-{uuid.uuid4().hex[:4].upper()}"
    logger.warning("button off for an unknown reason: request=%s button=%s code=%s",
                   request_id, button, code)  # fmt: skip
    return f"Off for an unknown reason ({code})"
