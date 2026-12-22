"""The "Account requests" block at the top of the Inbox list (fix G29: A-5)."""

import dash_mantine_components as dmc

from agents.da_account_cards import AccountCard
from agents.da_accounts import AUTO_ACTIVATED
from styles import da_styles

ACCOUNT_BUTTON = "da-inbox-account-act"
ACCOUNT_REASON = "da-inbox-account-reason"
HEADING = "Account requests"
CANT_TELL = (
    "The system can't tell if this LAN ID really belongs to {name}. "
    "Check the bank directory if you're unsure."
)
ANY_ONE = "Any one Admin can decide. The others see who did."


def account_section(cards: list[AccountCard]) -> list:
    """The heading and one card per account; nothing at all when there is nothing to show."""
    if not cards:
        return []
    heading = dmc.Text(HEADING, fw=700, c=da_styles.NAVY, mb="xs")
    return [heading, *map(_card, cards), dmc.Space(h="md")]


def _card(card: AccountCard) -> dmc.Paper:
    head = dmc.Text(f"{card.full_name} ({card.lan_id}) {card.email}", fw=600, size="sm")
    if card.state != "pending":
        verb = "Approved" if card.state == "approved" else "Rejected"
        line = f"{verb} by {card.decided_by} on {card.decided_at}"
        if card.decided_by == AUTO_ACTIVATED:  # G32 F2: nobody decided; say why it is active
            line = "Turned active at sign-in: on the Admin list."
        if card.reason:
            line += f": {card.reason}"
        return _paper([head, dmc.Text(line, size="sm", c=da_styles.MUTED)])
    return _paper(
        [
            head,
            dmc.Text(f"Role if approved: {card.role_if_approved}", size="sm"),
            *[_check_line(text, ok) for text, ok in card.checks],
            dmc.Text(CANT_TELL.format(name=card.full_name), size="xs", c=da_styles.MUTED),
            dmc.TextInput(
                id={"type": ACCOUNT_REASON, "lan": card.lan_id},
                label="Reason (needed only to reject)", size="xs", mt="xs",
            ),
            dmc.Group(
                [
                    dmc.Button(
                        "Approve", size="xs",
                        id={"type": ACCOUNT_BUTTON, "action": "approve", "lan": card.lan_id},
                    ),
                    dmc.Button(
                        "Reject", size="xs", variant="default",
                        id={"type": ACCOUNT_BUTTON, "action": "reject", "lan": card.lan_id},
                    ),
                ],
                mt="xs",
            ),
            dmc.Text(ANY_ONE, size="xs", c=da_styles.MUTED, mt="xs"),
        ]
    )


def _check_line(text: str, ok: bool) -> dmc.Text:
    return dmc.Text(f"{'OK' if ok else 'Check'}: {text}", size="xs", c="green" if ok else "red")


def _paper(children: list) -> dmc.Paper:
    return dmc.Paper(children, withBorder=True, radius="md", p="md", mb="sm")
