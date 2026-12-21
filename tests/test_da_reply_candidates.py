"""Fix G33 R1, R2 (shared part), R3, R5: reply_candidates, pick_json and the last-first reader."""

import json
import logging

from pydantic import BaseModel, ValidationError

from agents.da_reply_reader import NOT_JSON, pick_json, read_json_object, reply_candidates

# A made-up GLM-style reply: plain reasoning with no tags, then the JSON.
REASONING = (
    "The developer wants a title.\n"
    "I should keep it short.\n"
    "No ambiguity is left.\n"
    "So I answer now.\n"
)
REAL = '{"title": "Add uploads", "hint": ""}'


class Shape(BaseModel):
    title: str
    hint: str = ""


def check_shape(data):
    Shape.model_validate(data)


# --- R1: the candidate list ---


def test_plain_json_is_one_candidate():
    assert reply_candidates(REAL) == [REAL]


def test_fence_and_think_block_give_the_cleaned_reply_as_candidate_two():
    text = f"<think>hmm</think>\n```json\n{REAL}\n```"

    assert reply_candidates(text) == [text, REAL]


def test_order_is_whole_reply_then_cleaned_then_last_object_then_the_others():
    text = 'x </think> a {"n": 1} b {"n": 2} c {"n": 3}'

    assert reply_candidates(text) == [
        text,
        'a {"n": 1} b {"n": 2} c {"n": 3}',
        '{"n": 3}',
        '{"n": 2}',
        '{"n": 1}',
    ]


def test_reasoning_then_json_gives_the_json_as_candidate_three():
    assert reply_candidates(REASONING + REAL) == [REASONING + REAL, REAL]


def test_list_and_number_are_never_object_candidates():
    assert reply_candidates("Result: [1, 2] and 5") == ["Result: [1, 2] and 5"]


def test_objects_inside_another_object_are_not_top_level():
    text = 'Here: {"a": {"b": 1}, "c": [{"d": 2}]}'

    assert reply_candidates(text) == [text, '{"a": {"b": 1}, "c": [{"d": 2}]}']


def test_braces_inside_strings_do_not_break_the_object():
    text = 'ok {"a": "}{ not a brace"} done'

    assert reply_candidates(text)[-1] == '{"a": "}{ not a brace"}'


def test_a_balanced_slice_that_is_not_json_is_skipped():
    assert reply_candidates('use {x} then {"a": 1}')[-1] == '{"a": 1}'


def test_cut_off_object_gives_no_object_candidate():
    assert reply_candidates('reasoning {"a": 1, "b"') == ['reasoning {"a": 1, "b"']


# --- R2: pick_json ---


def test_glm_style_reply_is_read():
    assert pick_json(REASONING + REAL, check_shape) == {"title": "Add uploads", "hint": ""}


def test_plain_json_is_returned_without_a_check():
    assert pick_json('{"a": 1}') == {"a": 1}


def test_small_example_object_in_the_reasoning_is_passed_over_by_shape():
    # T2: the example comes last here, so the last-object try is wrong and the shape check moves on.
    text = f'{REAL} I could also write {{"note": "x"}} but no.'

    assert pick_json(text, check_shape)["title"] == "Add uploads"


def test_example_before_the_real_reply_gives_the_real_reply():
    assert pick_json('E.g. {"note": "x"}\n' + REAL, check_shape)["title"] == "Add uploads"


def test_trailing_sentence_after_the_json_still_parses():
    # T5
    assert pick_json(REAL + "\nHope that helps!", check_shape)["title"] == "Add uploads"


def test_when_nothing_passes_the_last_object_is_reported():
    text = 'first {"title": 1} last {"other": 2}'

    assert pick_json(text, check_shape) == {"other": 2}


def test_when_nothing_passes_and_only_the_whole_reply_parsed_it_is_reported():
    assert pick_json("[1, 2]", check_shape) == [1, 2]


def test_a_cut_off_reply_is_the_marker():
    assert pick_json('reasoning {"title": "x"', check_shape) is NOT_JSON


def test_a_check_that_does_not_raise_validation_error_is_not_swallowed():
    def broken(data):
        raise KeyError("boom")

    try:
        pick_json(REAL, broken)
    except KeyError:
        return
    raise AssertionError("KeyError was swallowed")


def test_check_failure_type_is_validation_error():
    try:
        check_shape({"title": 1})
    except ValidationError:
        return
    raise AssertionError("expected ValidationError")


# --- R5 / T7: the log line ---


def test_log_line_has_step_request_and_count_but_no_reply_text(caplog):
    secret = "SECRET-WORDS"
    text = f"{secret} reasoning.\n{REAL}"
    with caplog.at_level(logging.INFO):
        pick_json(text, check_shape, step="understand", request_id="CVDA-2026-0001")

    lines = [r.getMessage() for r in caplog.records if "other text" in r.getMessage()]
    assert lines == [
        f"understand: request CVDA-2026-0001: read the JSON after {len(text) - len(REAL)} "
        "characters of other text"
    ]
    assert secret not in caplog.text


def test_no_log_line_when_the_whole_reply_parses(caplog):
    with caplog.at_level(logging.INFO):
        pick_json(REAL, check_shape, step="understand", request_id="R")

    assert "other text" not in caplog.text


# --- R3: the forgiving reader takes the last object ---


def test_read_json_object_prefers_the_last_object():
    assert read_json_object('{"note": "x"} then {"a": 1}') == {"a": 1}


def test_read_json_object_still_finds_an_object_inside_a_list():
    assert read_json_object('[{"a": 1}]') == {"a": 1}


def test_read_json_object_keeps_the_old_scan_for_an_unbalanced_brace_first():
    text = 'a stray { here and then {"a": 1}'

    assert read_json_object(text) == {"a": 1}


def test_read_json_object_with_json_loads_round_trip():
    assert read_json_object(json.dumps({"k": "v"})) == {"k": "v"}
