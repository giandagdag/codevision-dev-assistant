"""Fix G49: Understand asks at most 5 questions about missing cases for one request. No AI is
called: the rule check is scripted."""

import json

import pytest

from agents import da_refine_lanes as lanes
from agents import da_understand_flow as flow
from agents.da_question_popup import (
    ADD_CRITERION,
    MERGE_CRITERION,
    NEED_HELP,
    NOT_NEEDED,
    OWN_ANSWER,
    REPLACE_CRITERION,
)
from agents.da_rule_check_agent import MARKER as RULE_CHECK_MARKER
from agents.da_rule_conflicts import LIMIT_CASE
from agents.da_scorecard_set import load_set, prepared_answer
from agents.da_understand_answers import popup_back
from agents.da_understand_rules import (
    ADD_CRITERION_PREFIX,
    NOT_NEEDED_PREFIX,
    TRY_AGAIN_OPTION,
    open_conflicts,
)
from db_table_functions.da_db import begin_write, open_db
from db_table_functions.db_tbl_da_understand import save_session
from pydantic_classes.da_models import STATUS_CLARIFICATION
from pydantic_classes.da_rule_conflict_models import Gap
from tests.da_full_list import NOW, make_gap, press_next, request_with, session_of
from tests.da_scorecard_ai import ScriptedAI
from tests.test_da_g24_checks import CheckClient
from tests.test_da_g24_checks import request_id as v2_request  # noqa: F401  (a fixture)
from tests.test_da_g36_rounds import UnreadableClient
from tests.test_da_g41_try import run  # noqa: F401  (a fixture)
from tests.test_da_understand_answers import GapsClient

pytestmark = pytest.mark.usefixtures("published_rulebook")
REASON = "this parcel is never sent"
ASKED_FIVE = "I asked 5 questions about missing cases, so I did not ask about: "
LIST_FULL = "The criteria list is full, so I did not ask about: "
FOUR = ["kilo", "lima", "mike", "november"]
FIVE = [*FOUR, "oscar"]


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _gap(case: str) -> dict:
    return {
        "case": case, "question": f"What about {case}?",
        "suggested_criterion":
            f"Given {case}, when the label is printed, then the label shows {case.upper()}",
    }  # fmt: skip


class Finds(GapsClient):
    """The rule check finds these cases, one list for each check. The last list is used again."""

    def __init__(self, *rounds, conflicts=()):
        super().__init__()
        self.rounds, self.conflicts = rounds, list(conflicts)

    def complete(self, prompt, system=None):
        reply = super().complete(prompt, system)
        if not prompt.startswith(RULE_CHECK_MARKER):
            return reply
        cases = self.rounds[min(self.calls, len(self.rounds)) - 1]
        text = json.dumps({"conflicts": self.conflicts, "uncovered": [_gap(c) for c in cases]})
        return type(reply)(text=text, provider="fake", model="fake")


def _at_checkpoint(settings, criteria=5, **session) -> str:
    """A request whose next Proceed runs the rule check."""
    return request_with(
        settings, criteria, gaps=0, step="checkpoint", rule_check_state="not_run", **session
    )


def _change(settings, request_id, status="", record=None, **session):
    old = session_of(settings, request_id)
    if record:
        session["record"] = old.record.model_copy(update=record)
    with open_db(settings.db_path) as conn:
        begin_write(conn)
        if status:
            conn.execute(
                "UPDATE da_requests SET status = ? WHERE request_id = ?", (status, request_id)
            )
        save_session(conn, old.model_copy(update=session), old.revision, NOW)


def _press(settings, request_id, option, client):
    revision = session_of(settings, request_id).revision
    return flow.choose_option(settings, request_id, option, revision, client=client)


def _proceed(settings, request_id, client):
    return _press(settings, request_id, flow.PROCEED_OPTION, client)


def _open(settings, request_id) -> list[str]:
    return [g.case for g in session_of(settings, request_id).gaps]


def _lines(view) -> list[str]:
    return [m.text for m in view.messages if m.text.startswith((ASKED_FIVE, LIST_FULL))]


def _confirmed(view) -> bool:
    return view.request.status == "CONFIRMED_FOR_DISCOVERY"


# --- G49-1 and G49-2: at most 5, the others in one line ---


