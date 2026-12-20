"""Proves Phases 0 to 9 work end to end (27, 28: Refine lanes; 29, 30: Enhance and switch offer).

Run: .venv\\Scripts\\python src\\da_smoke_check.py
"""

import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from flask import Flask, session

from agents import da_approach_flow as approach
from agents import da_build_agent as build_agent
from agents import da_build_flow as build
from agents import da_build_loop as build_loop
from agents import da_enhance_flow as enhance_flow
from agents import da_handoff_flow as handoff
from agents import da_refine_actions as refine_actions
from agents import da_refine_bug as refine_bug
from agents import da_refine_lanes as refine_lanes
from agents import da_refine_revision as refine_revision
from agents import da_safety_net_flow as net_flow
from agents import da_senior_actions as senior
from agents import da_tester_flow as tester_flow
from agents import da_workspace_flow as workspace
from agents.da_admin_catalog import queue_rows, resolve_row
from agents.da_admin_cited import cited_counts
from agents.da_admin_diff import diff_rulebooks
from agents.da_admin_forms import RESULT_SAVED, save_from_form
from agents.da_admin_metrics import WINDOW_ALL, health_report
from agents.da_admin_overview import build_overview
from agents.da_discover_flow import confirm_discovery, start_discovery
from agents.da_inbox import inbox_rows
from agents.da_llm_client import LLMClient, LLMClientError, get_llm_client
from agents.da_search_index import FakeSearchIndex, IndexData, IndexPiece, search_safely
from agents.da_senior_actions import get_chat_lock
from agents.da_understand_flow import (
    ALWAYS_VISIBLE,
    PROCEED_OPTION,
    choose_option,
    create_understand_request,
    set_functions_in_scope,
    submit_form,
)
from configs.da_config import DEFAULT_ENV_FILE, ConfigError, Settings, load_settings
from da_llm_ping import ping
from da_load_starter_rulebook import load_starter_rulebook
from db_table_functions.da_db import DatabaseBusyError, open_db
from db_table_functions.db_tbl_da_audit import add_audit_event, list_audit_events
from db_table_functions.db_tbl_da_build import ensure_build_tables, read_rounds
from db_table_functions.db_tbl_da_enhance import (
    add_unassigned,
    read_enhance_state,
    read_safety_nets,
)
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_requests import (
    create_request,
    get_rulebook_for_request,
    read_request,
)
from db_table_functions.db_tbl_da_rulebook import (
    SEED_RULEBOOK_FILE,
    RulebookError,
    get_active_version,
    get_version,
    list_versions,
    load_rulebook_file,
    next_rule_id,
    publish_first_version,
    restore_version,
    save_new_version,
)
from db_table_functions.db_tbl_da_understand import (
    UnderstandError,
    get_confirmed_record,
    get_session,
    list_messages,
)
from pydantic_classes.da_build_models import LABEL_WITH_WARNINGS
from pydantic_classes.da_discovery_models import SearchFilters
from pydantic_classes.da_models import (
    STATUS_CONFIRMED,
    STATUS_DISCOVERY_CONFIRMED,
    STATUS_READY_TO_BUILD,
    StatusMoveError,
)
from pydantic_classes.da_rulebook_models import Rulebook
from pydantic_classes.da_workspace_models import FileFact
from web.da_fake_browser_folder import FakeBrowserFolder
from web.da_fake_onprem_server import running_fake_onprem_server

SAMPLE_TITLE = "Smoke check: sample change to a made-up loan program"
SAMPLE_DEVELOPER = "dev-0001"
SAMPLE_ADMIN = "admin-0001"
SAMPLE_PROMPT = "Say hello to the Developer Assistant team in one sentence."
CHANGED_RULE_ID = "CV-PY-002"

# The made-up Excel example from the demo. The fake script ignores the text, but the
# answers are still checked (secrets, length) and saved in the chat like real ones.
SAMPLE_FIRST_MESSAGE = "Users keep asking if they can upload Excel files. Can we support that?"
SAMPLE_ANSWERS = (
    "Yes. Teams keep inventories in Excel and convert them to PDF before uploading.",
    "The upload screen only accepts PDF and DOCX. Excel files are rejected.",
    "Validate the Excel file, extract the worksheets, and pass them into ingestion.",
    ".xlsx workbooks in, the normal ingestion format out. Reject empty or corrupted files.",
)
SAMPLE_REFERENCE = "Use the existing PDF processing as a reference."
SAMPLE_ONPREM_MODEL = "fake-qwen"
SAMPLE_CASE = "A workbook where every visible sheet is empty should be rejected as empty."
# The line every Tester test-plan prompt carries (see agents/da_tester_agent.py).
TESTER_MARKER = "Task: write a test plan"
ENHANCE_TARGET = "src/agents/limits_expiry_report.py"  # the made-up program under src/data
ENHANCE_ANSWERS = (
    "It shows the date.", "Show the month name.", "Keep it", "Date in, text out.", "",
)
_ENHANCE_PIECE = IndexPiece(
    piece_no=0, path=ENHANCE_TARGET, symbol="format_expiry", line_start=1, kind="code",
    language="python", snippet="def format_expiry(day): date text",
)
EXPECTED_CRITERIA = 7 # the fake script's six criteria plus the one the hidden-sheet decision adds


@contextmanager
def _signed_in_test_account():
    """A fake page request whose session holds a test Admin (the test switch stays off)."""
    app = Flask("da_smoke")
    app.secret_key = "smoke-check-only"
    with app.test_request_context("/"):
        session.update({"lan_id": SAMPLE_DEVELOPER, "name": "Smoke Tester", "role": "Admin"})
        yield


def run_smoke_check(settings: Settings) -> int:
    """Print the Phase 0, 1 and 2A checks. Return 0 if all passed, 1 if one stopped."""
    print(f"1. Active AI provider: {settings.llm_provider}")
    try:
        # Set up the AI client first, so a setup problem stops us before anything is saved.
        client = get_llm_client("generator", settings)

        # Rulebook versions can never be deleted, so the smoke check works in a throwaway
        # database and never touches DA_DB_PATH. Cleanup errors are not ignored: if Windows
        # still had the file open, we want to hear about it.
        # G29: the app needs a signed-in person; the check signs a test Admin in for its whole run.
        with TemporaryDirectory(prefix="da_smoke_") as folder, _signed_in_test_account():
            _run_steps(Path(folder) / "smoke_check.db", settings, client)
            # A second, empty database, so the loader in item 9 has nothing published yet.
            _run_understand_steps(Path(folder) / "smoke_understand.db", settings)
            # The same database: item 9 already published the rulebook there.
            _run_onprem_steps(Path(folder) / "smoke_understand.db", settings)
            _run_discover_steps(Path(folder) / "smoke_understand.db", settings)
            _run_reveal_step(Path(folder) / "smoke_understand.db", settings)
            _run_approach_steps(Path(folder) / "smoke_understand.db", settings)
            _run_admin_steps(Path(folder) / "smoke_admin.db")
            _run_code_index_step(Path(folder))
            _run_rule_impact_step(Path(folder) / "smoke_admin.db", Path(folder))
            _run_arch_step()
    except (
        ConfigError,
        LLMClientError,
        RulebookError,
        DatabaseBusyError,
        UnderstandError,
        StatusMoveError,
    ) as error:
        print(f"Smoke check stopped: {error}")
        return 1

    print("Smoke check passed.")
    return 0


