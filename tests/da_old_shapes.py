"""G12 R1: the old-data pack. Made-up requests saved in shapes OLDER versions of the app wrote.

Rows are written with plain SQL, not through today's models, so today's limits cannot clean them
up. Only the base request (a normal confirmed request) uses today's API. The database is a
temporary test file; nothing is committed. Every row says which shape it is and which fix it
came from. Rule R5: a change to a data limit or shape adds a row here in the same PR.
"""

import json
from datetime import UTC, datetime

from agents.da_rule_conflicts import record_fingerprint
from db_table_functions.da_db import open_db, to_db_time
from db_table_functions.db_tbl_da_approach import ensure_approach_tables
from db_table_functions.db_tbl_da_discovery import ensure_discovery_tables
from db_table_functions.db_tbl_da_escalation import ensure_escalation_tables, insert_escalation
from db_table_functions.db_tbl_da_understand import ensure_understand_tables
from pydantic_classes.da_escalation_models import EscalationRow
from pydantic_classes.da_models import (
    STATUS_APPROACH_PROPOSED,
    STATUS_BUILDING,
    STATUS_CLARIFICATION,
    STATUS_DECISION_REQUIRED,
    STATUS_DISCOVERY_CONFIRMED,
    STATUS_ESCALATION,
    STATUS_HANDED_OFF,
    STATUS_NO_MATCH,
    STATUS_NOT_PASSING,
    STATUS_READY_FOR_REVIEW,
    STATUS_READY_TO_BUILD,
    STATUS_REVISION,
    STATUS_SEARCHING,
    STATUS_SIMILAR_FOUND,
    STATUS_STOPPED,
    STATUS_TESTER_REVIEW,
)
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_discover_play import confirmed_id, set_status

T0 = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
WORDS = "alpha beta gamma delta "


def _hit(hit_id: int, snippet: str, **changes) -> dict:
    hit = {
        "hit_id": hit_id, "source_path": "agents/da_made_up.py", "symbol": "made_up",
        "line_start": 1, "version": "", "kind": "code", "language": "python",
        "snippet": snippet, "score": 0.5, "mode": "exact", "deprecated": False,
        "restricted": False, "capability": "", "used_by": [],
    }
    return {**hit, **changes}


def _finding(hit_ids: list[int]) -> dict:
    return {"kind": "existing_capability", "title": "Made up", "explanation": "Made up.",
            "hit_ids": hit_ids, "confidence": "high"}


def add_round(settings, request_id: str, hits: list[dict], findings: list[dict]) -> None:
    """Append one saved Discover round by plain SQL."""
    with open_db(settings.db_path) as conn:
        ensure_discovery_tables(conn)
        conn.execute(
            "INSERT INTO da_discovery_results (request_id, round, record_version,"
            " rulebook_version, search_provider, queries, hits, findings, limitations,"
            " summary_source, model, hint, created_at) VALUES (?, 1, 1, 1, 'fake', ?, ?, ?, ?,"
            " 'ai', 'm', '', ?)",
            (request_id, json.dumps(["exact: made up"]), json.dumps(hits),
             json.dumps(findings), json.dumps([]), to_db_time(T0)),
        )


def long_snippet_request(settings) -> str:
    """G8 workaround (Fix G8 spec section 5): SNIPPET_LIMIT was raised to 2000 at work, so saved
    hits hold snippets of 501 and 2,000 characters. Today's limit is 500 (W4-2)."""
    request_id = confirmed_id(settings)
    set_status(settings, request_id, STATUS_SEARCHING, STATUS_SIMILAR_FOUND)
    add_round(
        settings, request_id,
        [_hit(1, (WORDS * 100)[:501]), _hit(2, (WORDS * 400)[:2000])],
        [_finding([1, 2])],
    )
    return request_id


def missing_kind_request(settings) -> str:
    """A hit saved without `kind` (shape problem the reader must survive, G12-3), and a finding
    that cites only that hit, which must go with it."""
    request_id = confirmed_id(settings)
    set_status(settings, request_id, STATUS_SEARCHING, STATUS_SIMILAR_FOUND)
    broken = _hit(2, "text")
    del broken["kind"]
    add_round(settings, request_id, [_hit(1, "ok"), broken], [_finding([1]), _finding([2])])
    return request_id


