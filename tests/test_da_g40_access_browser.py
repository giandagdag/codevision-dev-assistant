"""Fix G40 A5 in a real browser: the page goes to the sign-in page once, with the reason (T1, T2,
T4, T5). Two tabs of one browser share the session cookie, as in real use."""

import json
import threading

import pytest
from werkzeug.serving import make_server

from agents import da_accounts, da_current_user
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from callbacks.screen_callbacks import da_inbox_page_callbacks as inbox_cb
from db_table_functions.db_tbl_da_requests import list_requests
from layouts.da_developer_assistant_page import SEND_ID, TEXT_ID
from tests.da_admin_live import expect
from tests.da_browser import wait_page_ready
from tests.da_tree import all_text
from web import da_home_web_server as server_module
from web import da_sign_in
from web.da_sign_in_pages import LOGIN_MESSAGES

pytestmark = pytest.mark.usefixtures("published_rulebook")

GOOD = "correct horse battery"
NEW = GOOD + " two"
SOME_TEXT = "Show the branch name on the made-up loan report"
# Five calls at the same moment, as a page with several polls sends them.
FIVE_CALLS = """() => Promise.race([
  Promise.all([1, 2, 3, 4, 5].map(() =>
    fetch('/_dash-update-component', {method: 'POST', body: '{}'}))),
  new Promise(done => setTimeout(done, 1500))]).then(() => null)"""


class Live:
    def __init__(self, url, settings):
        self.url, self.settings = url, settings

    def write_admins(self, *lan_ids):
        people = [{"lan_id": lan_id, "name": f"Person {lan_id}"} for lan_id in lan_ids]
        path = self.settings.db_path.parent / "da_admins.json"
        path.write_text(json.dumps(people), encoding="utf-8")