def _run_steps(db_path: Path, settings: Settings, client: LLMClient) -> None:
    # A request now needs a published rulebook, so v1 is published first and reported in item 5.
    seed = load_rulebook_file(SEED_RULEBOOK_FILE)
    v1 = publish_first_version(db_path, seed, SAMPLE_ADMIN, "Starter rulebook from the seed file")

    request = create_request(db_path, SAMPLE_TITLE, SAMPLE_DEVELOPER)
    print(f"2. New request created: {request.request_id} (status {request.status})")

    add_audit_event(db_path, request.request_id, "developer", "request_created")
    add_audit_event(
        db_path,
        request.request_id,
        "system",
        "smoke_check_ran",
        {"provider": settings.llm_provider},
    )
    events = list_audit_events(db_path, request.request_id)
    print(f"3. Audit events recorded for {request.request_id}: {len(events)}")
    for event in events:
        when = f"{event.timestamp:%Y-%m-%d %H:%M:%S} UTC"
        print(f"   - {when}  {event.actor}  {event.event_type}")

    reply = client.complete(SAMPLE_PROMPT)
    print(f"4. AI reply from {reply.provider} ({reply.model}): {reply.text}")

    print(f"5. Rulebook v{v1.version_number} published from the seed file by {v1.saved_by}")
    pinned = get_rulebook_for_request(db_path, request.request_id)
    print(f"6. Request {request.request_id} is pinned to v{pinned.version_number}")

    v2 = save_new_version(
        db_path,
        _with_stricter_rule(v1.rulebook, CHANGED_RULE_ID),
        v1.version_number,
        SAMPLE_ADMIN,
        f"Make {CHANGED_RULE_ID} a must fix",
    )
    pinned = get_rulebook_for_request(db_path, request.request_id)
    print(
        f"7. v{v2.version_number} saved with {CHANGED_RULE_ID} changed to must_fix; "
        f"request is still pinned to v{pinned.version_number}"
    )

    v3 = restore_version(db_path, v1.version_number, SAMPLE_ADMIN)
    listed = ", ".join(f"v{version.version_number}" for version in list_versions(db_path))
    print(
        f'8. v{v1.version_number} restored as v{v3.version_number} ("{v3.change_note}"); '
        f"versions, newest first: {listed}"
    )


def _run_admin_steps(db_path: Path) -> None:
    """Phase 11a: the Admin console's own functions, no screen (items 31 to 33)."""
    seed = load_rulebook_file(SEED_RULEBOOK_FILE)
    v1 = publish_first_version(db_path, seed, SAMPLE_ADMIN, "Starter rulebook from the seed file")
    result = save_from_form(
        db_path, "build", {"build_max_rounds": "4"}, v1.version_number, SAMPLE_ADMIN, "More rounds"
    )
    if result.kind != RESULT_SAVED:
        raise RulebookError(f"The Build and test form did not save: {result.kind}")
    print(f"31. Build and test form saved v{result.version_number} (build_max_rounds 4)")

    restored = restore_version(db_path, v1.version_number, SAMPLE_ADMIN)
    print(
        f'32. v{v1.version_number} restored as v{restored.version_number} '
        f'("{restored.change_note}")'
    )

    v2 = get_version(db_path, result.version_number)
    changes = diff_rulebooks(v1.rulebook, v2.rulebook)
    if changes.paths != ["policy.build_max_rounds"]:
        raise RulebookError(f"Expected one changed path, got {changes.paths}")
    print(f"33. What changed v1 to v2: {', '.join(changes.paths)}")
    _run_admin_11b_steps(db_path)


def _run_admin_11b_steps(db_path: Path) -> None:
    """Phase 11b: a rule through the form functions, Cited counts, one queue row (34 to 36)."""
    active = get_active_version(db_path)
    rows = [r.model_dump() for r in active.rulebook.rules if r.kind == "ui_convention"]
    new_id = next_rule_id(db_path, "ui_convention")
    rows.append(
        {
            "rule_id": new_id,
            "title": "Show amounts with two decimals",
            "tags": ["amounts"],
            "severity": "fyi",
            "why": "Made-up smoke rule: amounts are read faster with a fixed look.",
            "good_example": "1,250.00",
            "bad_example": "1250",
            "source": "Smoke check",
        }
    )
    saved = save_from_form(
        db_path, "ui", {"rules": rows}, active.version_number, SAMPLE_ADMIN, "Smoke rule"
    )
    if saved.kind != RESULT_SAVED:
        raise RulebookError(f"The UI standards form did not save: {saved.kind}")
    print(f"34. UI rule {new_id} added through the form, saved as v{saved.version_number}")

    print(f"35. Cited counts read from the findings table: {len(cited_counts(db_path))} rule(s)")

    request = create_request(db_path, SAMPLE_TITLE, SAMPLE_DEVELOPER)
    capability = get_active_version(db_path).rulebook.policy.capabilities[0].name
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        add_unassigned(
            conn, "src/x/smoke_new.py", capability, request.request_id, datetime.now(UTC)
        )
    # admins_file and admin_ids: the Overview now reads the Admin list (G29 A-10)
    admin_settings = SimpleNamespace(db_path=db_path, admins_file=None, admin_ids=())
    row = next(r for r in queue_rows(admin_settings) if r.path == "src/x/smoke_new.py")
    result = resolve_row(admin_settings, row.unassigned_id, "confirmed", capability, SAMPLE_ADMIN)
    if result.kind != "resolved" or queue_rows(admin_settings):
        raise RulebookError("The Unassigned queue row was not closed.")
    print(f"36. Unassigned row {row.path} confirmed by {SAMPLE_ADMIN}")
    _run_admin_11c_steps(db_path, admin_settings)


