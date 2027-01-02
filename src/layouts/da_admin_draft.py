"""Screen words and pieces for the rule draft (Upgrade H, D1, D4, D5, D6). Presentation only.

The UI standards and Coding standards tabs use "Check impact" in place of Save: the change waits
as a draft until Publish. The ids use the same act_id as Edit, Save and Cancel, so the one click
callback of the page reads them.
"""

from datetime import datetime

import dash_mantine_components as dmc
from dash import html

from agents.da_admin_job import progress_line, stalled_line
from agents.da_admin_scheduler import sgt
from agents.da_rule_draft import draft_report_state, is_out_of_date, out_of_date_text
from layouts.da_admin_common import act_id

ACTION_PUBLISH = "publish"
ACTION_PUBLISH_ANYWAY = "publish-anyway"
ACTION_DISCARD = "discard"
ACTION_REPLACE = "replace-draft"

CHECK_IMPACT_LABEL = "Check impact"
ACTION_PUBLISH_NOW = "publish-now"
ACTION_PUBLISH_NOW_YES = "publish-now-yes"  # the answer to the confirm question
PUBLISH_NOW_LABEL = "Publish now"
EDIT_BAR_DRAFT_TEXT = "Nothing changes for developers until you publish."
FIND_PATTERN_HINT = (
    "Find pattern (optional): exact text that breaks the rule, one per line, "
    "for example #FF0000. Start a line with re: for a regular expression."
)
DRAFT_MARK = "(draft)"
BANNER_LINE_TYPE = "adm-draft-line"  # one per tab; the poll writes to all that are on the page
BANNER_BOX_TYPE = "adm-draft-box"  # one per tab; holds the banner, see banner_state
BANNER_NEWS_ID = "adm-draft-news"  # new banners from the watcher, on their way to the boxes
CLICK_OPEN_ID = "adm-draft-click-open"  # True while a click on these tabs is being answered
# Fix G52 D4: new buttons on the page make Dash start the click callback again, and it then throws
# away the answer to a click that is still open. So a new banner is only drawn when no click is
# open, and only in the box it was made for. One that is not drawn comes again at the next tick.
DRAW_BANNER_JS = """
function(news, clickOpen, boxes, drawn) {
    var same = window.dash_clientside.no_update;
    var fresh = boxes.map(function (box, i) {
        if (!news || clickOpen) { return undefined; }
        return news.banners.find(function (n) {
            return n.tab === box.tab && n.drawn === drawn[i];
        });
    });
    return [
        fresh.map(function (n) { return n ? n.banner : same; }),
        fresh.map(function (n) { return n ? n.state : same; })
    ];
}
"""
ACTION_RUN_REPORT = "run-report"
RUN_REPORT_LABEL = "Run report"
DOWNLOAD_LABEL = "Download report"
HISTORY_REPORT_LABEL = "Impact report"
IMPACT_DOWNLOAD_TYPE = "adm-impact-dl"
IMPACT_FILE_ID = "da-admin-impact-file"  # the dcc.Download of the PDF buttons
REPORT_WORDS = {
    "none": "not started", "ready": "ready", "running": "running", "waiting": "waiting",
    "failed": "failed", "stopped": "stopped",
}  # fmt: skip
DRAFT_SAVED = (
    "Draft saved. New requests still use v{base}. Publish it when you are ready, "
    "or Discard the draft."
)
DISCARDED = "The draft was discarded. Nothing changed for developers."
REPLACE_LABEL = "Replace draft"
UNREADABLE_DRAFT = (
    "This draft was made with another version of the app and cannot be opened. "
    "Discard it and redo your change. The rules below are the active ones."
)


def publish_label(active_number: int) -> str:
    return f"Publish as v{active_number + 1}"


def draft_time(draft: dict) -> str:
    return sgt(datetime.fromisoformat(draft["created_at"])).strftime("%d %b %Y %H:%M")


