"""The Developer Assistant app: the server to start at home and at work.

It gives the page what CodeVision gives it (a header, a left menu, and a dcc.Location), so the
page plugs in the same way. Since fix G29 it also gives the interim sign-in (`da_sign_in.py`):
every address needs a session, and the header and menu follow the signed-in person. When
CodeVision's own single sign-on is wired in, that replaces the sign-in part only.

Run: .venv\\Scripts\\python src\\web\\da_home_web_server.py   then open http://127.0.0.1:8050
"""

import sys
from pathlib import Path

# Started as a script from src/web, Python only sees this folder. Add src so the imports work.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dash_mantine_components as dmc  # noqa: E402
from dash import Dash, Input, Output, dcc, html  # noqa: E402
from dash_iconify import DashIconify  # noqa: E402

from agents import da_current_user  # noqa: E402
from agents.da_admin_scheduler import start_scheduler  # noqa: E402
from agents.da_build_runner import recover_interrupted_builds  # noqa: E402
from agents.da_current_user import current_user  # noqa: E402
from agents.da_escalation_routing import configure_admins  # noqa: E402
from agents.da_installed_packages import configure as configure_packages  # noqa: E402
from agents.da_safety_net_flow import recover_interrupted_safety_nets  # noqa: E402
from agents.da_scorecard_job import recover_interrupted_scorecard  # noqa: E402
from callbacks.screen_callbacks.da_admin_page_callbacks import (  # noqa: E402
    DEV_WRAP_ID,
    register_da_admin_page_callbacks,
)
from callbacks.screen_callbacks.da_admin_scorecard_callbacks import (  # noqa: E402
    register_da_admin_scorecard_callbacks,
)
from callbacks.screen_callbacks.da_admin_users_callbacks import (  # noqa: E402
    register_da_admin_users_callbacks,
)
from callbacks.screen_callbacks.da_capability_map_callbacks import (  # noqa: E402
    register_da_capability_map_callbacks,
)
from callbacks.screen_callbacks.da_developer_assistant_page_callbacks import (  # noqa: E402
    get_settings,
    register_da_developer_assistant_page_callbacks,
)
from callbacks.screen_callbacks.da_inbox_page_callbacks import (  # noqa: E402
    register_da_inbox_page_callbacks,
)
from callbacks.screen_callbacks.da_test_report_page_callbacks import (  # noqa: E402
    register_da_test_report_page_callbacks,
)
from configs.da_config import ConfigError  # noqa: E402
from db_table_functions.da_db import DatabaseBusyError  # noqa: E402
from db_table_functions.db_tbl_da_rulebook import RulebookError, get_active_version  # noqa: E402
from layouts.da_admin_address import TAB_MEMORY_ID  # noqa: E402
from layouts.da_admin_page import ADMIN_CONTENT_ID, ADMIN_PATH  # noqa: E402
from layouts.da_capability_map_view import map_shell  # noqa: E402
from layouts.da_developer_assistant_page import (  # noqa: E402
    DEMO_PAGE_BANNER,
    LOCATION_ID,
    layout,
)
from layouts.da_inbox_page import (  # noqa: E402
    BANNER_ID,
    INBOX_PATH,
    MENU_LINK_ID,
    inbox_shell,
)
from styles import da_styles  # noqa: E402
from web.da_brand import CODEVISION_LOGO, UOB_LOGO, logo_image  # noqa: E402
from web.da_charter_map_route import register_charter_map_route  # noqa: E402
from web.da_part_boundary import add_boundary  # noqa: E402
from web.da_search_check import add_search_check  # noqa: E402
from web.da_session_watch import add_session_watch  # noqa: E402
from web.da_sign_in import form_token, install_sign_in  # noqa: E402
from web.da_sign_in_pages import register_sign_in_pages  # noqa: E402
from web.da_tab_icon import add_tab_icon  # noqa: E402

# Local only (rule R13): nobody else on the network can reach this server.
HOST = "127.0.0.1"
PORT = 8050

# The side menu: only the Developer Assistant (Gian, 29 Oct 2026). At work CodeVision's own
# menu is used.
MENU_NAME = "Developer Assistant"
MENU_ICON = "tabler:code"
ADMIN_MENU_NAME = "Admin"
ADMIN_MENU_ICON = "tabler:settings"
INBOX_MENU_NAME = "Inbox"
INBOX_MENU_ICON = "tabler:inbox"
DEMO_PAGE_BANNER_ID = "da-demo-page-banner"
DEV_MENU_ID = "da-dev-menu"
ADMIN_MENU_ID = "da-admin-menu"