def status_requests(settings) -> dict[str, str]:
    """One request at each later status, left there directly as a crash or an older version would
    (no Discover, Approach or Build rows exist for them). Every page must still open (R2)."""
    later = (
        STATUS_NO_MATCH, STATUS_DISCOVERY_CONFIRMED, STATUS_ESCALATION, STATUS_APPROACH_PROPOSED,
        STATUS_READY_TO_BUILD, STATUS_BUILDING, STATUS_READY_FOR_REVIEW, STATUS_NOT_PASSING,
        STATUS_TESTER_REVIEW, STATUS_REVISION, STATUS_HANDED_OFF, STATUS_STOPPED,
    )
    found = {}
    for status in later:
        request_id = confirmed_id(settings)
        with open_db(settings.db_path) as conn:  # plain SQL: today's move rules would refuse it
            conn.execute(
                "UPDATE da_requests SET status = ? WHERE request_id = ?", (status, request_id)
            )
        found[f"status_{status}"] = request_id
    return found


def plain_option_approach_request(settings) -> str:
    """G7 L7: a plan saved before G7 holds a design choice with plain-string options and no
    `labels`. Written by plain SQL, as the older version wrote it."""
    request_id = confirmed_id(settings)
    set_status(settings, request_id, STATUS_SEARCHING, STATUS_SIMILAR_FOUND)
    add_round(settings, request_id, [_hit(1, "ok")], [_finding([1])])
    choice = {"question": "Where does it live?", "impact": "Changes the file list.",
              "options": ["Put it in the existing module", "Make a new module"]}
    plan = {"summary": "Made up plan.", "design_choices": [choice]}
    with open_db(settings.db_path) as conn:
        conn.execute(
            "UPDATE da_requests SET status = ? WHERE request_id = ?",
            (STATUS_APPROACH_PROPOSED, request_id),
        )
        ensure_approach_tables(conn)
        conn.execute(
            "INSERT INTO da_approach_versions (request_id, approach_version, source,"
            " record_version, rulebook_version, discovery_round, plan, decisions, warnings,"
            " zones, model, created_at) VALUES (?, 1, 'proposal', 1, 1, 1, ?, '[]', '[]', '[]',"
            " 'm', ?)",
            (request_id, json.dumps(plan), to_db_time(T0)),
        )
        state = {"request_id": request_id, "step": "review", "pending_choices": [choice]}
        conn.execute(
            "INSERT INTO da_approach_state (request_id, state, revision, updated_at)"
            " VALUES (?, ?, 1, ?)",
            (request_id, json.dumps(state), to_db_time(T0)),
        )
    return request_id


def old_button_session_request(settings) -> str:
    """G12 Q12: a session saved in the button-style days (before the popup, G9 F1): two identical
    criteria, an either/or criterion, one gap, a purpose answer, and none of the G12 session
    fields. Written by plain SQL, as the older version wrote it."""
    request_id = confirmed_id(settings)
    same = {"kind": "failure", "given": "input is empty", "when": "it runs", "then": "it returns 0"}
    either = {"kind": "failure", "given": "input is None", "when": "it runs",
              "then": "raise a TypeError or return a message"}
    record = {
        "request_id": request_id, "rulebook_version": 1, "output_consumer": "person",
        "acceptance_criteria": [{"id": "AC-1", **same}, {"id": "AC-2", **same},
                                {"id": "AC-3", **either}],
    }
    gap = {"case": "no arguments", "question": "What should happen?",
           "suggested_criterion": "Given no arguments, when it runs, then it returns 0"}
    # At the correction step, with a check that read this very text: the old screen showed the
    # numbered buttons here; the new one must show the popup.
    fingerprint = record_fingerprint(RequestRecord.model_validate(record))
    session = {"request_id": request_id, "record": record, "gaps": [gap], "step": "correction",
               "rule_check_state": "ok", "rule_check_for": fingerprint}
    with open_db(settings.db_path) as conn:
        ensure_understand_tables(conn)
        conn.execute(
            "UPDATE da_requests SET status = ? WHERE request_id = ?",
            (STATUS_CLARIFICATION, request_id),
        )
        conn.execute("DELETE FROM da_understand_sessions WHERE request_id = ?", (request_id,))
        conn.execute(
            "INSERT INTO da_understand_sessions (request_id, session, revision, updated_at)"
            " VALUES (?, ?, 1, ?)",
            (request_id, json.dumps(session), to_db_time(T0)),
        )
    return request_id


DECISION_QUESTION = "Should hidden worksheets be extracted too?"
DECISION_OPTIONS = ["Visible worksheets only", "All worksheets, including hidden ones"]


