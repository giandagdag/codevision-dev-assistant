"""The Tester's report on the Tests tab (spec section 9), and the Layer C box helpers.

Presentation only (rule R12): it draws what da_tester_flow decided. Buttons carry a pattern id,
`accept:F-2`, `reopen:F-2` or `dispute:F-1`; the page callback turns that back into one flow call.
Like the review sheet that comes back from the second programmer: findings on top, his comments
beside them, and a line for your written answer.
"""

import dash_mantine_components as dmc
from dash import html

from agents.da_model_label import model_label
from agents.da_tester_review import ARCH_HEADING, ARCH_PREFIX
from pydantic_classes.da_tester_models import (
    ACCEPT_MAX_CHARS,
    ACCEPT_MIN_CHARS,
    SEVERITY_TEXT,
    FindingRow,
    TesterView,
)
from styles import da_styles

FINDING_ACT_TYPE = "da-finding-act"
FINDING_REASON_TYPE = "da-finding-reason"
REPORT_ID = "da-tester-report"
CHECKS_ID = "da-tester-checks"
FINDINGS_ID = "da-tester-findings"
DROPPED_ID = "da-tester-dropped"
EARLIER_ID = "da-tester-earlier"
REASON_ID = "da-tester-reason"
SEE_FINDINGS_ID = "da-tester-see-findings"  # G9 S2: a button, so every press scrolls
SEE_FINDINGS_TEXT = "See the findings"

REPORT_NOTE = "This report stays in the app. Nothing from it is written to your folder."
FIX_IT_TEXT = "Fix it"
SEND_ALL = "all"  # button id `send:all`: one button for every saved dispute
LABEL_COLOURS = {
    "Ready for your review": "green",
    "Ready with warnings": "yellow",
    "Not passing": "red",
    "Unable to assess": "gray",
}
SEVERITY_COLOUR = {"must_fix": "red", "should_fix": "orange", "fyi": "gray"}
CHECK_STATE_TEXT = {
    "passed": "Passed",
    "failed": "Failed",
    "warning": "Warning",
    "not_run": "Not run",
}
# G9 F3: the name a finding's check shows (check 4 is "Matches the agreement").
FINDING_CHECK_NAMES = {4: "Matches the agreement", 5: "Nothing extra", 6: "Follows the rulebook"}
CITE_STYLE = {"textDecoration": "underline dotted", "cursor": "help"}
ID_STYLE = {"whiteSpace": "nowrap"}  # F7: F-12 never breaks across two lines
WHERE_STYLE = {"overflowWrap": "anywhere"}  # F7: a long path wraps instead of widening the table
CHECK_STATE_COLOUR = {"passed": "green", "failed": "red", "warning": "yellow", "not_run": "gray"}


def layer_c_state(view) -> tuple[str, str]:
    """(text, colour) of the Layer C box on the Build tab (spec section 10)."""
    report = view.tester
    if view.state.step == "b_tester_review":
        return "Reviewing", "blue"
    if report is None or report.review is None or not report.layer_c_ran:
        return "Waiting", "gray"
    if report.label == "Unable to assess":
        return "Unable to assess", "gray"
    if any(r.finding.severity == "must_fix" and r.state != "overruled" for r in report.rows):
        return "Must fix found", "red"
    open_should = any(
        r.finding.severity == "should_fix" and r.state not in ("accepted", "overruled")
        for r in report.rows
    )
    if open_should or report.review.zone_warnings:
        return "Warnings", "yellow"
    return "Passed", "green"


def tester_lines(view) -> list[str]:
    """The extra lines of the "This build" box: findings by severity, and the model used."""
    report = view.tester
    if report is None or report.review is None:
        return []
    counts = {
        key: sum(1 for r in report.rows if r.finding.severity == key) for key in SEVERITY_TEXT
    }
    lines = [
        "Tester findings: "
        + ", ".join(
            f"{counts[key]} {SEVERITY_TEXT[key]}" for key in ("must_fix", "should_fix", "fyi")
        )
    ]
    if report.review.model:
        lines.append(f"Tester model: {model_label(report.review.model)}")
    return lines


def tester_report(report: TesterView | None, can_act: bool, can_fix: bool = False) -> list:
    """The report blocks for the top of the Tests tab. Empty before any review. `can_fix`: Fix it
    is live (Phase 8: only at `b_written`, when the code is in his folder)."""
    if report is None or report.review is None:
        return []
    review = report.review
    banner = [
        dmc.Text(report.label or "Tester review", fw=600, size="sm"),
        dmc.Text(report.summary, size="sm"),
    ]
    if report.reason:  # G5 B3
        banner.append(dmc.Text(report.reason, size="sm", id=REASON_ID))
        if report.rows:
            banner.append(
                dmc.Button(
                    SEE_FINDINGS_TEXT, id=SEE_FINDINGS_ID, variant="subtle", size="compact-sm"
                )
            )
    blocks: list = [
        dmc.Alert(
            banner,
            color=LABEL_COLOURS.get(report.label, "blue"),
            variant="light",
            id=REPORT_ID,
        )
    ]
    if not report.layer_c_ran:
        blocks.append(
            dmc.Text(
                "Layer C did not run in the last round: the tests did not pass.",
                size="sm",
                c="orange",
            )
        )
    blocks.append(_checks_table(report))
    if report.rows:
        blocks.append(_findings_table(report.rows, can_act, can_fix, report.cite_notes))
        blocks += _send_disputes(report.rows, can_act)
    for warning in review.zone_warnings:
        if not warning.startswith(ARCH_PREFIX):
            blocks.append(dmc.Text(warning, size="sm", c="orange"))
    blocks += _architecture(review.zone_warnings)
    blocks += _dropped(report)
    blocks.append(
        dmc.Text(
            f"Reviewed by {model_label(review.model) or 'the Tester'} in {review.calls} call(s).",
            size="xs",
            c=da_styles.MUTED,
        )
    )
    blocks += _earlier(report)
    blocks.append(dmc.Text(REPORT_NOTE, size="xs", c=da_styles.MUTED, id="da-tester-note"))
    return blocks


