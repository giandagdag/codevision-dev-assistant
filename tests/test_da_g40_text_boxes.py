"""Fix G40 step 5 (C8, T10): the text boxes that had no check before. Each one refuses an NRIC, card
or account number, keeps what was typed, and saves nothing. Every number here is made up."""

import logging

import pytest

from agents import da_accounts as accounts
from agents import da_refine_rules as refine_rules
from agents import da_tester_flow as tester_flow
from agents.da_admin_catalog import queue_rows
from agents.da_admin_forms import capability_rows
from agents.da_admin_suggestions import Suggestion
from agents.da_senior_actions import SeniorActionError
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from callbacks.screen_callbacks import da_admin_users_callbacks as users_cb
from callbacks.screen_callbacks import da_inbox_page_callbacks as inbox_cb
from db_table_functions.db_tbl_da_accounts import get_account
from db_table_functions.db_tbl_da_build import BuildError
from db_table_functions.db_tbl_da_refine import RefineError
from db_table_functions.db_tbl_da_requests import get_request, list_requests
from db_table_functions.db_tbl_da_rulebook import (
    get_active_version,
    list_versions,
    save_new_version,
)
from layouts import da_admin_page as page
from layouts.da_admin_catalog_panels import NEW_PATTERN_ID
from layouts.da_admin_queue_ids import Q_ADV_ACCEPT, Q_ADV_DISMISS
from layouts.da_developer_assistant_page import TEXT_ID
from tests.da_admin_live import expect
from tests.da_browser import wait_page_ready
from tests.da_tree import all_text
from tests.test_da_admin_catalog_screen import add_row
from tests.test_da_admin_edit import ADMIN, settings_for
from tests.test_da_admin_page import walk
from tests.test_da_advice_decisions import EDITS, UID, _cards, card_db  # noqa: F401  (fixture)
from tests.test_da_g29_inbox_accounts import PASSWORD, as_person, ask
from tests.test_da_g40_access_browser import count_loads, live, sign_in  # noqa: F401  (fixture)
from tests.test_da_g40_customer_data import KINDS
from tests.test_da_safety_release import settings as stop_settings  # noqa: F401  (fixture)
from tests.test_da_safety_release import stopped  # noqa: F401  (fixture of stop_settings)

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, tmp_path, monkeypatch):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    return settings_for(make_settings)


def value_of(content, kind: str, name: str) -> str:
    """What the box with this id shows after the click."""
    for item in walk(content):
        ident = getattr(item, "id", None)
        if isinstance(ident, dict) and ident.get("type") == kind and name in ident.values():
            return item.value
    raise AssertionError(f"no box {kind} {name}")


def second_version(settings, purpose: str) -> None:
    book = get_active_version(settings.db_path).rulebook
    charter = book.charter.model_copy(update={"purpose": purpose})
    new = book.model_copy(update={"charter": charter})
    save_new_version(settings.db_path, new, 1, ADMIN, "second")


# --- developer side: findings and My own answer ---


@KINDS
def test_the_reason_for_a_finding_refuses_a_number(kind, number):
    reason = f"It is right for {number} only"
    for action in (tester_flow.accept_finding, tester_flow.dispute_finding):
        with pytest.raises(BuildError, match=kind):
            action(None, "CVDA-1", 0, "F-1", reason)


@KINDS
def test_my_own_answer_on_a_revision_card_refuses_a_number(kind, number):
    with pytest.raises(RefineError, match=kind):
        refine_rules._own_answer(None, [], [], "1", f"Then {number} is shown")


# --- Inbox and accounts ---


@KINDS
def test_the_inbox_box_refuses_a_number_for_every_action(settings, kind, number):
    target = {"escalation_id": 1, "revision": 1, "request_id": "CVDA-1"}
    for mode in (
        inbox_cb.MODE_GUIDANCE, inbox_cb.MODE_CLOSE, inbox_cb.MODE_OVERRULE, inbox_cb.MODE_KEEP,
        inbox_cb.MODE_APPROVE, inbox_cb.MODE_REJECT, inbox_cb.MODE_INSTALLED,
        inbox_cb.MODE_NOT_ALLOWED,
    ):  # fmt: skip
        with pytest.raises(SeniorActionError, match=kind):
            inbox_cb.run_senior_action(settings, mode, target, ADMIN, f"See {number}", "F-1")


@KINDS
def test_the_reason_to_reject_an_account_refuses_a_number(
    settings, monkeypatch, tmp_path, kind, number
):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, ADMIN)

    text, colour = inbox_cb.decide_account(settings, "reject", "DEE001", f"See {number}")
    opened, error, *_ = users_cb.confirm_action(
        settings, {"action": "reject", "lan_id": "DEE001", "name": "Dee"}, f"See {number}", "", ""
    )

    assert kind in text and colour == "red"
    assert opened and kind in error  # the box stays open with the text
    with accounts.open_db(settings.db_path) as conn:
        assert get_account(conn, "DEE001")["status"] == "pending"