def _run_admin_11c_steps(db_path: Path, admin_settings) -> None:
    """Phase 11c: Repository form, Overview and health numbers, all plain code (37 to 39)."""
    active = get_active_version(db_path)
    policy = active.rulebook.policy
    form = {"workspace_max_file_kb": str(policy.workspace_max_file_kb + 1)}
    saved = save_from_form(db_path, "repo", form, active.version_number, SAMPLE_ADMIN, "Smoke repo")
    if saved.kind != RESULT_SAVED:
        raise RulebookError(f"The Repository form did not save: {saved.kind}")
    print(f"37. Repository form saved v{saved.version_number}")

    overview = build_overview(admin_settings)
    print(
        f"38. Overview: {len(overview.areas)} areas, "
        f"{len(overview.attention)} line(s) in Needs attention"
    )

    report = health_report(db_path, WINDOW_ALL)
    print(f"39. Health numbers: requests {report.requests.text}; handoffs {report.handoffs.text}")


def _run_rule_impact_step(db_path: Path, folder: Path) -> None:
    """Item 41 (Upgrade H): a rule draft is published as a new version and a report PDF is made
    from fake data. No AI, no network; the audit goes to the throwaway folder."""
    from agents.da_rule_draft import write_draft
    from agents.da_rule_impact_pdf import build_pdf
    from agents.da_rule_publish import KIND_PUBLISHED, publish_draft

    active = get_active_version(db_path)
    rulebook = _with_stricter_rule(active.rulebook, CHANGED_RULE_ID)
    write_draft(db_path, rulebook, active.version_number, "ui", "Smoke draft", SAMPLE_ADMIN)
    published = publish_draft(db_path, SAMPLE_ADMIN, "ready", audit_dir=folder / "impact_audit")
    report = {
        "draft_id": "SMOKE", "base_version": active.version_number, "user": SAMPLE_ADMIN,
        "when": "today", "changes": [], "rows": [], "open_requests": [],
        "estimate": {"modules": 0, "lines": 0, "hours": 0, "ai_rounds": 0, "high": 0},
        "coverage_lines": [], "not_checked": [],
    }  # fmt: skip
    pdf = build_pdf(report)
    if published.kind != KIND_PUBLISHED or not pdf.startswith(b"%PDF"):
        raise RulebookError(f"The rule publish check failed: {published.kind} {published.message}")
    print(f"41. Rule draft published as v{published.version_number}; report PDF {len(pdf)} bytes")


def _run_arch_step() -> None:
    """Item 42 (Upgrade I): the made-up Harbour Loans map passes the SVG check, its rules have no
    problems and the map route is registered. No AI, no network."""
    from flask import Flask

    from agents.da_arch_demo import DEMO_RULES, DEMO_SVG
    from agents.da_arch_map import check_svg, find_arch_problems, rules_text
    from web.da_charter_map_route import register_charter_map_route

    server = Flask("smoke_arch")
    register_charter_map_route(server)
    refusal = check_svg(DEMO_SVG.encode("utf-8"))
    problems = find_arch_problems(DEMO_RULES)
    routes = [rule.rule for rule in server.url_map.iter_rules()]
    if refusal or problems or not rules_text(DEMO_RULES) or not any("/map/" in r for r in routes):
        raise RulebookError(f"The architecture check failed: {refusal} {problems} {routes}")
    print("42. Architecture demo map and rules pass; the map route is registered")


def _run_code_index_step(folder: Path) -> None:
    """Item 40 (fix B1, I6): build a tiny real index from a made-up folder with the fake
    embedder, then one exact and one meaning search. No AI, no network."""
    from agents.da_code_index import FakeEmbedder
    from agents.da_search_index import CodeVisionSearchIndex
    from da_build_code_index import build_index

    source, out = folder / "index_source", folder / "index_out"
    source.mkdir()
    # The last function is about 1,800 characters: the loader must accept pieces over 500 (fix G8).
    long_body = "".join(f"    step_{n} = {n} * 2  # made-up filler line\n" for n in range(40))
    (source / "loans.py").write_text(
        "def validate_excel_upload():\n    return 1\n\ndef compute_rate():\n    return 2\n\n"
        f"def long_example():\n{long_body}    return 3\n",
        encoding="utf-8",
    )
    summary = build_index(source, out, FakeEmbedder(), say=lambda _text: None)
    index = CodeVisionSearchIndex(FakeEmbedder(), out)
    exact = index.search("validate excel", "exact", SearchFilters(), 3)
    meaning = index.search(
        "loans.py compute_rate\ndef compute_rate():\n    return 2", "meaning", SearchFilters(), 3
    )
    if not summary.saved or not exact or not meaning or meaning[0].symbol != "compute_rate":
        raise UnderstandError(f"The code index check failed: {summary.message}")
    print(
        f"40. Code index built from a made-up folder ({summary.count} pieces); exact search "
        f"found {exact[0].symbol}, meaning search found {meaning[0].symbol}"
    )


def _run_understand_steps(db_path: Path, settings: Settings) -> None:
    first = load_starter_rulebook(db_path)
    second = load_starter_rulebook(db_path)
    print(f"9. Loader: {first} Second run: {second}")

    # Always the fake script, whatever the provider, so the smoke check never needs an AI.
    demo = replace(settings, llm_provider="fake", db_path=db_path)
    view = create_understand_request(demo, SAMPLE_FIRST_MESSAGE, developer_id=SAMPLE_DEVELOPER)
    request_id = view.request.request_id
    print(f"10. Request {request_id} created (status {view.request.status})")
    view = submit_form(demo, request_id, [*SAMPLE_ANSWERS, SAMPLE_REFERENCE], view.revision)
    print(f"    - 4-box form submitted: status {view.request.status}")

    decision = view.prompt
    asked_status = view.request.status
    choice = view.choices[0]
    view = choose_option(demo, request_id, choice, view.revision)
    print(
        f'11. Decision asked: "{decision}" (status {asked_status}); '
        f'chose "{choice}" (status {view.request.status})'
    )

    view = choose_option(demo, request_id, PROCEED_OPTION, view.revision)
    criteria = get_confirmed_record(db_path, request_id).acceptance_criteria
    if view.request.status != STATUS_CONFIRMED or len(criteria) != EXPECTED_CRITERIA:
        raise UnderstandError(
            f"Expected {EXPECTED_CRITERIA} criteria at {STATUS_CONFIRMED}, got {len(criteria)} "
            f"at {view.request.status}."
        )
    print(
        f"12. Confirmed as record v{view.request.version} (status {view.request.status}) "
        f"with {len(criteria)} acceptance criteria; "
        f"editing v1 was refused: {_try_to_edit_record(db_path, request_id)}"
    )