def test_g49_1_five_are_asked_the_others_are_named_and_confirm_works(settings):
    request_id = _at_checkpoint(settings)
    client =Finds(["alpha", "bravo", "charlie"], ["delta", "echo", "foxtrot"],
                   ["golf", "hotel", "india"])  # fmt: skip
    view, asked = _proceed(settings, request_id, client), []
    while view.open_questions:
        session = session_of(settings, request_id)
        asked.append(session.gaps[session.popup_index].case)
        view = press_next(settings, request_id, ADD_CRITERION, client=client)

    assert asked == ["alpha", "bravo", "charlie", "delta", "echo"]
    assert _lines(view) == [f"{ASKED_FIVE}foxtrot.", f"{ASKED_FIVE}golf, hotel, india."]
    done = _proceed(settings, request_id, client)
    assert _confirmed(done) and len(done.record.acceptance_criteria) == 10
    saved = done.record.model_dump_json().lower()
    assert not any(case in saved for case in ("foxtrot", "golf", "hotel", "india"))  # A6


def test_g49_2_the_first_two_are_asked_and_the_other_three_named_at_once(settings):
    request_id = _at_checkpoint(settings, answered_gaps=FIVE[:3])
    view = _proceed(settings, request_id, Finds(["alpha", "bravo", "charlie", "delta", "echo"]))

    assert _open(settings, request_id) == ["alpha", "bravo"] and view.open_questions == 2
    assert _lines(view) == [f"{ASKED_FIVE}charlie, delta, echo."]


# --- G49-3: what is never counted ---

LIMIT_TEXT = {"expected_behaviour": "The minimum is checked.", "inputs": "A parcel"}


def test_g49_3_a_conflict_and_a_safety_stop_are_still_asked(settings):
    request_id = _at_checkpoint(settings, answered_gaps=FIVE)
    _change(settings, request_id, record={"destructive": True})
    logic = {"criterion": "AC-1", "rule": "LOGIC", "why": "It is wrong.", "fix": "it shows X1"}

    view = _proceed(settings, request_id, Finds(["alpha"], conflicts=[logic]))

    rules = {c.rule for c in open_conflicts(session_of(settings, request_id))}
    assert "LOGIC" in rules and any(rule.startswith("ZONE:") for rule in rules)
    assert not _confirmed(view) and _open(settings, request_id) == []


@pytest.mark.parametrize("criteria", [5, 20])
@pytest.mark.parametrize("round_done", [False, True])
@pytest.mark.parametrize(
    ("option", "text"), [(OWN_ANSWER, "at least 3 parcels"), (NOT_NEEDED, REASON)]
)
def test_g49_3_the_limit_question_comes_on_top_and_once(
    settings, criteria, round_done, option, text
):
    answered = [*FOUR, "a number over the limit"]  # it shares 60% of its words with the limit case
    request_id = _at_checkpoint(
        settings, criteria, answered_gaps=answered, full_gap_round_done=round_done
    )
    _change(settings, request_id, record=LIMIT_TEXT)
    client = Finds([])

    view = _proceed(settings, request_id, client)
    assert _open(settings, request_id) == [LIMIT_CASE] and view.open_questions == 1

    view = press_next(settings, request_id, option, text, client=client)
    assert view.open_questions == 0
    _change(settings, request_id, record={"title": "Another title"})  # so the check runs again
    assert _confirmed(_proceed(settings, request_id, client))


def test_g49_3_the_limit_question_takes_none_of_the_five_places(settings):
    request_id = _at_checkpoint(settings)
    _change(settings, request_id, record=LIMIT_TEXT)
    five = ["alpha", "bravo", "charlie", "delta", "echo"]

    view = _proceed(settings, request_id, Finds(five))

    assert _open(settings, request_id) == [LIMIT_CASE, *five] and _lines(view) == []


def test_g49_3_an_answered_limit_does_not_come_back_in_words_of_the_ai(settings):
    request_id = _at_checkpoint(settings, answered_gaps=[LIMIT_CASE])
    _proceed(settings, request_id, Finds(["limit without a number given", "alpha"]))

    assert _open(settings, request_id) == ["alpha"]


# --- G49-4: every way to answer counts once ---

NEW_TEXT = make_gap(0).suggested_criterion


@pytest.mark.parametrize(
    ("criteria", "option", "text", "pick"),
    [
        (5, ADD_CRITERION, "", ""),
        (5, OWN_ANSWER, NEW_TEXT, ""),
        (5, NOT_NEEDED, REASON, ""),
        (20, REPLACE_CRITERION, NEW_TEXT, "AC-5"),
        (20, MERGE_CRITERION, NEW_TEXT, "AC-5"),
        (20, NOT_NEEDED, REASON, ""),
    ],
)
def test_g49_4_each_answer_on_the_card_counts_once(settings, criteria, option, text, pick):
    request_id = request_with(settings, criteria, gaps=1)
    press_next(settings, request_id, option, text, client=Finds([]), pick=pick)
    assert session_of(settings, request_id).answered_gaps == ["apple parcel"]