def old_decision_session_request(settings) -> str:
    """G12 F2 / F-2: a session saved while it waited on a decision, before the popup: step
    "decision", one pending decision, none of the G12 session fields (question_answers,
    popup_index, popup_open, answered_gaps). Written by plain SQL, as the older version wrote it."""
    request_id = confirmed_id(settings)
    record = {"request_id": request_id, "rulebook_version": 1}
    session = {"request_id": request_id, "record": record, "step": "decision",
               "pending_decisions": [{"question": DECISION_QUESTION,
                                      "options": DECISION_OPTIONS}],
               "decisions_announced": 1}  # fmt: skip
    with open_db(settings.db_path) as conn:
        ensure_understand_tables(conn)
        conn.execute(
            "UPDATE da_requests SET status = ? WHERE request_id = ?",
            (STATUS_DECISION_REQUIRED, request_id),
        )
        conn.execute("DELETE FROM da_understand_sessions WHERE request_id = ?", (request_id,))
        conn.execute(
            "INSERT INTO da_understand_sessions (request_id, session, revision, updated_at)"
            " VALUES (?, ?, 1, ?)",
            (request_id, json.dumps(session), to_db_time(T0)),
        )
    return request_id


def open_escalation(settings, request_id: str) -> int:
    """G12 F2 (R3): an open Inbox item for a pack request (status moved to ESCALATION by plain
    SQL, as a crash would leave it), so a senior can open the old request from the Inbox."""
    with open_db(settings.db_path) as conn:
        ensure_escalation_tables(conn)
        conn.execute(
            "UPDATE da_requests SET status = ? WHERE request_id = ?",
            (STATUS_ESCALATION, request_id),
        )
        row = EscalationRow(
            request_id=request_id, from_status=STATUS_SIMILAR_FOUND, triggers=["get_help"],
            reasons=["Help requested"], fired_count=1,
        )  # fmt: skip
        return insert_escalation(conn, row, T0).escalation_id


def _without_find_pattern(value):
    """The rulebook as Upgrade H's older versions saved it: no `find_pattern` on any rule."""
    if isinstance(value, dict):
        return {k: _without_find_pattern(v) for k, v in value.items() if k != "find_pattern"}
    if isinstance(value, list):
        return [_without_find_pattern(item) for item in value]
    return value


def add_old_rulebook_versions(settings) -> None:
    """G12 F2 (R1): rulebook versions from before and after Upgrade H, by plain SQL, as saved.
    The base version (v1) is today's shape. v2 is the shape BEFORE Upgrade H (no `find_pattern`
    on a rule, H C2: "old versions read as empty"). v3 is AFTER it (one rule holds a find
    pattern). Requests in the pack stay pinned to v1, so their pages also show the "Rules were
    updated" line (H D7) and the History tab lists three versions."""
    with open_db(settings.db_path) as conn:
        base = conn.execute("SELECT rulebook FROM da_rulebook_versions WHERE version_number = 1")
        before = _without_find_pattern(json.loads(base.fetchone()["rulebook"]))
        after = json.loads(json.dumps(before))
        after["rules"][0]["find_pattern"] = "#FF0000"  # a made-up hex code, as H C2 shows
        for number, shape, note in ((2, before, "Old shape, before Upgrade H"),
                                    (3, after, "After Upgrade H, with a find pattern")):
            conn.execute(
                "INSERT INTO da_rulebook_versions (version_number, rulebook, change_note,"
                " saved_by, saved_at, restored_from) VALUES (?, ?, ?, 'admin-0001', ?, NULL)",
                (number, json.dumps(shape), note, to_db_time(T0)),
            )


def _save_old_session(settings, request_id: str, session: dict, status: str) -> None:
    with open_db(settings.db_path) as conn:
        ensure_understand_tables(conn)
        conn.execute("UPDATE da_requests SET status = ? WHERE request_id = ?", (status, request_id))
        conn.execute("DELETE FROM da_understand_sessions WHERE request_id = ?", (request_id,))
        conn.execute(
            "INSERT INTO da_understand_sessions (request_id, session, revision, updated_at)"
            " VALUES (?, ?, 1, ?)",
            (request_id, json.dumps(session), to_db_time(T0)),
        )