# --- pieces ---


def _architecture(warnings: list[str]) -> list:
    """B4: the architecture warnings under their own heading. Nothing when there are none."""
    lines = [w.removeprefix(ARCH_PREFIX) for w in warnings if w.startswith(ARCH_PREFIX)]
    if not lines:
        return []
    return [
        dmc.Text(ARCH_HEADING, fw=600, size="sm", id="da-tester-arch"),
        *[dmc.Text(line, size="sm", c="orange") for line in lines],
    ]


def _checks_table(report: TesterView) -> dmc.Table:
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh(t) for t in ("#", "Check", "Result")]))
    body = []
    for check in report.review.checks:
        text = CHECK_STATE_TEXT[check.state]
        if check.state in ("failed", "warning") and check.findings:
            text += f" ({check.findings})"
        body.append(
            dmc.TableTr(
                [
                    dmc.TableTd(dmc.Text(str(check.number), size="xs")),
                    dmc.TableTd(dmc.Text(check.name, size="xs")),
                    dmc.TableTd(dmc.Text(text, size="xs", c=CHECK_STATE_COLOUR[check.state])),
                ]
            )
        )
    return dmc.Table([head, dmc.TableTbody(body)], id=CHECKS_ID, withTableBorder=True)


def _findings_table(
    rows: list[FindingRow], can_act: bool, can_fix: bool, notes: dict[str, str]
) -> dmc.Table:
    heads = ("ID", "Severity", "Where", "Message", "Action")
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh(t) for t in heads]))
    body = [_finding_row(row, can_act, can_fix, notes) for row in rows]
    return dmc.Table([head, dmc.TableTbody(body)], id=FINDINGS_ID, withTableBorder=True)


def _send_disputes(rows: list[FindingRow], can_act: bool) -> list:
    """G5 B5: one button for all saved disputes, with the count of Must fix not disputed."""
    musts = [r for r in rows if r.finding.severity == "must_fix"]
    saved = sum(1 for r in musts if r.state == "disputed")
    if not saved:
        return []
    others = sum(1 for r in musts if r.state == "open")
    noun = "dispute" if saved == 1 else "disputes"
    return [
        dmc.Group(
            [
                _button(f"send:{SEND_ALL}", f"Send {saved} {noun} to my senior", can_act),
                dmc.Text(f"{others} Must fix not disputed", size="xs", c=da_styles.MUTED),
            ],
            gap="sm",
        )
    ]


def check_label(number: int) -> str:
    """G9 F3: "Check 4 · Matches the agreement" (the number alone when the check is unknown)."""
    name = FINDING_CHECK_NAMES.get(number)
    return f"Check {number} · {name}" if name else f"Check {number}"


def cite_tooltip(cite: str, notes: dict[str, str]) -> str:
    """G9 F3: the plain meaning of a cite, "" when there is none (PLAN:, AC-n, unknown)."""
    return notes.get(cite, "")


def _cite(cite: str, notes: dict[str, str]):
    """The cite text; with a meaning it can be focused with the keyboard and shows a tooltip."""
    text = cite or "-"
    meaning = cite_tooltip(cite, notes)
    if not meaning:
        return dmc.Text(text, size="xs", span=True)
    return dmc.Tooltip(
        html.Span(text, tabIndex=0, style=CITE_STYLE),
        label=meaning,
        events={"hover": True, "focus": True, "touch": False},
        multiline=True,
        w=320,
    )


def _finding_row(
    row: FindingRow, can_act: bool, can_fix: bool, notes: dict[str, str] | None = None
) -> dmc.TableTr:
    item = row.finding
    where = f"{item.file}:{item.line}" if item.file else "-"
    # F7: the check and the cited rule sit under the message as one dimmed line.
    detail = dmc.Text(
        [f"{check_label(item.check)} · Cites: ", _cite(item.cites, notes or {})],
        size="xs",
        c=da_styles.MUTED,
    )
    message = [dmc.Text(item.message, size="xs")]
    if item.quote:
        message.append(dmc.Text(item.quote, size="xs", ff="monospace", c=da_styles.MUTED))
    message.append(detail)
    # G5 B5: a Must fix whose dispute the senior accepted shows as FYI
    shown = "fyi" if item.severity == "must_fix" and row.state == "overruled" else item.severity
    return dmc.TableTr(
        [
            dmc.TableTd(dmc.Text(item.finding_id, size="xs", fw=600, style=ID_STYLE)),
            dmc.TableTd(dmc.Text(SEVERITY_TEXT[shown], size="xs", c=SEVERITY_COLOUR[shown])),
            dmc.TableTd(dmc.Text(where, size="xs", ff="monospace", style=WHERE_STYLE)),
            dmc.TableTd(dmc.Stack(message, gap=2)),
            dmc.TableTd(_actions(row, can_act, can_fix)),
        ]
    )