def test_a_refused_reject_does_not_redraw_the_card(settings, monkeypatch, tmp_path):
    """The Inbox list redraws after each decision, and a new card has an empty reason box."""
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, ADMIN)
    assert inbox_cb.account_answer(settings, "reject", "DEE001", "S1234567D", 4)[2] is (
        inbox_cb.no_update
    )
    assert inbox_cb.account_answer(settings, "reject", "DEE001", "Not on the team", 4)[2] == 5


def test_a_name_or_email_with_a_number_is_refused(settings):
    result = accounts.request_account(
        settings, "DEE001", "Dee S1234567D", "s1234567d@uobgroup.com", PASSWORD, PASSWORD
    )
    assert not result.ok
    assert "an NRIC or FIN" in result.errors["full_name"]
    assert "an NRIC or FIN" in result.errors["email"]

    ask(settings, "DEE001")
    accounts.approve(settings, "DEE001", ADMIN)
    edited = accounts.edit(settings, "DEE001", ADMIN, "Dee S1234567D", "dee001@uobgroup.com")
    assert not edited.ok and "an NRIC or FIN" in edited.message


# --- Admin tabs in edit mode ---


def act(tab, action):
    return {"type": "adm-act", "tab": tab, "action": action}


@KINDS
@pytest.mark.parametrize(
    ("tab", "action"),
    [
        (page.TAB_CHARTER, "save"),
        (page.TAB_CODING, "save"),
        (page.TAB_CODING, admin_cb.DRAFT_ACTIONS[3]),
        (page.TAB_CODING, admin_cb.DRAFT_ACTIONS[5]),
        (page.TAB_CODING, admin_cb.DRAFT_ACTIONS[6]),
        (page.TAB_UI, "save"),
    ],
)
def test_an_admin_form_with_a_number_is_not_saved_and_keeps_the_text(
    settings, tab, action, kind, number
):
    form = {"purpose": f"For {number}", "sonar_map": {}}
    content, editing = admin_cb.run_action(settings, tab, act(tab, action), form, "Why", 1)

    assert editing is True and kind in all_text(content)
    assert value_of(content, "adm-field", "note") == "Why"
    if tab == page.TAB_CHARTER:
        assert value_of(content, "adm-field", "purpose") == f"For {number}"
    assert len(list_versions(settings.db_path)) == 1
    assert admin_cb.read_draft(settings.db_path) == {}


@KINDS
def test_a_change_note_with_a_number_is_refused(settings, kind, number):
    content, editing = admin_cb.run_action(
        settings, page.TAB_BUILD, act(page.TAB_BUILD, "save"), {"build_max_rounds": "4"},
        f"For {number}", 1,
    )  # fmt: skip

    assert editing is True and kind in all_text(content)
    assert value_of(content, "adm-field", "note") == f"For {number}"
    assert len(list_versions(settings.db_path)) == 1


@pytest.mark.parametrize("button", ["save", "force"])
def test_a_new_pattern_with_a_number_is_refused(settings, published_rulebook, button):
    form = {page.CATALOG_TABLE: capability_rows(published_rulebook.rulebook.policy)}
    action = {"type": admin_cb.PAT_TYPE, "tab": page.TAB_CAPABILITY, "action": button, "index": 1,
              "pat": ""}  # fmt: skip

    content, editing = admin_cb.run_action(
        settings, page.TAB_CAPABILITY, action, form, "Why", 1, {"newpat": "src/S1234567D/*"}
    )

    assert editing is True and "an NRIC or FIN" in all_text(content)
    assert len(list_versions(settings.db_path)) == 1
    # The side panel of the same capability is still open, with the text and the reason in its box.
    name = form[page.CATALOG_TABLE][1]["name"]
    (panel,) = [i for i in walk(content) if getattr(i, "title", None) == f"Patterns: {name}"]
    (box,) = [i for i in walk(panel) if getattr(i, "id", None) == NEW_PATTERN_ID]
    assert box.value == "src/S1234567D/*" and "an NRIC or FIN" in box.error
    assert value_of(content, "adm-field", "note") == "Why"