def old_conflict_session_request(settings) -> str:
    """G13 Z6 (L5): a session saved with an open conflict that has no `kind` and no `severity`
    (and no title or evidence), as G9 wrote it. Written by plain SQL."""
    request_id = confirmed_id(settings)
    record = {"request_id": request_id, "rulebook_version": 1, "output_consumer": "person"}
    conflict = {"criterion": "SUMMARY", "rule": "CV-PY-001", "why": "Breaks the rule.",
                "fix": "Change it."}  # fmt: skip
    fingerprint = record_fingerprint(RequestRecord.model_validate(record))
    session = {"request_id": request_id, "record": record, "step": "correction",
               "rule_conflicts": [conflict], "rule_check_state": "ok",
               "rule_check_for": fingerprint}  # fmt: skip
    _save_old_session(settings, request_id, session, STATUS_CLARIFICATION)
    return request_id


def duplicate_advice_session_request(settings) -> str:
    """G13 Z6 (A1): a session saved with the same advice item twice (same `asked` and `suggest`,
    one written in capitals). Written by plain SQL; the database is never rewritten."""
    request_id = confirmed_id(settings)
    record = {"request_id": request_id, "rulebook_version": 1, "output_consumer": "person"}
    item = {"about": "SUMMARY", "asked": "markdown", "suggest": "an Excel file", "why": "Easier.",
            "trade_off": "", "rule": "ADV-1", "consumer": "person"}  # fmt: skip
    twin = {**item, "asked": "Markdown", "suggest": "An Excel file"}
    fingerprint = record_fingerprint(RequestRecord.model_validate(record))
    session = {"request_id": request_id, "record": record, "step": "correction",
               "advice_open": [item, twin], "advice_state": "ok",
               "advice_for": fingerprint}  # fmt: skip
    _save_old_session(settings, request_id, session, STATUS_CLARIFICATION)
    return request_id


def add_approved_libraries_version(settings) -> int:
    """G13 Z6 (K2/K7): a rulebook version that still carries `policy.approved_libraries`, by plain
    SQL, as saved before G13 stopped using it for checks. Returns the version number."""
    with open_db(settings.db_path) as conn:
        base = conn.execute("SELECT rulebook FROM da_rulebook_versions WHERE version_number = 1")
        shape = json.loads(base.fetchone()["rulebook"])
        shape["policy"]["approved_libraries"] = ["pydantic", "made_up_lib"]
        number = conn.execute("SELECT MAX(version_number) FROM da_rulebook_versions").fetchone()[0]
        number += 1
        conn.execute(
            "INSERT INTO da_rulebook_versions (version_number, rulebook, change_note,"
            " saved_by, saved_at, restored_from) VALUES (?, ?, ?, 'admin-0001', ?, NULL)",
            (number, json.dumps(shape), "Has approved_libraries", to_db_time(T0)),
        )
    return number


def locked_for_nobody_request(settings) -> str:
    """G13 Z6 (Q5): a request locked in ESCALATION by an open Inbox item whose senior is
    "Unassigned" (nobody to read it). Built by the same helper as the Inbox rows above."""
    request_id = confirmed_id(settings)
    set_status(settings, request_id, STATUS_SEARCHING, STATUS_SIMILAR_FOUND)
    open_escalation(settings, request_id)
    return request_id


OWN_GWT = "Given none, when it runs, then it prints NONE"


def own_gap_answer_session_request(settings) -> str:
    """G13 Z6 (P7-1): a session saved with one gap answered "My own answer" in Given/when/then
    text, as G12 wrote it. Written by plain SQL; not part of the pack (its size is pinned)."""
    request_id = confirmed_id(settings)
    record = {"request_id": request_id, "rulebook_version": 1, "output_consumer": "person"}
    gap = {"case": "no arguments", "question": "What with no arguments?",
           "suggested_criterion": "Given none, when it runs, then it prints NOTHING"}  # fmt: skip
    answer = {"key": "gap:no arguments", "option": "My own answer", "text": OWN_GWT}
    fingerprint = record_fingerprint(RequestRecord.model_validate(record))
    session = {"request_id": request_id, "record": record, "step": "correction", "gaps": [gap],
               "rule_check_state": "ok", "rule_check_for": fingerprint,
               "question_answers": [answer]}  # fmt: skip
    _save_old_session(settings, request_id, session, STATUS_CLARIFICATION)
    return request_id


