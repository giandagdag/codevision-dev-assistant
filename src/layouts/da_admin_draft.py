"""Screen words and pieces for the rule draft (Upgrade H, D1, D4, D5, D6). Presentation only.

The UI standards and Coding standards tabs use "Check impact" in place of Save: the change waits
as a draft until Publish. The ids use the same act_id as Edit, Save and Cancel, so the one click
callback of the page reads them.
"""

from datetime import datetime

import dash_mantine_components as dmc

from agents.da_admin_scheduler import sgt
from agents.da_rule_draft import is_out_of_date, out_of_date_text
from layouts.da_admin_common import act_id

ACTION_PUBLISH = "publish"
ACTION_PUBLISH_ANYWAY = "publish-anyway"
ACTION_DISCARD = "discard"
ACTION_REPLACE = "replace-draft"

CHECK_IMPACT_LABEL = "Check impact"
EDIT_BAR_DRAFT_TEXT = "Nothing changes for developers until you publish."
FIND_PATTERN_HINT = (
    "Find pattern (optional): exact text that breaks the rule, one per line, "
    "for example #FF0000. Start a line with re: for a regular expression."
)
DRAFT_MARK = "(draft)"
REPORT_WORDS = {"none": "not started", "ready": "ready", "running": "running"}
DRAFT_SAVED = (
    "Draft saved. New requests still use v{base}. Publish it when you are ready, "
    "or Discard the draft."
)
DISCARDED = "The draft was discarded. Nothing changed for developers."
REPLACE_LABEL = "Replace draft"


def publish_label(active_number: int) -> str:
    return f"Publish as v{active_number + 1}"


def draft_time(draft: dict) -> str:
    return sgt(datetime.fromisoformat(draft["created_at"])).strftime("%d %b %Y %H:%M")


def draft_banner(tab: str, draft: dict, active_number: int, report_state: str = "none"):
    """D4: who and when, the impact report state, and Publish and Discard. Out of date (D3):
    the words of a stale save and no Publish."""
    stale = is_out_of_date(draft, active_number)
    line = (
        f"Draft based on v{draft['base_version']} by {draft['created_by']}, {draft_time(draft)}. "
        f"Impact report: {REPORT_WORDS.get(report_state, report_state)}."
    )
    parts: list = [dmc.Text(line, size="sm", fw=600)]
    if stale:
        parts.append(dmc.Text(out_of_date_text(draft, active_number), size="sm"))
    buttons = []
    if not stale:
        buttons.append(
            dmc.Button(publish_label(active_number), id=act_id(tab, ACTION_PUBLISH), size="xs")
        )
    buttons.append(
        dmc.Button(
            "Discard draft", id=act_id(tab, ACTION_DISCARD), size="xs", variant="default"
        )
    )
    parts.append(dmc.Group(buttons, mt="xs"))
    return dmc.Alert(parts, color="red" if stale else "blue", mb="sm")


def ask_notice(tab: str, message: str, action: str, label: str):
    """A question with one button that answers yes (replace the draft, publish without a report)."""
    button = dmc.Button(label, id=act_id(tab, action), size="xs", mt="xs")
    return dmc.Alert([dmc.Text(message, size="sm"), button], color="yellow", mb="sm")