def test_a_number_in_an_added_pattern_is_named_in_the_panel(settings, published_rulebook):
    """Add pattern only changes the form; the Save after it has an empty box."""
    rows = capability_rows(published_rulebook.rulebook.policy)
    rows[0]["path_patterns"] += "\nsrc/S1234567D/*"
    action = {"type": admin_cb.PAT_TYPE, "tab": page.TAB_CAPABILITY, "action": "save", "index": 0,
              "pat": ""}  # fmt: skip

    content, _ = admin_cb.run_action(
        settings, page.TAB_CAPABILITY, action, {page.CATALOG_TABLE: rows}, "Why", 1, {}
    )

    (box,) = [i for i in walk(content) if getattr(i, "id", None) == NEW_PATTERN_ID]
    assert "an NRIC or FIN" in box.error
    assert len(list_versions(settings.db_path)) == 1


def test_a_number_elsewhere_in_the_form_keeps_the_new_pattern_too(settings, published_rulebook):
    rows = capability_rows(published_rulebook.rulebook.policy)
    rows[0]["description"] = "For S1234567D"
    action = {"type": admin_cb.PAT_TYPE, "tab": page.TAB_CAPABILITY, "action": "force", "index": 0,
              "pat": ""}  # fmt: skip

    content, _ = admin_cb.run_action(
        settings, page.TAB_CAPABILITY, action, {page.CATALOG_TABLE: rows}, "Why", 1,
        {"newpat": "src/new/*"},
    )  # fmt: skip

    (box,) = [i for i in walk(content) if getattr(i, "id", None) == NEW_PATTERN_ID]
    assert box.value == "src/new/*" and not getattr(box, "error", None)  # not this box
    assert "an NRIC or FIN" in all_text(content)


def test_an_old_number_in_a_saved_rule_does_not_block_another_change(settings):
    """Choice 10: the form sends every cell again; only what is new is looked at."""
    old = "First line\nMade for S1234567D"
    second_version(settings, old)

    def save(purpose):
        return admin_cb.run_action(
            settings, page.TAB_CHARTER, act(page.TAB_CHARTER, "save"), {"purpose": purpose},
            "Another line", 2,
        )  # fmt: skip

    refused, editing = save(old + "\nAlso for account 602418773")
    assert editing is True and "an account number" in all_text(refused)
    content, editing = save(old + "\nA third line")
    assert editing is False and "Saved as v3" in all_text(content)


def test_an_uploaded_map_is_a_file_and_not_looked_at(settings):
    form = {"arch_map_upload": {"data": b"S1234567D", "filename": "S1234567D.svg"}}
    content, _ = admin_cb.run_action(
        settings, page.TAB_CHARTER, act(page.TAB_CHARTER, "save"), form, "A map", 1
    )
    assert "an NRIC or FIN" not in all_text(content)


# --- Review queue, history, Overview, catalog search ---


@KINDS
def test_the_boxes_of_an_advice_card_refuse_a_number(card_db, tmp_path, monkeypatch, kind, number):  # noqa: F811
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))
    for name, box in ((Q_ADV_ACCEPT, "why"), (Q_ADV_DISMISS, "reason")):
        typed = {f"{UID}|{k}": v for k, v in EDITS.items()} | {f"{UID}|{box}": f"For {number}"}
        action = {"action": name, "uid": UID, "cap": "", "state": ""}

        content = admin_cb.run_queue_action(card_db, action, {}, typed, 1)

        assert kind in all_text(content)
        assert value_of(content, page.QUEUE_NOTE_TYPE, f"{UID}|{box}") == f"For {number}"
    assert len(list_versions(card_db.db_path)) == 1 and len(_cards(card_db, tmp_path)) == 1


def test_a_number_in_another_card_does_not_block_this_click(settings):
    uid = add_row(settings.db_path, "src/x/zzz.py", "Uploads").unassigned_id
    action = page.queue_button_id(page.Q_APPLY, uid, "Uploads", "confirmed")

    admin_cb.run_queue_action(settings, action, {}, {uid: "ok", "other|why": "S1234567D"}, 1)

    assert queue_rows(settings) == []


@KINDS
def test_the_note_of_a_pattern_question_refuses_a_number_and_stays_open(settings, kind, number):
    uid = add_row(settings.db_path, "src/x/zzz.py", "Uploads").unassigned_id
    action = page.queue_button_id(page.Q_APPLY_PATTERN, uid, "Uploads", "confirmed")

    content = admin_cb.run_queue_action(settings, action, {}, {uid: f"For {number}"}, 1)

    text = all_text(content)
    assert kind in text and "Confirm: src/x/zzz.py" in text  # the question is still open
    assert value_of(content, page.QUEUE_NOTE_TYPE, uid) == f"For {number}"
    assert len(queue_rows(settings)) == 1 and len(list_versions(settings.db_path)) == 1