def _run_onprem_steps(db_path: Path, settings: Settings) -> None:
    """Items 13 and 14: the onprem provider against the pretend server on this computer only.

    Always the pretend server, whatever provider is set, so the smoke check never calls a real AI.
    """
    with running_fake_onprem_server() as server:
        onprem = replace(
            settings,
            llm_provider="onprem",
            onprem_url=server.url,
            onprem_model=SAMPLE_ONPREM_MODEL,
            onprem_api_key="",
            onprem_verify=True,
            db_path=db_path,
        )
        result = ping(onprem)
        if not result.ok:
            raise LLMClientError(f"The ping to the pretend server failed: {result.error}")
        print(
            f"13. Ping with onprem against the pretend server: OK in {result.seconds:.2f} seconds "
            f"(model {result.model}, server {result.host})"
        )

        view = create_understand_request(
            onprem, SAMPLE_FIRST_MESSAGE, developer_id=SAMPLE_DEVELOPER
        )
        request_id = view.request.request_id
        view = submit_form(onprem, request_id, [*SAMPLE_ANSWERS, SAMPLE_REFERENCE], view.revision)
        view = choose_option(onprem, request_id, view.choices[0], view.revision)
        view = choose_option(onprem, request_id, PROCEED_OPTION, view.revision)
    if view.request.status != STATUS_CONFIRMED:
        raise UnderstandError(f"The onprem conversation ended at {view.request.status}.")
    print(
        f"14. Conversation with onprem against the pretend server: {request_id} reached "
        f"{view.request.status} as record v{view.request.version}"
    )


def _run_discover_steps(db_path: Path, settings: Settings) -> None:
    """Items 15 to 17: Discover (Phase 3), always with the pretend index and pretend AI."""
    index = FakeSearchIndex.from_file()
    filters = SearchFilters()
    exact, _ = search_safely(index, "check upload file type", "exact", filters, 5)
    meaning, _ = search_safely(index, "parse pages", "meaning", filters, 5)
    # Open filters make the index return the flagged pieces, so our own filter has work to do.
    open_filters = SearchFilters(include_deprecated=True, include_restricted=True)
    _, dropped = search_safely(index, "legacy payroll sample settings", "exact", open_filters, 30)
    if not exact or not meaning or dropped < 3:
        raise UnderstandError("The pretend index or its safety filter did not work as expected.")
    print(
        f"15. Pretend index loaded; exact search found {exact[0].symbol}, meaning search found "
        f"{meaning[0].symbol}; the safety filter dropped {dropped} deprecated, restricted or "
        ".env-like hits"
    )

    demo = replace(settings, llm_provider="fake", db_path=db_path)
    request_id = _confirmed_request(demo)
    before = get_confirmed_record(db_path, request_id)
    view = start_discovery(demo, request_id, 0)
    found = f"{view.request.status} ({view.result.summary_source} summary)"
    view = confirm_discovery(demo, request_id, view.revision)
    if view.request.status != STATUS_DISCOVERY_CONFIRMED:
        raise UnderstandError(f"Discover ended at {view.request.status}.")
    unchanged = get_confirmed_record(db_path, request_id) == before
    print(
        f"16. {request_id}: Discover reached {found}, then {view.request.status}; "
        f"record v1 unchanged: {unchanged}"
    )

    with running_fake_onprem_server("bad-json") as server:
        bad = replace(
            demo,
            llm_provider="onprem",
            onprem_url=server.url,
            onprem_model=SAMPLE_ONPREM_MODEL,
        )
        request_id = _confirmed_request(bad)
        view = start_discovery(bad, request_id, 0)
    print(
        f"17. With the pretend server in bad-json mode, {request_id} fell back to plain results "
        f"(summary source: {view.result.summary_source}) and still reached {view.request.status}"
    )


def _run_reveal_step(db_path: Path, settings: Settings) -> None:
    """Item 18 (W5, U8): the Summary shows nothing of the form until Submit, then all the fields
    the form answered at once."""
    demo = replace(settings, llm_provider="fake", db_path=db_path)
    view = create_understand_request(demo, SAMPLE_FIRST_MESSAGE, developer_id=SAMPLE_DEVELOPER)
    before = [name for name in view.visible_fields if name not in ALWAYS_VISIBLE]
    view = submit_form(demo, view.request.request_id, [*SAMPLE_ANSWERS, ""], view.revision)
    revealed = [name for name in view.visible_fields if name not in ALWAYS_VISIBLE]
    if before or "objective" not in revealed or "inputs" not in revealed:
        raise UnderstandError(f"Before Submit {before}; after Submit {revealed}.")
    print(
        f"18. Before Submit the Summary shows no form field; after it, all {len(revealed)} at once"
    )


def _run_approach_steps(db_path: Path, settings: Settings) -> None:
    """Items 19 to 21: Approach (Phase 4) from DISCOVERY_CONFIRMED to READY_TO_BUILD, first with
    the fake provider and then with the onprem provider against the pretend server."""
    demo = replace(settings, llm_provider="fake", db_path=db_path)
    request_id = _discovery_confirmed_request(demo)
    view = _run_approach(demo, request_id)
    fake_request_id = request_id
    print(
        f"19. {request_id}: Approach with the fake provider reached {view.request.status}: "
        f"{len(view.approach.plan.files)} code files, {len(view.plan.cases)} test cases "
        f"({view.developer_case_count} yours), gate {_ticks(view)}"
    )

    with running_fake_onprem_server() as server:
        onprem = replace(
            settings,
            llm_provider="onprem",
            onprem_url=server.url,
            onprem_model=SAMPLE_ONPREM_MODEL,
            onprem_api_key="",
            onprem_verify=True,
            db_path=db_path,
        )
        request_id = _discovery_confirmed_request(demo)
        view = _run_approach(onprem, request_id)
        sent = [call["body"]["messages"][-1]["content"] for call in server.seen]
    print(
        f"20. {request_id}: Approach with onprem against the pretend server reached "
        f"{view.request.status}, gate {_ticks(view)}"
    )

    prompt = next(text for text in sent if TESTER_MARKER in text)
    planned = [item.path for item in view.approach.plan.files]
    criteria = [criterion.id for criterion in view.record.acceptance_criteria]
    if not all(name in prompt for name in criteria) or any(path in prompt for path in planned):
        raise UnderstandError("The Tester's prompt must hold the criteria and not the file plan.")
    print(
        f"21. The Tester's prompt held all {len(criteria)} criteria and none of the "
        f"{len(planned)} planned file paths"
    )
    folder = _run_workspace_steps(demo, fake_request_id)
    _run_build_steps(demo, fake_request_id, folder)
    _run_dispute_steps(demo)
    _run_enhance_steps(demo)