def download_button(report_id: str, label: str = DOWNLOAD_LABEL):
    """P6: the click downloads the PDF at once, no new tab."""
    return dmc.Button(
        label, id={"type": IMPACT_DOWNLOAD_TYPE, "report": report_id}, size="xs", variant="light"
    )


def banner_line(draft: dict, status: dict, now: datetime | None = None) -> str:
    """Fix G14 I6: the job panel's line while the report runs; once the stall check has marked it
    failed, the line it wrote (I5)."""
    state = draft.get("report_state", "none")
    if state == "failed":
        return draft.get("report_reason", "")
    if state != "running" or status.get("mode") != "impact":
        return ""
    return stalled_line(status, now) or progress_line(status, now)


def banner_state(draft: dict) -> str:
    """What the banner on the screen stands for: which draft, and the state of its report. The box
    keeps it in `data-draft`, so the watcher draws the banner again only when it changed (Fix G52
    D4). An empty text when there is no open draft."""
    return f"{draft.get('draft_id', '')}:{draft_report_state(draft)}" if draft else ""


def draft_banner(
    tab: str, draft: dict, active_number: int, report_state: str = "none", pdf_ready: bool = False,
    status: dict | None = None, unreadable: bool = False,
):
    """D4: who and when, the impact report state, and Publish and Discard. Out of date (D3):
    the words of a stale save and no Publish. `pdf_ready`: the report's PDF can be downloaded.
    `unreadable`: the rules in the draft do not fit this version of the app, so only Discard
    is left. The banner sits in a box of its own, which the watcher of the page can fill again."""
    stale = is_out_of_date(draft, active_number)
    only_discard = stale or unreadable
    line = (
        f"Draft based on v{draft['base_version']} by {draft['created_by']}, {draft_time(draft)}. "
        f"Impact report: {REPORT_WORDS.get(report_state, report_state)}."
    )
    parts: list = [dmc.Text(line, size="sm", fw=600)]
    # always drawn (empty when no report runs) so the poll has somewhere to write when one starts
    parts.append(dmc.Text(
        banner_line({**draft, "report_state": report_state}, status or {}), size="sm",
        id={"type": BANNER_LINE_TYPE, "tab": tab},
    ))
    if report_state == "waiting" and draft.get("report_reason"):
        parts.append(dmc.Text(draft["report_reason"], size="sm"))
    if unreadable:
        parts.append(dmc.Text(UNREADABLE_DRAFT, size="sm"))
    elif stale:
        parts.append(dmc.Text(out_of_date_text(draft, active_number), size="sm"))
    buttons = []
    if pdf_ready and draft.get("report_id"):
        buttons.append(download_button(draft["report_id"]))
    if not only_discard and report_state in ("waiting", "failed", "stopped"):
        buttons.append(
            dmc.Button(
                RUN_REPORT_LABEL, id=act_id(tab, ACTION_RUN_REPORT), size="xs", variant="default"
            )
        )
    if not only_discard:
        buttons.append(
            dmc.Button(publish_label(active_number), id=act_id(tab, ACTION_PUBLISH), size="xs")
        )
    buttons.append(
        dmc.Button(
            "Discard draft", id=act_id(tab, ACTION_DISCARD), size="xs", variant="default"
        )
    )
    parts.append(dmc.Group(buttons, mt="xs"))
    return html.Div(
        dmc.Alert(parts, color="red" if only_discard else "blue", mb="sm"),
        id={"type": BANNER_BOX_TYPE, "tab": tab},
        **{"data-draft": banner_state(draft)},
    )


def ask_notice(tab: str, message: str, action: str, label: str):
    """A question with one button that answers yes (replace the draft, publish without a report)."""
    button = dmc.Button(label, id=act_id(tab, action), size="xs", mt="xs")
    return dmc.Alert([dmc.Text(message, size="sm"), button], color="yellow", mb="sm")