def active_entries(pathname: str | None) -> tuple[bool, bool, bool]:
    """Which side-menu entry is lit: (Developer Assistant, Admin, Inbox), by the URL."""
    return (
        pathname not in (ADMIN_PATH, INBOX_PATH),
        pathname == ADMIN_PATH,
        pathname == INBOX_PATH,
    )


def create_app(sign_in: bool = True) -> Dash:
    """Build the app. Guarded by the sign-in check unless `sign_in=False` (fix G29, D1)."""
    app = Dash(
        __name__,
        title="CodeVision Developer Assistant",
        # The workspace is drawn by callbacks, so its buttons do not exist at start-up.
        suppress_callback_exceptions=True,
    )
    add_boundary(app)  # G15 L3: the browser-side error boundary
    add_search_check(app)  # G40 C7: the Home search text is checked before it is in the address
    add_tab_icon(app)  # G47: the CodeVision icon on the browser tab
    if sign_in:
        install_sign_in(app.server, get_settings())
        register_sign_in_pages(app.server, get_settings())
        add_session_watch(app)  # G40 A5: a refused click goes to the sign-in page
    if da_current_user.SIGN_IN_OFF_FOR_TESTS:
        app.layout = _shell(None)  # tests: the old single-user layout, a plain component
    else:
        app.layout = lambda: _shell(current_user(get_settings()))  # per person, each page load
    register_charter_map_route(app.server)  # Upgrade I M2: the map file for the charter iframe
    configure_admins(get_settings())  # G13 Q5: escalations with no senior go to the Admins
    configure_packages(get_settings())  # G13 K2: the installed list decides what is allowed
    register_da_developer_assistant_page_callbacks(app)
    register_da_admin_page_callbacks(app)
    register_da_admin_users_callbacks(app)
    register_da_admin_scorecard_callbacks(app)
    register_da_test_report_page_callbacks(app)
    register_da_capability_map_callbacks(app)
    register_da_inbox_page_callbacks(app)

    @app.callback(
        Output(DEV_MENU_ID, "active"),
        Output(ADMIN_MENU_ID, "active"),
        Output(MENU_LINK_ID, "active"),
        Input(LOCATION_ID, "pathname"),
    )
    def light_the_current_menu_entry(pathname):
        return active_entries(pathname)

    return app


def _shell(user: dict | None) -> dmc.MantineProvider:
    """The page frame. `user` is the signed-in person ({lan_id, name, role}); None draws the old
    single-user frame (tests only)."""
    return dmc.MantineProvider(
        dmc.AppShell(
            [
                dcc.Location(id=LOCATION_ID),
                dcc.Store(id=TAB_MEMORY_ID),
                dmc.AppShellHeader(_header(user), px="md"),
                dmc.AppShellNavbar(_menu(user), p="xs"),
                dmc.AppShellMain(
                    [
                        *_demo_banner(),
                        # Seniors only: filled by a callback, hidden at 0 (Phase 10 step 10b).
                        dmc.Alert(
                            id=BANNER_ID, color="orange", variant="light", m="md",
                            style={"display": "none"},
                        ),  # fmt: skip
                        html.Div(layout(), id=DEV_WRAP_ID),
                        html.Div(id=ADMIN_CONTENT_ID),
                        inbox_shell(),
                        map_shell(),
                    ],
                    bg=da_styles.CANVAS,
                ),
            ],
            header={"height": 60},
            navbar={"width": 240, "breakpoint": "sm"},
            padding=0,
        )
    )


def _demo_banner() -> list:
    """The fake AI means made-up data: say so on every page (B1 F7). Home shell only."""
    if get_settings().llm_provider != "fake":
        return []
    banner = dmc.Alert(
        DEMO_PAGE_BANNER, id=DEMO_PAGE_BANNER_ID, color="violet", variant="light", m="md"
    )
    return [banner]


def _initials(name: str) -> str:
    parts = name.split()
    return "".join(part[0] for part in parts[:2]).upper() or "?"