@pytest.fixture
def live(make_settings, monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    settings = make_settings()
    for module, name in (
        (cb, "get_settings"), (server_module, "get_settings"),
        (admin_cb, "get_admin_settings"), (inbox_cb, "get_inbox_settings"),
    ):
        monkeypatch.setattr(module, name, lambda: settings)
    for lan_id in ("DEV001", "ADM001"):
        da_accounts.request_account(
            settings, lan_id, f"Person {lan_id}", f"{lan_id.lower()}@uobgroup.com", GOOD, GOOD
        )
        da_accounts.approve(settings, lan_id, "ADM009")
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    found = Live(f"http://127.0.0.1:{server.server_port}", settings)
    found.write_admins("ADM001")
    yield found
    server.shutdown()


def count_loads(page) -> list[str]:
    """Every page the tab loads from now on (its address)."""
    loads: list[str] = []

    def seen(request):
        if request.is_navigation_request() and request.redirected_from is None:
            loads.append(request.url)

    page.on("request", seen)
    return loads


def sign_in(page, lan_id, password=GOOD):
    page.fill("#lan_id", lan_id)
    page.fill("#password", password)
    page.click("button.main")
    wait_page_ready(page, "#da-dev-menu")


def open_new_request(page, live):
    page.goto(f"{live.url}/?new=1")
    wait_page_ready(page, f"#{TEXT_ID}")
    page.fill(f"#{TEXT_ID}", SOME_TEXT)


def test_t1_a_disabled_person_goes_to_sign_in_and_nothing_is_saved(make_live_page, live):
    page = make_live_page(f"{live.url}/login")
    sign_in(page, "DEV001")
    open_new_request(page, live)
    da_accounts.disable(live.settings, "DEV001", "ADM001")
    loads = count_loads(page)

    page.click(f"#{SEND_ID}")

    expect(page.locator(".box")).to_have_text(LOGIN_MESSAGES["disabled"])
    assert loads == [f"{live.url}/login?m=disabled"]
    assert list_requests(live.settings.db_path) == []


def test_a_reset_password_shows_its_own_message(make_live_page, live):
    page = make_live_page(f"{live.url}/login")
    sign_in(page, "DEV001")
    open_new_request(page, live)
    da_accounts.reset_password(live.settings, "DEV001", "ADM001")

    page.click(f"#{SEND_ID}")

    expect(page.locator(".box")).to_have_text(LOGIN_MESSAGES["reset"])


def test_t2_a_removed_admin_gets_the_page_without_admin_and_keeps_the_own_work(
    make_live_page, live
):
    page = make_live_page(f"{live.url}/login")
    sign_in(page, "ADM001")
    page.goto(f"{live.url}/admin")
    page.get_by_role("tab", name="Users", exact=True).wait_for(timeout=30000)
    live.write_admins("OTHER1")
    loads = count_loads(page)

    page.get_by_role("tab", name="Users", exact=True).click()

    expect(page.get_by_text("You don't have access to this page")).to_be_visible()
    expect(page.get_by_text("ADM001 · Developer")).to_be_visible()
    page.wait_for_timeout(1500)
    assert len(loads) == 1  # one reload, no loop

    open_new_request(page, live)
    page.click(f"#{SEND_ID}")
    page.wait_for_url("**/?request=*")
    assert len(list_requests(live.settings.db_path)) == 1


def test_a_send_that_takes_the_role_away_is_still_done(make_live_page, live):
    page = make_live_page(f"{live.url}/login")
    sign_in(page, "ADM001")
    open_new_request(page, live)
    live.write_admins("OTHER1")

    page.click(f"#{SEND_ID}")

    expect(page.get_by_text("ADM001 · Developer")).to_be_visible()
    assert "?request=" in page.url  # the reload shows the new request, nothing typed is lost
    assert len(list_requests(live.settings.db_path)) == 1


def test_t4_two_tabs_with_five_calls_each_jump_once(make_live_page, live):
    first = make_live_page(f"{live.url}/login")
    sign_in(first, "DEV001")
    second = first.context.new_page()
    second.goto(live.url)
    wait_page_ready(second, "#da-dev-menu")
    da_accounts.disable(live.settings, "DEV001", "ADM001")
    loads = [count_loads(first), count_loads(second)]

    for page in (first, second):
        page.evaluate(f"() => {{ ({FIVE_CALLS})(); }}")
    for page in (first, second):
        expect(page.locator(".box")).to_have_text(LOGIN_MESSAGES["disabled"])
    first.wait_for_timeout(1500)

    assert loads == [[f"{live.url}/login?m=disabled"]] * 2


def test_t4_an_idle_page_goes_to_sign_in_and_back_to_where_it_was(
    make_live_page, live, monkeypatch
):
    page = make_live_page(f"{live.url}/login")
    sign_in(page, "DEV001")
    open_new_request(page, live)
    start = da_sign_in.clock()
    monkeypatch.setattr(da_sign_in, "clock", lambda: start + 31 * 60)
    loads = count_loads(page)

    page.click(f"#{SEND_ID}")
    page.wait_for_selector("#lan_id")

    assert loads == [f"{live.url}/login?next=%2F%3Fnew%3D1"]
    assert page.locator(".box").count() == 0  # no reason to give: a plain sign-in
    page.fill("#lan_id", "DEV001")
    page.fill("#password", GOOD)
    page.click("button.main")
    wait_page_ready(page, f"#{TEXT_ID}")
    assert page.url == f"{live.url}/?new=1"


def test_t5_an_own_password_change_leaves_the_other_tabs_working(make_live_page, live):
    first = make_live_page(f"{live.url}/login")
    sign_in(first, "DEV001")
    open_new_request(first, live)
    second = first.context.new_page()
    second.goto(f"{live.url}/change-password")
    second.fill("#current", GOOD)
    second.fill("#new", NEW)
    second.fill("#confirm", NEW)
    second.click("button.main")
    wait_page_ready(second, "#da-dev-menu")

    first.click(f"#{SEND_ID}")

    first.wait_for_url("**/?request=*")
    assert len(list_requests(live.settings.db_path)) == 1


def test_an_open_tab_goes_to_the_new_password_page_when_that_is_needed(make_live_page, live):
    """After a reset the person signs in again in one tab; an old tab must not stay dead."""
    first = make_live_page(f"{live.url}/login")
    sign_in(first, "DEV001")
    open_new_request(first, live)
    temp = da_accounts.reset_password(live.settings, "DEV001", "ADM001").temp_password
    second = first.context.new_page()
    second.goto(f"{live.url}/login")
    second.fill("#lan_id", "DEV001")
    second.fill("#password", temp)
    second.click("button.main")
    second.wait_for_selector("#confirm")

    first.click(f"#{SEND_ID}")

    first.wait_for_url("**/change-password")


# --- without a browser ---


def test_the_script_is_in_the_page_only_with_the_sign_in(live):
    assert "X-DA-Role" in server_module.create_app().index_string
    assert "X-DA-Role" not in server_module.create_app(sign_in=False).index_string


def test_the_admin_list_card_says_when_a_change_applies():
    from layouts.da_admin_users_tab import admins_card

    text = all_text(admins_card("", []))
    assert "loses the Admin role at the next click" in text
    assert "A new Admin signs in again to get it" in text