def test_a_new_capability_from_a_suggestion_refuses_a_number(settings, monkeypatch):
    card = Suggestion("Letters", "prints letters", "low", {"web/x.py": "s"})
    monkeypatch.setattr(admin_cb, "suggestions", lambda: [card])
    typed = {"Letters|name": "Letters", "Letters|desc": "For S1234567D"}
    action = {"action": admin_cb.Q_SG_SAVE, "uid": "Letters", "cap": "", "state": ""}

    content = admin_cb.run_queue_action(settings, action, {}, typed, 1)

    assert "an NRIC or FIN" in all_text(content)
    assert value_of(content, page.QUEUE_NOTE_TYPE, "Letters|desc") == "For S1234567D"
    assert len(list_versions(settings.db_path)) == 1


@KINDS
@pytest.mark.parametrize("action", [page.HIST_CONFIRM, page.HIST_UNDO_OK])
def test_the_history_note_refuses_a_number_and_stays_open(settings, action, kind, number):
    second_version(settings, "Another purpose")
    version = 1 if action == page.HIST_CONFIRM else 2

    content = admin_cb.run_history_action(
        settings, {"action": action, "version": version}, f"For {number}"
    )

    assert kind in all_text(content)
    title = "Restore v1 as a new version?" if version == 1 else "Undo v2 (go back to v1)"
    assert title in all_text(content)
    assert value_of(content, page.HIST_PICK_TYPE, "note") == f"For {number}"
    assert len(list_versions(settings.db_path)) == 2


@KINDS
def test_the_note_on_a_stopped_request_refuses_a_number(
    stop_settings, stopped, monkeypatch, kind, number  # noqa: F811
):
    monkeypatch.setattr(admin_cb, "admin_or_refuse", lambda *_: True)
    for action in ("release", "keep"):
        content = admin_cb.stopped_action(
            stop_settings, {"action": action, "rid": stopped}, {stopped: f"For {number}"}
        )
        assert kind in all_text(content)
        assert value_of(content, admin_cb.STOP_NOTE_TYPE, stopped) == f"For {number}"
    assert get_request(stop_settings.db_path, stopped).status == "STOPPED"


@KINDS
def test_the_catalog_search_does_not_send_a_number_to_the_ai(settings, monkeypatch, kind, number):
    def refuse(*_args):
        raise AssertionError("the search by meaning was started")

    monkeypatch.setattr(admin_cb, "meaning_search", refuse)
    _table, results = admin_cb.catalog_search(settings, f"screens for {number}", False)
    assert kind in all_text(results)


# --- Home search (issue #228, option A): refused before it reaches the address ---


def test_the_home_search_never_puts_a_number_in_the_address(make_live_page, live, caplog):  # noqa: F811
    caplog.set_level(logging.DEBUG)
    tab = make_live_page(f"{live.url}/login")
    sign_in(tab, "DEV001")
    asked: list[str] = []
    tab.on("request", lambda request: asked.append(request.url))
    loads = count_loads(tab)

    tab.fill("#da-home-search", "loan of S1234567D")
    tab.press("#da-home-search", "Enter")

    expect(tab.locator("#da-home-search-problem")).to_contain_text("such as S1234567A")
    assert tab.input_value("#da-home-search") == "loan of S1234567D"
    assert loads == [] and tab.url == f"{live.url}/"
    assert not [url for url in asked if "S1234567D" in url]
    assert "S1234567D" not in caplog.text

    tab.fill("#da-home-search", "loan & S1234567A")
    tab.press("#da-home-search", "Enter")
    tab.wait_for_url("**/?q=*")
    expect(tab.get_by_text("0 of your requests match 'loan & S1234567A'")).to_be_visible()


def test_a_home_search_that_cannot_be_checked_does_not_start(make_live_page, live):  # noqa: F811
    tab = make_live_page(f"{live.url}/login")
    sign_in(tab, "DEV001")
    tab.route("**/_dash-da-search-check", lambda route: route.abort())

    tab.fill("#da-home-search", "loan")
    tab.press("#da-home-search", "Enter")

    expect(tab.locator("#da-home-search-problem")).to_contain_text("could not be checked")
    assert tab.url == f"{live.url}/"


def test_a_refused_new_request_keeps_the_text_in_the_box(make_live_page, live):  # noqa: F811
    """T10 in a real browser, for the box that starts everything."""
    tab = make_live_page(f"{live.url}/login")
    sign_in(tab, "DEV001")
    tab.goto(f"{live.url}/?new=1")
    wait_page_ready(tab, f"#{TEXT_ID}")
    typed = "Show the loans of S1234567D on the made-up screen"
    tab.fill(f"#{TEXT_ID}", typed)
    tab.keyboard.press("Tab")
    tab.click("#da-send")

    expect(tab.get_by_text("it contains an NRIC or FIN")).to_be_visible()
    assert tab.input_value(f"#{TEXT_ID}") == typed
    assert list_requests(live.settings.db_path) == [] and "S1234567D" not in tab.url