def test_g49_4_another_answer_to_the_same_card_counts_once(settings):
    request_id = request_with(settings, 5, gaps=2)
    press_next(settings, request_id, ADD_CRITERION)
    popup_back(settings, request_id, session_of(settings, request_id).revision)
    press_next(settings, request_id, NOT_NEEDED, REASON)
    assert session_of(settings, request_id).answered_gaps == ["apple parcel"]


def test_g49_4_the_older_buttons_count_too(settings):
    request_id = request_with(settings, 5, gaps=2, answered_gaps=FOUR[:3])
    revision = session_of(settings, request_id).revision
    flow.gap_not_needed(settings, request_id, f"{NOT_NEEDED_PREFIX}1", REASON, revision)
    assert session_of(settings, request_id).answered_gaps == [*FOUR[:3], "apple parcel"]

    view = _press(settings, request_id, f"{ADD_CRITERION_PREFIX}1", Finds(["alpha"]))

    assert session_of(settings, request_id).answered_gaps[3:] == ["apple parcel", "bridge parcel"]
    assert view.open_questions == 0 and _lines(view) == [f"{ASKED_FIVE}alpha."]


# --- G49-5: "I need help" waits ---


def _help_on_the_fifth(settings, client, gaps=1) -> str:
    request_id = request_with(settings, 5, gaps=gaps, answered_gaps=FOUR)
    press_next(settings, request_id, NEED_HELP, "please help", client=client)
    # the senior has answered, so the request is open again
    _change(settings, request_id, status=STATUS_CLARIFICATION)
    return request_id


def test_g49_5_help_is_not_counted_and_new_gaps_do_not_push_it_out(settings):
    client = Finds(["alpha", "the apple parcel", "bravo"], ["charlie"])
    request_id = _help_on_the_fifth(settings, client)
    session = session_of(settings, request_id)
    assert session.answered_gaps == FOUR
    assert session.gaps == [make_gap(0)]  # not a second time in other words

    view = press_next(settings, request_id, ADD_CRITERION, client=client)
    assert view.open_questions == 0 and _confirmed(_proceed(settings, request_id, client))
    assert _lines(view) == [f"{ASKED_FIVE}alpha, bravo.", f"{ASKED_FIVE}charlie."]


def test_g49_5_the_question_still_waits_after_a_check_that_could_not_run(settings):
    request_id = _help_on_the_fifth(settings, UnreadableClient())
    view = _press(settings, request_id, TRY_AGAIN_OPTION, Finds(["alpha", "bravo"]))

    assert _open(settings, request_id) == ["apple parcel"]
    assert _lines(view) == [f"{ASKED_FIVE}alpha, bravo."]


def test_g49_5_an_answer_to_a_similar_gap_does_not_end_the_wait(settings):
    gaps = [Gap(**_gap("empty file")), Gap(**_gap("empty file name"))]
    request_id = request_with(settings, 5, gaps=gaps)
    press_next(settings, request_id, NEED_HELP, "please help")
    press_next(settings, request_id, ADD_CRITERION, client=Finds([]))
    assert _open(settings, request_id) == ["empty file"]


def test_g49_5_help_after_an_answer_takes_the_count_back(settings):
    request_id = request_with(settings, 5, gaps=2)
    press_next(settings, request_id, ADD_CRITERION)
    popup_back(settings, request_id, session_of(settings, request_id).revision)
    press_next(settings, request_id, NEED_HELP, "please help")
    assert session_of(settings, request_id).answered_gaps == []


# --- G49-6 and G49-7: one line, and the full list ---


def test_g49_6_a_case_is_named_once_also_in_other_words(settings):
    request_id = request_with(settings, 5, gaps=1, answered_gaps=FOUR)
    press_next(settings, request_id, ADD_CRITERION, client=Finds(["late payment file"]))
    _change(settings, request_id, record={"title": "Another title"})

    view = _proceed(settings, request_id, Finds(["a late payment file", "golf"]))

    assert _lines(view) == [f"{ASKED_FIVE}late payment file.", f"{ASKED_FIVE}golf."]


