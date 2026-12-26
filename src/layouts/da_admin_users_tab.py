"""The Admin console "Users" tab (fix G29: A-1 to A-4).

The shell is fixed text; the table, chips and Admin list card are filled by a callback when the tab
opens (so the tab never reads the accounts while another tab shows). AS400 picture: a WRKUSRPRF
screen with the approve and reset options next to each profile.
"""

import dash_mantine_components as dmc
from dash import dcc, html

from agents.da_users_list import STATUSES, UserRow
from layouts.da_admin_card import admin_card, card_grid
from styles import da_styles

SEARCH_ID = "da-users-search"
STATUS_ID = "da-users-status"
TABLE_ID = "da-users-table"
ADMINS_ID = "da-users-admins"
SIDE_ID = "da-users-side"
PENDING_ID = "da-users-pending"
REFRESH_ID = "da-users-refresh"
MODAL_ID = "da-users-modal"
MODAL_TITLE_ID = "da-users-modal-title"
REASON_BOX_ID = "da-users-reason-box"
REASON_ID = "da-users-reason"
EDIT_BOX_ID = "da-users-edit-box"
NAME_ID = "da-users-name"
EMAIL_ID = "da-users-email"
ERROR_ID = "da-users-error"
CONFIRM_ID = "da-users-confirm"
CANCEL_ID = "da-users-cancel"
ACTION_TYPE = "da-users-act"

LABELS = {
    "approve": "Approve", "reject": "Reject", "edit": "Edit", "reset": "Reset password",
    "disable": "Disable", "unlock": "Unlock", "enable": "Enable",
}  # fmt: skip
BY_STATUS = {
    "pending": ("approve", "reject"), "active": ("edit", "reset", "disable"),
    "locked": ("unlock", "reset"), "disabled": ("enable",), "rejected": (),
}  # fmt: skip
CHIP_NAMES = {"all": "All", "pending": "Pending", "active": "Active", "locked": "Locked",
              "disabled": "Disabled", "rejected": "Rejected"}  # fmt: skip
SHOW, HIDE = {"display": "block"}, {"display": "none"}


def users_shell() -> html.Div:
    """The fixed frame of the tab: filters, the empty table, the side column and the confirm box."""
    accounts = admin_card(
        "Accounts",
        html.Div(
            [
                dcc.Store(id=PENDING_ID),
                dcc.Store(id=REFRESH_ID),
                _confirm_box(),
                dmc.TextInput(id=SEARCH_ID, placeholder="Search name, LAN ID or email", mb="sm"),
                dmc.SegmentedControl(
                    id=STATUS_ID, value="all", mb="sm",
                    data=[{"value": s, "label": CHIP_NAMES[s]} for s in STATUSES],
                ),
                html.Div(id=TABLE_ID),
            ]
        ),
        actions=dmc.Badge("New", size="sm"),
    )  # fmt: skip
    side = admin_card("Admin list", html.Div([html.Div(id=SIDE_ID), html.Div(id=ADMINS_ID)]))
    return card_grid([accounts], [side])


def _confirm_box() -> dmc.Modal:
    return dmc.Modal(
        [
            html.Div(
                dmc.TextInput(id=REASON_ID, label="Reason (up to 200 characters)"),
                id=REASON_BOX_ID, style=HIDE,
            ),
            html.Div(
                [dmc.TextInput(id=NAME_ID, label="Full name"),
                 dmc.TextInput(id=EMAIL_ID, label="Email")],
                id=EDIT_BOX_ID, style=HIDE,
            ),  # fmt: skip
            dmc.Text("", id=ERROR_ID, c="red", size="sm", mt="xs"),
            dmc.Group(
                [dmc.Button("Confirm", id=CONFIRM_ID),
                 dmc.Button("Cancel", id=CANCEL_ID, variant="default")],
                mt="md",
            ),  # fmt: skip
        ],
        id=MODAL_ID, opened=False, title="", withCloseButton=False,
    )


def modal_title_text(action: str, row_name: str) -> str:
    return f"{LABELS[action]}: {row_name}?" if action != "edit" else f"Edit {row_name}"


def chip_data(counts: dict[str, int]) -> list[dict]:
    return [{"value": s, "label": f"{CHIP_NAMES[s]} ({counts[s]})"} for s in STATUSES]


def users_table(rows: list[UserRow]):
    if not rows:
        return dmc.Text("No accounts match.", c=da_styles.MUTED, size="sm")
    head = dmc.TableThead(dmc.TableTr([
        dmc.TableTh(h) for h in ("Person", "LAN ID", "Role", "Status", "Last sign-in", "Actions")
    ]))  # fmt: skip
    body = [dmc.TableTr([
        dmc.TableTd([dmc.Text(r.full_name, size="sm", fw=600), dmc.Text(r.email, size="xs")]),
        dmc.TableTd(r.lan_id),
        dmc.TableTd(r.role),
        dmc.TableTd([dmc.Text(CHIP_NAMES[r.status], size="sm"), dmc.Text(r.note, size="xs")]),
        dmc.TableTd(r.last_sign_in),
        dmc.TableTd(dmc.Group(_buttons(r), gap="xs")),
    ]) for r in rows]  # fmt: skip
    return dmc.Table([head, dmc.TableTbody(body)], highlightOnHover=True)


def _buttons(row: UserRow) -> list:
    actions = BY_STATUS[row.status]
    if row.note == "You":  # an Admin cannot disable themself (A-2)
        actions = tuple(a for a in actions if a != "disable")
    return [
        dmc.Button(
            LABELS[a], id={"type": ACTION_TYPE, "action": a, "lan": row.lan_id},
            size="xs", variant="light",
        )
        for a in actions
    ]


def temp_password_card(full_name: str, password: str) -> dmc.Paper:
    """A-3: the temporary password, shown once. Only this component ever holds it."""
    return dmc.Paper(
        [
            dmc.Text(f"Password reset for {full_name}", fw=700),
            dmc.Code(password),
            dcc.Clipboard(content=password, title="Copy"),
            dmc.Text(
                "Give it to them in person or by Teams. It's shown once. "
                "They must change it when they sign in.", size="sm",
            ),
        ],
        withBorder=True, radius="md", p="md", mb="md",
    )  # fmt: skip


def admins_card(
    error: str, people: list[tuple[str, str, bool]], file_missing: bool = False
) -> html.Div:
    """A-4: who is on the Admin list and whether they have an account (body of the side card)."""
    lines = [
        dmc.Text(f"{name} ({lan}): {'Signed up' if has else 'No account yet'}", size="sm")
        for lan, name, has in people
    ]
    return html.Div(
        [
            dmc.Text("Admins come from the Admin list", fw=700),
            dmc.Text(
                "Edit the Admin list file on the server. A person taken off the list loses the "
                "Admin role at the next click. A new Admin signs in again to get it.",
                size="xs", c=da_styles.MUTED,
            ),
            *([dmc.Text(error, c="red", size="sm")] if error else []),
            *(
                [dmc.Text("There is no Admin list file yet, so DA_ADMIN_IDS decides.", size="sm")]
                if file_missing else []
            ),
            *lines,
        ]
    )  # fmt: skip