def _user_block(user: dict | None):
    """Name, "LAN ID · role", an initials circle and the menu with Change password and Sign out
    (W-5). None (tests only) shows the old developer ID text."""
    if user is None:
        return dmc.Text(get_settings().developer_id, size="sm", c=da_styles.MUTED)
    name = user["name"] or user["lan_id"]
    who = dmc.Group(
        [
            dmc.Stack(
                [
                    dmc.Text(name, size="sm", fw=600),
                    dmc.Text(f"{user['lan_id']} · {user['role']}", size="xs", c=da_styles.MUTED),
                ],
                gap=0, align="flex-end",
            ),  # fmt: skip
            dmc.Avatar(_initials(name), radius="xl", color="blue"),
        ],
        gap="xs",
    )
    sign_out = html.Form(  # a POST with the form token, so another site cannot sign you out (S-3)
        [
            dcc.Input(type="hidden", name="token", value=form_token()),
            html.Button("Sign out", type="submit", style={"all": "unset", "cursor": "pointer"}),
        ],
        action="/logout", method="post",
    )  # fmt: skip
    return dmc.Menu(
        [
            dmc.MenuTarget(html.Button(who, style={"all": "unset", "cursor": "pointer"})),
            dmc.MenuDropdown(
                [
                    dmc.MenuItem("Change password", href="/change-password", refresh=True),
                    dmc.MenuItem(sign_out),
                ]
            ),
        ]
    )


def _header(user: dict | None = None) -> dmc.Group:
    """CodeVision logo and title on the left; profile block, divider and UOB logo on the right
    (G34). A missing logo file: the text "CODEVISION", and no divider or UOB logo."""
    codevision, uob = logo_image(CODEVISION_LOGO), logo_image(UOB_LOGO)
    title = dmc.Text("CODEVISION", fw=800, size="lg", c=da_styles.NAVY)
    if codevision:
        title = html.Img(src=codevision, alt="CodeVision", style={"height": 48})
    right = _user_block(user)
    if uob:
        logo = html.Img(src=uob, alt="UOB", style={"height": 36})
        right = dmc.Group([right, dmc.Divider(orientation="vertical"), logo], wrap="nowrap")
    return dmc.Group(
        [
            dmc.Group([title, dmc.Text("Developer Assistant", c=da_styles.MUTED)]),
            right,
        ],
        justify="space-between",
        h="100%",
    )


def _menu(user: dict | None = None) -> list:
    """Admin and Inbox are for Admins (W-6). A Developer's two entries stay in the page but
    hidden, because the callbacks that light them need their ids."""
    hidden = {"display": "none"} if user is not None and user["role"] != "Admin" else {}
    return [
        dmc.NavLink(
            id=DEV_MENU_ID,
            label=MENU_NAME,
            leftSection=DashIconify(icon=MENU_ICON, width=20),
            active=True,  # a callback moves this to the page you are on (fix 11-1, AF-1)
            href="/",
        ),
        dmc.NavLink(
            id=ADMIN_MENU_ID,
            label=ADMIN_MENU_NAME,
            leftSection=DashIconify(icon=ADMIN_MENU_ICON, width=20),
            href=ADMIN_PATH,
            style=hidden,
        ),
        dmc.NavLink(  # the label gets "(2)" from a callback when this user is a senior
            id=MENU_LINK_ID,
            label=INBOX_MENU_NAME,
            leftSection=DashIconify(icon=INBOX_MENU_ICON, width=20),
            href=INBOX_PATH,
            style=hidden,
        ),
    ]


def main() -> int:
    try:
        settings = get_settings()
        if get_active_version(settings.db_path) is None:
            print(
                "No rulebook has been published yet. Run this once first:\n"
                "  .venv\\Scripts\\python src\\da_load_starter_rulebook.py"
            )
            return 1
    except (ConfigError, RulebookError, DatabaseBusyError) as error:
        print(error)
        return 1
    # At start-up no build can really still be running, so one marked running was cut off by a
    # restart. Mark it paused; Try again resumes it from the last saved step (spec section 10).
    for request_id in recover_interrupted_builds(settings):
        print(f"Build of {request_id} was paused by the restart. Open it and press Try again.")
    # Same for a safety net that was being written (Phase 9, F3): Try again runs it again.
    for request_id in recover_interrupted_safety_nets(settings):
        print(f"The safety net of {request_id} was cut off by the restart. Press Try again.")
    if recover_interrupted_scorecard(settings):  # G41 B7
        print("The AI scorecard was cut off by the restart. Its results so far are kept.")
    start_scheduler(settings)  # Nightly refresh, only while this server runs
    create_app().run(host=HOST, port=PORT, debug=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