def test_g49_6_the_line_of_the_full_list_does_not_repeat_it(settings):
    request_id = _at_checkpoint(
        settings, 20, answered_gaps=FIVE, named_gaps=["alpha"]
    )
    view = _proceed(settings, request_id, Finds(["alpha"]))
    assert _lines(view) == [] and _confirmed(view)


def test_g49_7_a_full_list_asks_what_both_limits_allow_and_uses_its_own_line(settings):
    request_id = _at_checkpoint(settings, 20, answered_gaps=FOUR)
    client =Finds(["alpha", "bravo", "charlie"])

    view = _proceed(settings, request_id, client)
    assert _open(settings, request_id) == ["alpha"] and _lines(view) == []

    view = press_next(settings, request_id, NOT_NEEDED, REASON, client=client)
    assert view.open_questions == 0 and _lines(view) == [f"{LIST_FULL}bravo, charlie."]


def test_g49_7_a_full_list_with_no_place_left_names_them_at_once(settings):
    request_id = _at_checkpoint(settings, 20, answered_gaps=FIVE)
    view = _proceed(settings, request_id, Finds(["alpha", "bravo"]))
    assert _lines(view) == [f"{LIST_FULL}alpha, bravo."] and _confirmed(view)


# --- G49-8: the prompt ---

DECIDED = (
    "The developer already decided the cases under 'asked before'. Do not report a case that only "
    "refines one of them or the criterion that came from it, such as the exact value at a limit it "
    "already names. Report a case only when it is a different kind of input or situation."
)
LIMIT_RULE = (
    "- A sentence that names a limit (too short, too long, minimum, maximum, at least, at most, "
    'limit, range) without a number is an "uncovered" case: ask for the number.'
)


def _asked_before(prompt: str) -> str:
    start, end = "[[INFO starts: asked_before]]\n", "\n[[INFO ends: asked_before]]"
    return prompt.split(start)[1].split(end)[0]


class Keeps(Finds):
    """It also keeps the prompts of the rule check."""

    def __init__(self, *rounds):
        super().__init__(*rounds)
        self.prompts = []

    def complete(self, prompt, system=None):
        if prompt.startswith(RULE_CHECK_MARKER):
            self.prompts.append(prompt)
        return super().complete(prompt, system)


def test_g49_8_the_prompt_holds_the_answered_cases_and_the_rule_once(settings):
    request_id = request_with(settings, 5, gaps=2, answered_gaps=["two\nlines"])
    client = Keeps([])
    press_next(settings, request_id, NEED_HELP, "please help")
    press_next(settings, request_id, ADD_CRITERION, client=client)

    (prompt,) = client.prompts
    assert _asked_before(prompt) == "two lines\nbridge parcel"  # nobody decided the first card
    flat = " ".join(prompt.split())
    assert flat.count(DECIDED) == 1 and flat.count(LIMIT_RULE) == 1


def test_g49_8_no_answered_case_gives_none(settings):
    client = Keeps([])
    _proceed(settings, _at_checkpoint(settings), client)
    assert _asked_before(client.prompts[0]) == "(none)"


def test_g49_8_refine_sends_none(settings, v2_request):  # noqa: F811
    pending = lanes.get_refine_state(settings, v2_request).pending_record
    client = Keeps([])
    lanes.check_record(settings, v2_request, pending, client)
    assert _asked_before(client.prompts[0]) == "(none)"


# --- G49-9: a request from before G49 ---


def test_g49_9_a_request_saved_before_g49_loads_and_finishes(settings):
    request_id = request_with(settings, 5, gaps=2, answered_gaps=FIVE)
    with open_db(settings.db_path) as conn:
        begin_write(conn)
        where = "WHERE request_id = ?"
        row = conn.execute(f"SELECT session FROM da_understand_sessions {where}", (request_id,))
        saved = json.loads(row.fetchone()["session"])
        for name in ("named_gaps", "helped_gaps"):
            del saved[name]
        conn.execute(
            f"UPDATE da_understand_sessions SET session = ? {where}",
            (json.dumps(saved), request_id),
        )
    client = Finds(["alpha"])

    assert flow.get_understand_view(settings, request_id).open_questions == 2
    press_next(settings, request_id, ADD_CRITERION, client=client)
    view = press_next(settings, request_id, ADD_CRITERION, client=client)

    assert view.open_questions == 0 and _lines(view) == [f"{ASKED_FIVE}alpha."]
    assert _confirmed(_proceed(settings, request_id, client))


# --- Refine stays ---