def _run_enhance_steps(settings: Settings) -> None:
    """Items 29 and 30 (Phase 9): card 2 from Find to READY_FOR_REVIEW on a made-up program, then
    a card 1 request that gets the switch offer. The AI is the fake provider, the main source is
    the made-up folder under src/data, the sandbox is the real one."""
    index = FakeSearchIndex(
        IndexData(build_id="smoke", built_at="", pieces=(_ENHANCE_PIECE,))
    )
    text = (settings.fake_main_dir / ENHANCE_TARGET).read_text(encoding="utf-8")
    request_id = _enhance_record_confirmed(settings, index, text)
    view = start_discovery(settings, request_id, 0)
    confirm_discovery(settings, request_id, view.revision)
    net_revision = _enhance_revision(settings, request_id)
    net_flow.run_safety_net(settings, request_id, net_revision)
    net_flow.accept_safety_net(settings, request_id, _enhance_revision(settings, request_id))
    nets = _read_nets(settings, request_id)
    view = approach.start_approach(settings, request_id, 0)
    while view.step == "choices":
        option = view.buttons[0][1]
        view = approach.choose_design_option(settings, request_id, option, view.revision)
    view = approach.accept_approach(settings, request_id, view.revision)
    view = approach.accept_test_plan(settings, request_id, view.revision)
    if view.request.status != STATUS_READY_TO_BUILD:
        raise UnderstandError(f"The Enhance approach ended at {view.request.status}.")

    wview = workspace.get_workspace_view(settings, request_id)
    folder = _pretend_codevision_folder(wview)
    folder.files[ENHANCE_TARGET] = text
    facts = folder.facts(wview.planned_paths, wview.markers, request_id, wview.max_file_kb)
    judged = workspace.judge_facts(settings, request_id, facts, wview.revision)
    if judged.job is None:
        raise UnderstandError(f"The folder check was blocked: {judged.view.check.blockers[0].text}")
    workspace.save_check(settings, request_id, facts, folder.run_job(judged.job), wview.revision)
    _run_build_steps_enhance(settings, request_id, folder)
    shown = tester_flow.get_build_view(settings, request_id)
    print(
        f"29. Enhance: {request_id} found {ENHANCE_TARGET}, passed the freshness check, kept "
        f"{len(nets[-1].net.cases)} safety-net cases, and build {shown.run.build_number} ended as "
        f"{shown.request_status}"
    )

    card_1 = create_understand_request(
        settings, "limits_expiry_report is wrong", developer_id=SAMPLE_DEVELOPER
    )
    offer = enhance_flow.maybe_offer_switch(settings, card_1.request.request_id, index=index)
    if offer is None or offer.path != ENHANCE_TARGET:
        raise UnderstandError("Card 1 got no switch offer for a program that exists.")
    print(f"30. Card 1 request {card_1.request.request_id} was offered a switch to {offer.path}")


def _enhance_record_confirmed(settings: Settings, index, text: str) -> str:
    started = enhance_flow.start_enhance_request(settings)
    found = enhance_flow.find_program(
        settings, started.request_id, "limits_expiry_report", started.revision, index=index
    )
    done = enhance_flow.confirm_targets(
        settings, found.request_id, [ENHANCE_TARGET], {}, found.revision
    )
    fact = FileFact(path=ENHANCE_TARGET, exists=True, parent_exists=True, text=text)
    fresh = enhance_flow.run_freshness(settings, done.request_id, [fact], done.revision)
    if fresh.step != "e_fresh":
        raise UnderstandError(f"The freshness check ended at {fresh.step}.")
    request_id = fresh.request_id
    enhance_flow.start_understand(settings, request_id, fresh.revision)
    session = get_session(settings.db_path, request_id)
    view = submit_form(settings, request_id, list(ENHANCE_ANSWERS), session.revision)
    view = choose_option(settings, request_id, view.choices[0], view.revision)
    # The scripted edit changes ExpiryReport.build_line, so that is the function in scope.
    view = set_functions_in_scope(settings, request_id, ["ExpiryReport.build_line"], view.revision)
    view = choose_option(settings, request_id, PROCEED_OPTION, view.revision)
    if view.request.status != STATUS_CONFIRMED:
        raise UnderstandError(f"The Enhance conversation ended at {view.request.status}.")
    return request_id


def _enhance_revision(settings: Settings, request_id: str) -> int:
    with open_db(settings.db_path) as conn:
        return read_enhance_state(conn, request_id).revision


def _read_nets(settings: Settings, request_id: str):
    with open_db(settings.db_path) as conn:
        return read_safety_nets(conn, request_id)


def _run_build_steps_enhance(
    settings: Settings, request_id: str, folder: FakeBrowserFolder
) -> None:
    wview = workspace.get_workspace_view(settings, request_id)
    facts = folder.facts(wview.planned_paths, wview.markers, request_id, wview.max_file_kb)
    build.start_build(settings, request_id, build.get_revision(settings, request_id), facts=facts)
    outcome = build_loop.run_build(settings, request_id)
    shown = tester_flow.get_build_view(settings, request_id)
    if outcome != "done" or shown.request_status != "READY_FOR_REVIEW":
        raise UnderstandError(
            f"The Enhance build ended as {outcome} at {shown.state.step}, status "
            f"{shown.request_status}: {shown.banner_text} "
            f"{[m.text for m in list_messages(settings.db_path, request_id)][-1:]} "
            f"{_why_a_build_failed(settings, request_id)}"
        )


def _check_workspace(settings: Settings, request_id: str):
    """The folder check of a request at READY_TO_BUILD against a pretend browser folder. Returns
    the folder and the workspace view at ws_ready."""
    view = workspace.get_workspace_view(settings, request_id)
    folder = _pretend_codevision_folder(view)
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    judgement = workspace.judge_facts(settings, request_id, facts, view.revision)
    if judgement.job is None:
        blocker = judgement.view.check.blockers[0]
        raise UnderstandError(f"The pretend folder was blocked: {blocker.text}")
    report = folder.run_job(judgement.job)
    view = workspace.save_check(settings, request_id, facts, report, view.revision)
    if view.step != "ws_ready" or view.request.status != STATUS_READY_TO_BUILD:
        raise UnderstandError(f"The workspace ended at {view.step}.")
    if any(path.startswith("tests/") for path in folder.files):
        raise UnderstandError("The check wrote a tests folder. It must write nothing.")
    return folder, view