def _actions(row: FindingRow, can_act: bool, can_fix: bool):
    item = row.finding
    if item.severity == "fyi":
        return dmc.Text("-", size="xs")
    if row.state == "overruled":  # Phase 10: a senior's decision, no button left to press
        who = row.actor.removeprefix("senior:") or "a senior"
        what = "Dispute accepted" if item.severity == "must_fix" else "Overruled"
        return dmc.Text(f"{what} by {who}: {row.reason}", size="xs")
    if item.severity == "must_fix":
        if row.state == "kept":
            who = row.actor.removeprefix("senior:") or "a senior"
            return dmc.Text(f"Kept by {who}: {row.reason}", size="xs")
        if row.state == "sent":
            return dmc.Text(f"Disputed, with your senior: {row.reason}", size="xs")
        if row.state == "disputed":  # G5 B5: saved, not sent yet
            return dmc.Stack(
                [
                    dmc.Text(f"Disputed, not sent yet: {row.reason}", size="xs"),
                    _with_reason(item.finding_id, "dispute", "Edit", can_act, row.reason),
                    _button(f"withdraw:{item.finding_id}", "Withdraw", can_act, variant="default"),
                ],
                gap=4,
            )
        return _with_reason(item.finding_id, "dispute", "Dispute", can_act)
    if row.state == "accepted":
        return dmc.Stack(
            [
                dmc.Text(f"Accepted: {row.reason}", size="xs"),
                _button(f"reopen:{item.finding_id}", "Reopen", can_act),
            ],
            gap=4,
        )
    return dmc.Stack(
        [
            _with_reason(item.finding_id, "accept", "Accept, with reason", can_act),
            _button(f"fixit:{item.finding_id}", FIX_IT_TEXT, can_fix, variant="default"),
        ],
        gap=4,
    )


def _with_reason(
    finding_id: str, action: str, label: str, can_act: bool, value: str = ""
) -> dmc.Stack:
    return dmc.Stack(
        [
            dmc.Textarea(
                id={"type": FINDING_REASON_TYPE, "index": finding_id},
                value=value,
                placeholder=f"Reason ({ACCEPT_MIN_CHARS} to {ACCEPT_MAX_CHARS} characters)",
                autosize=True,
                minRows=1,
                maxRows=4,
                disabled=not can_act,
                inputProps={"maxLength": ACCEPT_MAX_CHARS},
            ),
            _button(f"{action}:{finding_id}", label, can_act),
        ],
        gap=4,
    )


def _button(index: str, label: str, can_act: bool, variant: str = "filled") -> dmc.Button:
    return dmc.Button(
        label,
        id={"type": FINDING_ACT_TYPE, "index": index},
        size="compact-xs",
        variant=variant,
        disabled=not can_act,
    )


def _dropped(report: TesterView) -> list:
    if not report.dropped:
        return []
    count = len(report.dropped)
    lines = [
        dmc.Text(
            f"{count} Tester finding{'s were' if count != 1 else ' was'} dropped because "
            "their evidence did not check out.",
            size="sm",
            id=DROPPED_ID,
        )
    ]
    items = [
        dmc.Text(
            f"{item.file or '-'}:{item.line} {item.cites or '-'}: {item.message} "
            f"(dropped: {item.reject_reason})",
            size="xs",
            c=da_styles.MUTED,
        )
        for item in report.dropped
    ]
    lines.append(
        dmc.Accordion(
            dmc.AccordionItem(
                [dmc.AccordionControl("Show dropped"), dmc.AccordionPanel(dmc.Stack(items, gap=2))],
                value="dropped",
            ),
            chevronPosition="left",
        )
    )
    return lines


def _earlier(report: TesterView) -> list:
    if not report.earlier:
        return []
    items = []
    for review in report.earlier:
        counts = {
            key: sum(1 for f in review.findings if f.kept and f.severity == key)
            for key in SEVERITY_TEXT
        }
        items.append(
            dmc.Text(
                f"Review {review.review_number} (round {review.round}): "
                f"{counts['must_fix']} Must fix, {counts['should_fix']} Should fix, "
                f"{counts['fyi']} FYI. {review.label}",
                size="xs",
            )
        )
    return [
        dmc.Accordion(
            dmc.AccordionItem(
                [
                    dmc.AccordionControl("Earlier reviews"),
                    dmc.AccordionPanel(dmc.Stack(items, gap=2)),
                ],
                value="earlier",
            ),
            chevronPosition="left",
            id=EARLIER_ID,
        )
    ]