def three_questions_popup_closed_request(settings) -> str:
    """G16 Z6 (G16-3, G16-5): a session saved with 3 open gap questions, question 2 answered, the
    popup closed at question 2 (index 1), as G12/G13 wrote it. Plain SQL; not part of the pack."""
    request_id = confirmed_id(settings)
    record = {"request_id": request_id, "rulebook_version": 1, "output_consumer": "person"}
    gaps = [{"case": f"case {n}", "question": f"What for case {n}?",
             "suggested_criterion": f"Given case {n}, when it runs, then it prints {n}"}
            for n in (1, 2, 3)]  # fmt: skip
    answer = {"key": "gap:case 2", "option": "Use the suggested wording", "text": ""}
    fingerprint = record_fingerprint(RequestRecord.model_validate(record))
    session = {"request_id": request_id, "record": record, "step": "correction", "gaps": gaps,
               "rule_check_state": "ok", "rule_check_for": fingerprint,
               "question_answers": [answer], "popup_index": 1, "popup_open": False}  # fmt: skip
    _save_old_session(settings, request_id, session, STATUS_CLARIFICATION)
    return request_id


def stuck_impact_status(directory, updated: str = "2026-12-07T09:00:00") -> None:
    """G14 Z6 (I5): the job status file Upgrade H wrote for a report job that never ended: mode
    "impact", no `stage`, last heartbeat long ago. By plain JSON; not part of the pack."""
    status = {"started": "2026-12-07T08:50:00", "started_by": "admin-0001", "mode": "impact",
              "trigger": "Check impact", "build": 0, "step": 1, "done": 120, "total": 480,
              "step_started": "2026-12-07T08:50:00", "updated": updated, "error": ""}  # fmt: skip
    (directory / "da_index_job.json").write_text(json.dumps(status), encoding="utf-8")


def old_error_outcome() -> dict:
    """G15 Z6 (R1/R2): a test row saved before G15 for a test that ended in Error. It has the
    message and the traceback tail but no exception type and no frames. By plain JSON."""
    return {"name": "test_t6", "result": "error", "message": "INVALID INPUT",
            "traceback_tail": ["Traceback (most recent call last):",
                               '  File "<sandbox>/src/word_count_cli.py", line 14, in main',
                               "ValueError: INVALID INPUT"],
            "evidence": []}  # fmt: skip


def restore_picker_with_untested_edits(settings):
    """G15 Z6 (P2): a request at b_written with an edit no run has tested, and the Restore list
    open ("Pick the build to go back to."). Built through the Refine functions; no browser."""
    from agents import da_build_flow as flow
    from agents import da_refine_edit as edit
    from agents import da_refine_flow as rflow
    from tests.da_build_play import MODIFY
    from tests.da_refine_play import rev, written_request
    from tests.da_workspace_play import facts_of

    request_id, folder = written_request(settings)
    folder.edit(MODIFY, "# my own note\n" + folder.files[MODIFY])
    rflow.rescan(
        settings, request_id, facts_of(settings, request_id, folder),
        flow.get_revision(settings, request_id),
    )  # fmt: skip
    # open_restore refuses with no earlier build, so the list is opened by the same write it uses
    edit._set_restore(settings, request_id, rev(settings, request_id), -1, "", None)
    return request_id, folder


def passing_check_with_a_must_fix(settings, monkeypatch):
    """G15 Z6 (P1/P2): a build that ended NOT_PASSING with one Must fix, written to the folder,
    then an edit and a Check my edits whose tests all pass but whose review keeps the Must fix.
    Built through the flow functions with the fake Tester switch the smoke check uses."""
    from agents import da_build_agent as agent
    from agents import da_build_flow as flow
    from agents import da_build_loop as loop
    from agents import da_refine_flow as rflow
    from tests.da_build_play import MODIFY, ready_with_workspace
    from tests.da_workspace_play import facts_of

    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"review_must_fix_always"}))
    request_id, folder = ready_with_workspace(settings)
    flow.start_build(settings, request_id, 0)
    assert loop.run_build(settings, request_id) == "done"
    job = flow.prepare_write(settings, request_id, flow.get_revision(settings, request_id))
    flow.save_write(
        settings, request_id, folder.run_job(job), flow.get_revision(settings, request_id)
    )
    folder.edit(MODIFY, "# my own note\n" + folder.files[MODIFY])
    rflow.rescan(
        settings, request_id, facts_of(settings, request_id, folder),
        flow.get_revision(settings, request_id),
    )  # fmt: skip
    rflow.start_check(settings, request_id, flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id) == "done"
    return request_id, folder


def report_before_g26_without_code_tests(settings, monkeypatch) -> str:
    """G26 R5: a build whose requirement tests passed, with no code tests and no saved reason,
    the shape builds made before G26 left. Made through the flow with the code-tests reply
    refused and the reason blanked, because the saved rows cannot be edited."""
    from agents import da_build_flow as flow
    from agents import da_build_loop as loop
    from agents import da_code_tests as code_tests
    from tests.da_build_play import ready_with_workspace

    monkeypatch.setattr(code_tests, "scripted_code_tests_reply", lambda prompt, switches: "x = (")
    monkeypatch.setattr(loop, "code_tests_reason", lambda problems: "")
    request_id, _folder = ready_with_workspace(settings)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id)
    return request_id