def _run_workspace_steps(settings: Settings, request_id: str) -> FakeBrowserFolder:
    """Items 22 and 23: the Workspace (Phase 5) with a pretend browser folder. It goes from
    READY_TO_BUILD to ws_ready, then a re-scan finds one file the developer changed."""
    folder, view = _check_workspace(settings, request_id)
    print(
        f"22. {request_id}: workspace ready in folder {view.folder_name}: "
        f"{len([r for r in view.rows if r.baseline_at])} baselines taken, nothing written "
        "(tests stay in the app)"
    )

    edited = next(row.path for row in view.rows if row.action == "modify")
    folder.edit(edited, folder.files[edited] + "# changed by the developer\n")
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    view = workspace.rescan(settings, request_id, facts, view.revision)
    changed = [row.path for row in view.rows if row.status == "Changed by you"]
    still_ready = view.step == "ws_ready" and view.request.status == STATUS_READY_TO_BUILD
    if changed != [edited] or not still_ready:
        raise UnderstandError(f"The re-scan listed {changed}, not {[edited]}.")
    print(f"23. Re-scan found 1 file changed by the developer ({edited}); the step stays ws_ready")
    return folder


def _run_build_steps(settings: Settings, request_id: str, folder: FakeBrowserFolder) -> None:
    """Items 24 and 25: the Build + test loop (Phase 6) with the fake provider, the REAL sandbox
    (a separate Python process on the made-up reference folder) and the pretend browser folder.
    It goes from ws_ready through BUILDING to READY_FOR_REVIEW, then writes the code files."""
    view = workspace.get_workspace_view(settings, request_id)
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    build.start_build(settings, request_id, build.get_revision(settings, request_id), facts=facts)
    outcome = build_loop.run_build(settings, request_id)
    shown = tester_flow.get_build_view(settings, request_id)
    if outcome != "done" or shown.request_status != "READY_FOR_REVIEW" or shown.run is None:
        raise UnderstandError(
            f"The build ended as {outcome} at {shown.state.step}: {shown.banner_text}"
        )
    print(
        f"24. {request_id}: build {shown.run.build_number} reached READY_FOR_REVIEW "
        f"({shown.label}) in {shown.run.rounds_used} rounds, "
        f"{shown.tests_passing} frozen tests passing"
    )
    _check_tester_review(settings, request_id, shown)

    revision = build.get_revision(settings, request_id)
    job = build.prepare_write(settings, request_id, revision)
    report = folder.run_job(job)
    state = build.save_write(settings, request_id, report, revision)
    if state.step != "b_written" or any(path.startswith("tests/") for path in folder.files):
        raise UnderstandError(f"The write ended at {state.step}, or a tests folder was written.")
    print(
        f"25. {len(report.written)} code files written to the pretend folder (no tests folder); "
        f"the step is {state.step}"
    )
    _run_refine_bug_step(settings, request_id, folder)
    _run_refine_requirement_step(settings, request_id, folder)


def _run_handoff_step(settings: Settings, request_id: str, folder: FakeBrowserFolder) -> None:
    """Item 28b (Phase 10): Handoff. Open Should fix findings are accepted with a reason, the
    plain checks pass, the pretend folder is compared with the last test, and the request is
    locked with a PR summary under the length guard."""
    _write_built_files(settings, request_id, folder)
    for row in tester_flow.get_tester_view(settings, request_id).rows:
        if row.state == "open" and row.finding.severity == "should_fix":
            tester_flow.accept_finding(
                settings,
                request_id,
                build.get_revision(settings, request_id),
                row.finding.finding_id,
                "Made-up reason: the team agreed to leave this as it is for now.",
            )
    revision = handoff.get_handoff_view(settings, request_id).state.revision
    view = workspace.get_workspace_view(settings, request_id)
    # G17: a harmless edit -> Ready finds it (C-S3) -> Run tests (fake, clean) -> Ready hands off.
    edited = next(path for path in view.planned_paths if path in folder.files)
    folder.edit(edited, "# my note\n" + folder.files[edited])
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    state = handoff.ready_for_handoff(
        settings, request_id, revision, facts, build.get_revision(settings, request_id)
    )
    if state.step == "h_done":
        raise UnderstandError("Ready for handoff handed off although the folder was edited.")
    refine_actions.perform_refine(
        settings, "check_edits", request_id, 0,
        build_revision=build.get_revision(settings, request_id),
    )  # fmt: skip
    if build_loop.run_build(settings, request_id) != "done":
        raise UnderstandError("Run tests on my changes did not finish clean.")
    revision = handoff.get_handoff_view(settings, request_id).state.revision
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    state = handoff.ready_for_handoff(
        settings, request_id, revision, facts, build.get_revision(settings, request_id)
    )
    view = handoff.get_handoff_view(settings, request_id)
    text = view.handoff.summary_text if view.handoff else ""
    if state.step != "h_done" or not view.locked or not 0 < len(text) < 4000 or "tests/" in text:
        raise UnderstandError(f"The handoff ended at {state.step}, summary of {len(text)} chars.")
    print(
        f"28b. Handoff: the folder matched the last test, the request is HANDED_OFF and locked, "
        f"and the PR summary has {len(text)} characters (no tests/ path)"
    )


def _run_dispute_steps(settings: Settings) -> None:
    """Items 28a and 28b (Phase 10): the escalation round trip, then the Handoff. A second request
    is built with the test-only switch that makes the fake Tester keep one Must fix. The developer
    disputes it, the row reaches the inbox, the senior overrules it with a reason and returns the
    request, the label becomes Ready with warnings, and the request is handed off. The Admin
    numbers must then show Handoffs 1 and Escalations 1 (Dispute)."""
    request_id = _discovery_confirmed_request(settings)
    _run_approach(settings, request_id)
    folder, view = _check_workspace(settings, request_id)
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    build.start_build(settings, request_id, build.get_revision(settings, request_id), facts=facts)
    before = build_agent.FAKE_SWITCHES
    build_agent.FAKE_SWITCHES = frozenset({"review_must_fix_always"})
    try:
        outcome = build_loop.run_build(settings, request_id)
    finally:
        build_agent.FAKE_SWITCHES = before
    shown = tester_flow.get_tester_view(settings, request_id)
    musts = [r.finding.finding_id for r in shown.rows if r.finding.severity == "must_fix"]
    if outcome != "done" or len(musts) != 1 or _status_of(settings, request_id) != "NOT_PASSING":
        raise UnderstandError(f"The build ended as {outcome} with Must fix {musts}.")
    tester_flow.dispute_finding(
        settings, request_id, build.get_revision(settings, request_id), musts[0],
        "Made-up reason: the rule does not apply to this batch job.",
    )  # fmt: skip
    tester_flow.send_disputes(settings, request_id, build.get_revision(settings, request_id))
    # G29 A-7: the Inbox is Admin only, so the smoke senior is an Admin of these settings
    as_admin = replace(settings, admin_ids=(*settings.admin_ids, "smoke-senior"))
    inbox = inbox_rows(as_admin, "smoke-senior", mine=False)
    if [row.request_id for row in inbox] != [request_id] or inbox[0].triggers != "Dispute":
        raise UnderstandError(f"The inbox listed {[(r.request_id, r.triggers) for r in inbox]}.")
    if not get_chat_lock(settings, request_id).locked:
        raise UnderstandError("The developer's chat was not locked while the row was open.")
    row = _open_row(settings, request_id)
    senior.overrule_finding(
        settings, row.escalation_id, row.revision, "smoke-senior", musts[0],
        "Made-up reason: the senior checked and the rule does not apply here.",
    )  # fmt: skip
    row = _open_row(settings, request_id)
    senior.close_escalation(
        settings, row.escalation_id, row.revision, "smoke-senior", "returned", "Looks fine."
    )
    status = _status_of(settings, request_id)
    label = tester_flow.get_build_view(settings, request_id).label
    # The overruled Must fix still shows as a warning (spec 10-36).
    if status != "READY_FOR_REVIEW" or label != LABEL_WITH_WARNINGS:
        raise UnderstandError(f"After the return: {status}, label {label}.")
    if get_chat_lock(settings, request_id).locked:
        raise UnderstandError("The chat stayed locked after the return.")
    print(
        f"28a. Dispute of {musts[0]}: inbox row, overruled by the senior, "
        f"returned to {status} ({label})"
    )
    _run_handoff_step(settings, request_id, folder)
    report = health_report(settings.db_path, WINDOW_ALL)
    disputes = dict(report.escalations.items).get("Dispute")
    if report.handoffs.value != 1 or report.escalations.value != 1 or disputes != 1:
        raise UnderstandError(
            f"Admin numbers: handoffs {report.handoffs.text}, "
            f"escalations {report.escalations.value}."
        )
    print("    - Admin health numbers: Handoffs 1, Escalations 1 (Dispute)")