def test_the_version_2_check_keeps_the_five_gaps_of_today(settings, v2_request):  # noqa: F811
    """The limit question is the first of its 5, so the fifth gap of the AI is not kept."""
    pending = lanes.get_refine_state(settings, v2_request).pending_record
    pending = pending.model_copy(update=LIMIT_TEXT)
    gaps = [_gap(f"{word} file uploaded") for word in ("red", "blue", "green", "pink", "grey")]

    found = lanes.check_record(settings, v2_request, pending, CheckClient(gaps=gaps))

    assert [g.case for g in found["check_gaps"]] == [g["case"] for g in gaps[:4]]


# --- G49-10: the prepared answers ---

UNREADABLE = "Return an error text that says the program cannot be read, and no lists."
NO_XML = "Return an error text that says the XML cannot be read."
NO_WORD = "Return an error text that says the document cannot be read."
NO_FIND = "Do not search. Return an error text with the reason and an empty list."
NO_INDEX = "Return an error text with the reason and an empty list."
SCORE = "A match with a score below 0.5 is not good. Leave it out."
NO_JOB = "Return an error text that says the program is not in the parser results."


@pytest.mark.parametrize(
    ("number", "question", "answer"),
    [
        (1, "What should happen when the source text is empty?", UNREADABLE),
        (1, "What if the text is not recognisable as COBOL?", UNREADABLE),
        (1, "How is a dynamic CALL listed?",
         "Write the variable name with (dynamic) after it, for example WS-PGM (dynamic)."),
        (2, "What should happen when the source text is empty?", UNREADABLE),
        (3, "Which sections does the summary have when the program text is empty?",
         "Write no summary and return an error text that says the program cannot be read."),
        (3, "Which sections should it have?", "Purpose, Inputs, Outputs, Steps, Called programs."),
        (4, "What should happen with an empty file?", NO_WORD),
        (4, "What should happen with an empty document?", ""),
        (5, "What should happen when the text is empty?", NO_XML),
        (5, "What if there is no job in the folder?", NO_XML),
        (5, "What if TIMEFROM is None?", ""),
        (6, "What should happen when the question is empty?", NO_FIND),
        (6, "Is there a minimum score for a match?", SCORE),
        (6, "What should happen when the search fails?", NO_INDEX),
        (6, "What if no match is found?",
         "Say that nothing good was found and give an empty list."),
        (7, "Which error should it give for an empty question?",
         "Call no tool. Return an error text with the reason."),
        (7, "What if the tool gives an error?",
         "Say which tool failed and why. Do not try another tool."),
        (8, "What should happen when the program name is not found?", NO_JOB),
        (9, "How should a table with no rows be handled?", ""),
        (9, "How should a merged cell look?",
         "Repeat the text of the merged cell in each cell it covers."),
        (10, "What should it show for invalid XML?", "Give the same error as today."),
        (10, "What should it show for a job with no dependency?", "Write None as the dependency."),
        (10, "Should the converter show the folder name?", ""),
        (12, "What should happen when the program is empty?",
         "Return an error text that says the program cannot be read."),
        (12, "What should the agent do?", "It lists the files that one RPG program uses."),
        (13, "What should happen with an invalid file?",
         "Return an error text that says what could not be read."),
        (14, "What should happen when the file is not a Word document?", NO_WORD),
        (15, "What should happen when the file is not an Excel file?",
         "Return an error text that says the file cannot be read."),
        (19, "What should happen with an empty file?", NO_WORD),
    ],
)  # fmt: skip
def test_g49_10_the_prepared_answer_says_what_the_contract_says(number, question, answer):
    assert prepared_answer(load_set().requests[number - 1].answers, question) == answer


# --- G49-11: the scorecard ---


class NewGapEachTime(ScriptedAI):
    """The rule check finds one more missing case at every look."""

    gaps = 0

    def _reply(self, prompt):
        if not prompt.startswith(RULE_CHECK_MARKER):
            return super()._reply(prompt)
        self.gaps += 1
        word = "abcdefghijklmnopqrstuvwxyz"[self.gaps] * 5
        gap = {"case": word, "question": f"What about {word}?",
               "suggested_criterion": ""}  # fmt: skip
        return {"conflicts": [], "uncovered": [gap]}


def test_g49_11_request_1_ends_agreed_with_five_gap_questions(run):  # noqa: F811
    result = run(1, NewGapEachTime("good"))
    gaps = [asked for asked in result.asked if "What about" in asked.question]
    assert result.passed, result.reason
    assert len(gaps) == 5 and {asked.how for asked in gaps} == {"simplest"}