def old_handoff_state(step: str) -> dict:
    """G17 Z6 (G17-19): a Handoff state as G9 to G16 saved it, at one of the four steps G17 stops
    writing or re-reads (`h_start`, `h_blocked_findings`, `h_checking`, `h_blocked_folder`). By
    plain JSON; not part of the pack (its size is pinned)."""
    state = {"request_id": "CVDA-2026-0001", "step": step, "revision": 2}
    if step == "h_blocked_findings":
        state["blockers"] = [
            {"kind": "should_fix", "finding_id": "F-1", "text": "F-1 (Should fix) is still open."}
        ]
    if step == "h_blocked_folder":
        state["checks"] = [{"path": "src/made_up.py", "result": "changed"}]
    return state


def old_choices_approach_state(request_id: str) -> dict:
    """G17 Z6 (G17-19): an Approach state at `choices` with two pending design choices and none of
    the G17 draft fields, as G16 and older wrote it. By plain JSON."""
    first = {"question": "Where does it live?", "impact": "Changes the file list.",
             "options": ["Put it in the existing module", "Make a new module"]}
    second = {"question": "Which sheets are read?", "impact": "Decides hidden sheets.",
              "options": ["Visible sheets only", "All sheets"]}  # fmt: skip
    return {"request_id": request_id, "step": "choices", "pending_choices": [first, second]}


def old_checkpoint_refine_state(request_id: str) -> dict:
    """G24 (G24-10): a Refine state saved at the v2 checkpoint in the numbered-button days (G9 F5):
    one conflict and one gap, none of the later fields (check_failed, check_advice). By plain JSON.
    G24 added no field, so the card must read it as it stands."""
    conflict = {"criterion": "AC-2", "rule": "CV-PY-003", "why": "Not plain", "fix": "Given x"}
    gap = {"case": "empty file uploaded", "question": "What then?", "suggested_criterion": ""}
    record = {"request_id": request_id, "rulebook_version": 1}
    return {
        "request_id": request_id, "step": "req_checkpoint", "pending_record": record,
        "check_conflicts": [conflict], "check_gaps": [gap],
    }  # fmt: skip


def old_must_fix_on_fyi_rule_request(settings) -> str:
    """G27 (old-data row): a review saved before G27 holds a Must fix that cites CV-PY-001, a rule
    now at FYI/Should fix. G27 caps only new findings, so it must read back as saved. Saved with
    the review insert (the old shape is the same). It is a row of the pack (Gian, issue 191)."""
    from db_table_functions.db_tbl_da_build import ensure_build_tables
    from db_table_functions.db_tbl_da_tester import insert_review
    from pydantic_classes.da_tester_models import Finding, ReviewRecord
    from tests.da_build_play import ready_with_workspace

    request_id = ready_with_workspace(settings)[0]
    old = Finding(
        finding_id="F-1", check=5, severity="must_fix", file="src/a.py", line=3,
        quote="x = 1", cites="CV-PY-001", message="Old finding.",
    )  # fmt: skip
    review = ReviewRecord(
        request_id=request_id, build_number=1, round=1, review_number=1, findings=[old]
    )
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)
        insert_review(conn, review, T0)
    return request_id


def build_old_data_pack(settings) -> dict[str, str]:
    """Label -> request ID for every request in the pack (rulebook versions are added last)."""
    pack = _requests_of_the_pack(settings)
    add_old_rulebook_versions(settings)
    return pack  # add_approved_libraries_version is called by its own test: G12 pins 3 versions


def _requests_of_the_pack(settings) -> dict[str, str]:
    return {
        "old_button_session": old_button_session_request(settings),
        "old_decision_session": old_decision_session_request(settings),
        "old_conflict_session": old_conflict_session_request(settings),
        "duplicate_advice_session": duplicate_advice_session_request(settings),
        "locked_for_nobody": locked_for_nobody_request(settings),
        "plain_options": plain_option_approach_request(settings),
        "long_snippets": long_snippet_request(settings),
        "missing_kind": missing_kind_request(settings),
        "must_fix_on_fyi_rule": old_must_fix_on_fyi_rule_request(settings),
        **status_requests(settings),
    }