def _status_of(settings: Settings, request_id: str) -> str:
    with open_db(settings.db_path) as conn:
        return read_request(conn, request_id).status


def _open_row(settings: Settings, request_id: str):
    """The request's open escalation row (it must still be open)."""
    with open_db(settings.db_path) as conn:
        row = read_open_escalation(conn, request_id)
    if row is None:
        raise UnderstandError("The escalation row was closed too early.")
    return row


def _write_built_files(settings: Settings, request_id: str, folder: FakeBrowserFolder) -> None:
    """Write the finished build to the pretend folder, the way the Build tab does."""
    revision = build.get_revision(settings, request_id)
    job = build.prepare_write(settings, request_id, revision)
    state = build.save_write(settings, request_id, folder.run_job(job), revision)
    if state.step != "b_written":
        raise UnderstandError(f"The write ended at {state.step}.")


def _run_refine_bug_step(settings: Settings, request_id: str, folder: FakeBrowserFolder) -> None:
    """Item 27 (Phase 8): the bug lane. The fake Tester writes a test that fails today, the
    developer confirms it, and a fresh fix build (build 2) passes with the test set kept."""
    refine_rev = lambda: refine_lanes.get_refine_revision(settings, request_id)  # noqa: E731
    state = refine_lanes.suggest(settings, request_id, "The upload is wrong", refine_rev())
    if state.suggested_lane != "bug":
        raise UnderstandError(f"The suggested lane was {state.suggested_lane}, not bug.")
    refine_lanes.choose_lane(settings, request_id, "bug", refine_rev())
    state = refine_bug.start_repro(settings, request_id, refine_rev())
    if state.step != "bug_confirm":
        raise UnderstandError(f"The repro test ended at {state.step}, not bug_confirm.")
    refine_bug.confirm_repro(settings, request_id, refine_rev())
    refine_bug.start_bug_fix(settings, request_id, refine_rev())
    outcome = build_loop.run_build(settings, request_id, build_number=2)
    shown = tester_flow.get_build_view(settings, request_id)
    # The scripted fix round adds .csv to the validator, so the repro test passes: READY_FOR_REVIEW.
    if outcome != "done" or shown.request_status != "READY_FOR_REVIEW":
        raise UnderstandError(
            f"The fix build ended as {outcome} at {shown.state.step}, "
            f"status {shown.request_status}."
        )
    _write_built_files(settings, request_id, folder)
    print(
        f"27. Bug lane: the repro test {state.repro.case_id} failed today, was confirmed, and "
        f"fix build {shown.run.build_number} ended as {shown.request_status} "
        f"({shown.tests_passing} frozen tests passing)"
    )


def _run_refine_requirement_step(
    settings: Settings, request_id: str, folder: FakeBrowserFolder
) -> None:
    """Item 28 (Phase 8): the requirement lane, all the way to a new build. The request record gets
    v2, Discover runs on it, a revision approach and test plan follow, then the folder check and
    the rebuild end at READY_FOR_REVIEW."""
    refine_rev = lambda: refine_lanes.get_refine_revision(settings, request_id)  # noqa: E731
    state = refine_lanes.suggest(settings, request_id, "Reject files over 5 MB", refine_rev())
    if state.suggested_lane != "requirement":
        raise UnderstandError(f"The suggested lane was {state.suggested_lane}, not requirement.")
    refine_lanes.choose_lane(settings, request_id, "requirement", refine_rev())
    refine_lanes.revise(settings, request_id, refine_rev())
    refine_lanes.confirm_revision(settings, request_id, refine_rev())
    refine_revision.run_discover(settings, request_id, refine_rev())
    refine_revision.confirm_findings(settings, request_id, refine_rev())
    state = refine_revision.start_revision_approach(settings, request_id, refine_rev())
    if state.step != "req_plan":
        raise UnderstandError(f"The revision approach ended at {state.step}, not req_plan.")
    # From here the Phase 4 steps run as they are: accept the approach, accept the revision test
    # plan (the Tester writes cases for the new and changed criteria only), the folder check on
    # the new file plan, and the rebuild.
    view = approach.get_approach_view(settings, request_id)
    if view.step == "choices":
        option = view.buttons[0][1]
        view = approach.choose_design_option(settings, request_id, option, view.revision)
    view = approach.accept_approach(settings, request_id, view.revision)
    view = approach.accept_test_plan(settings, request_id, view.revision)
    if view.request.status != STATUS_READY_TO_BUILD:
        raise UnderstandError(f"The revision ended at {view.request.status}, not READY_TO_BUILD.")
    shown = _rebuild_after_revision(settings, request_id, folder)
    if shown.state.step != "b_done" or shown.request_status != "READY_FOR_REVIEW":
        raise UnderstandError(
            f"The rebuild ended at {shown.state.step}, status {shown.request_status}: "
            f"{shown.banner_text} {_why_a_build_failed(settings, request_id)}"
        )
    print(
        "28. Requirement lane: the record became v2, Discover ran on it, the revision approach "
        f"and test plan were accepted, and build {shown.run.build_number} ended as "
        f"{shown.request_status} ({shown.label})"
    )


def _why_a_build_failed(settings: Settings, request_id: str) -> str:
    """The failed tests and code problems of the newest build, for the smoke check's message."""
    number = build.get_state(settings, request_id).build_number
    notes = []
    with open_db(settings.db_path) as conn:
        for item in read_rounds(conn, request_id, number):
            report = item.failure_report
            if report is not None:
                notes.append(
                    f"round {item.round}: tests {[i.test_id for i in report.items]}, "
                    f"code problems {[(p.path, p.text) for p in report.layer_a]}"
                )
    return "; ".join(notes)


def _rebuild_after_revision(settings: Settings, request_id: str, folder: FakeBrowserFolder):
    """The folder check on the new file plan, then the build (the same two steps as items 22-24)."""
    view = workspace.get_workspace_view(settings, request_id)
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    judgement = workspace.judge_facts(settings, request_id, facts, view.revision)
    if judgement.job is None:
        blocker = judgement.view.check.blockers[0]
        raise UnderstandError(f"The folder check after the revision was blocked: {blocker.text}")
    report = folder.run_job(judgement.job)
    view = workspace.save_check(settings, request_id, facts, report, view.revision)
    if view.step != "ws_ready":
        raise UnderstandError(f"The workspace ended at {view.step} after the revision.")
    facts = folder.facts(view.planned_paths, view.markers, request_id, view.max_file_kb)
    build.start_build(settings, request_id, build.get_revision(settings, request_id), facts=facts)
    outcome = build_loop.run_build(settings, request_id)
    shown = tester_flow.get_build_view(settings, request_id)
    if outcome != "done":
        raise UnderstandError(f"The rebuild ended as {outcome} at {shown.state.step}.")
    return shown


def _check_tester_review(settings: Settings, request_id: str, shown) -> None:
    """Item 26 (Phase 7): the build went through TESTER_REVIEW, the scripted findings are there,
    and the old Phase 6 'Layer C is not built yet' warning is gone."""
    report = shown.tester
    moves = [
        (e.details["from"], e.details["to"])
        for e in list_audit_events(settings.db_path, request_id)
        if e.event_type == "status_changed"
    ]
    if ("BUILDING", "TESTER_REVIEW") not in moves or (
        "TESTER_REVIEW",
        "READY_FOR_REVIEW",
    ) not in moves:
        raise UnderstandError("The build did not go through TESTER_REVIEW.")
    if report is None or report.review is None or not report.layer_c_ran:
        raise UnderstandError("The build has no Tester review.")
    severities = [row.finding.severity for row in report.rows]
    if severities != ["should_fix", "fyi"] or len(report.dropped) != 1:
        raise UnderstandError(f"The Tester review had {severities}, not the scripted findings.")
    said = " ".join(m.text for m in list_messages(settings.db_path, request_id))
    if "not built yet" in said or "not built yet" in shown.banner_text:
        raise UnderstandError("The old Layer C warning is still shown.")
    print(
        f"26. Tester review (round {report.review.round}, model {report.review.model}): "
        f"{len(severities)} findings kept, {len(report.dropped)} dropped, label {report.label}; "
        "the old Layer C warning is gone"
    )


def _pretend_codevision_folder(view) -> FakeBrowserFolder:
    """A made-up CodeVision clone that fits the plan: marker folders, and every file the plan
    changes with some made-up text."""
    folder = FakeBrowserFolder(name="codevision-copy")
    for marker in view.markers:
        folder.files[f"{marker}/da_pretend.py"] = "# made up\n"
    for row in view.rows:
        if row.action == "modify":
            folder.files[row.path] = "def validate(path):\n    return True\n"
        elif row.action == "create":
            folder.extra_folders.add(row.path.rsplit("/", 1)[0])
    return folder


def _run_approach(settings: Settings, request_id: str):
    """Proceed, answer the design choice by its first button, accept both, add one case."""
    view = approach.start_approach(settings, request_id, 0)
    view = approach.choose_design_option(settings, request_id, view.buttons[0][1], view.revision)
    view = approach.accept_approach(settings, request_id, view.revision)
    view = approach.submit_text(settings, request_id, SAMPLE_CASE, view.revision)
    view = approach.keep_case(settings, request_id, view.revision)
    view = approach.accept_test_plan(settings, request_id, view.revision)
    if view.request.status != STATUS_READY_TO_BUILD:
        raise UnderstandError(f"Approach ended at {view.request.status}.")
    return view


def _discovery_confirmed_request(settings: Settings) -> str:
    request_id = _confirmed_request(settings)
    view = start_discovery(settings, request_id, 0)
    view = confirm_discovery(settings, request_id, view.revision)
    if view.request.status != STATUS_DISCOVERY_CONFIRMED:
        raise UnderstandError(f"Discover ended at {view.request.status}.")
    return request_id


def _ticks(view) -> str:
    return " ".join("yes" if check.passed else "no" for check in view.gate)


def _confirmed_request(settings: Settings) -> str:
    view = create_understand_request(settings, SAMPLE_FIRST_MESSAGE, developer_id=SAMPLE_DEVELOPER)
    request_id = view.request.request_id
    view = submit_form(settings, request_id, [*SAMPLE_ANSWERS, SAMPLE_REFERENCE], view.revision)
    view = choose_option(settings, request_id, view.choices[0], view.revision)
    view = choose_option(settings, request_id, PROCEED_OPTION, view.revision)
    if view.request.status != STATUS_CONFIRMED:
        raise UnderstandError(f"The conversation ended at {view.request.status}.")
    return request_id


def _try_to_edit_record(db_path: Path, request_id: str) -> str:
    """Try to change confirmed record v1 with raw SQL. The database must refuse it (rule R5)."""
    try:
        with open_db(db_path) as conn:
            conn.execute(
                "UPDATE da_request_records SET record = '{}' WHERE request_id = ?", (request_id,)
            )
    except sqlite3.IntegrityError as error:
        return str(error)
    raise UnderstandError("Record v1 could be edited. The append-only protection is missing.")


def _with_stricter_rule(rulebook: Rulebook, rule_id: str) -> Rulebook:
    rules = [
        rule.model_copy(update={"severity": "must_fix"}) if rule.rule_id == rule_id else rule
        for rule in rulebook.rules
    ]
    return rulebook.model_copy(update={"rules": rules})


def main(env_file: Path | None = DEFAULT_ENV_FILE) -> int:
    try:
        settings = load_settings(env_file=env_file)
    except ConfigError as error:
        print(f"Smoke check stopped: {error}")
        return 1
    return run_smoke_check(settings)


if __name__ == "__main__":
    sys.exit(main())
