"""Lay the rule impact report out as a PDF (Upgrade H, P4 and P5). Pure code: dict in, bytes out.

Six pages: Summary, By capability, Risk, Modules, Open requests, Notes. The PDF shows line numbers,
never code text, and module paths from `src/` down. Risk is also written as a word (LOW, MEDIUM,
HIGH) next to its colour, because the writer keeps ASCII only and colour alone is not enough.

The report dict (built by the report job, step 11):
  draft_id, base_version, user, when (text), changes [{item, old, new}],
  rows (module_rows rows, each may carry "capability"), estimate (estimate()),
  open_requests [{request_id, title, version}], coverage_lines [text], not_checked [text],
  agent_note (text, only when the Agent standard card changed after the last rebuild).
"""

from agents.da_pdf_writer import PdfReport
from agents.da_rule_impact_ai import COULD_NOT_CHECK
from agents.da_rule_impact_risk import HIGH, LOW, MEDIUM
from styles.da_admin_styles import AMBER, GREEN, RED
from styles.da_styles import BLUE, MUTED, NAVY

NOT_PLACED = "Not placed"
CUT = 300  # characters of an old or new value shown on the Summary page
RISK_COLOUR = {LOW: GREEN, MEDIUM: AMBER, HIGH: RED}
MODULE_COLUMNS = [("Module", 27), ("Capability", 11), ("Rule", 8), ("Hits", 5), ("Lines", 14),
                  ("Used by", 7), ("Risk", 8), ("Est. hours", 7), ("How found", 13)]  # fmt: skip
# G31 V5: the same columns with "Agent readers", used only when the rows have that number
AGENT_COLUMNS = [("Module", 22), ("Capability", 11), ("Rule", 8), ("Hits", 5), ("Lines", 14),
                 ("Used by", 7), ("Agent readers", 7), ("Risk", 8), ("Est. hours", 7),
                 ("How found", 11)]  # fmt: skip
REQUEST_COLUMNS = [("Request", 20), ("Title", 55), ("Pinned version", 25)]
HOURS_NOTE = ("Hours are a rough guide: minutes per line touched plus a fixed amount per module, "
              "rounded up to the next half hour.")
NO_TESTS_NOTE = ("CodeVision has no automated tests, so a logic change is never rated LOW and "
                 "every change needs a manual check.")
NO_REQUESTS_NOTE = "No open request is affected."
REQUESTS_NOTE = "Each of these requests keeps its pinned version; nothing changes for it."


def pdf_file_name(base_version: int, draft_id: str) -> str:
    """P6: the download name."""
    return f"rule-impact-v{base_version}-{draft_id}.pdf"


def _short(value) -> str:
    text = str(value)
    return text if len(text) <= CUT else text[:CUT] + "..."


def _lines_text(lines: list[int]) -> str:
    shown = ", ".join(str(n) for n in lines[:6])
    return shown + (f" (+{len(lines) - 6} more)" if len(lines) > 6 else "")


def _count_by(rows: list[dict], key) -> dict[str, int]:
    """Distinct modules per key value."""
    seen: dict[str, set[str]] = {}
    for row in rows:
        seen.setdefault(key(row), set()).add(row["module"])
    return {name: len(modules) for name, modules in seen.items()}


def _summary_page(pdf: PdfReport, report: dict) -> None:
    rows, estimate = report["rows"], report["estimate"]
    pdf.heading("Rule impact report: summary")
    pdf.paragraph(
        f"Draft {report['draft_id']} on rulebook v{report['base_version']}, "
        f"made by {report['user']} on {report['when']}."
    )
    pdf.tiles([
        ("Modules affected", estimate["modules"]),
        ("Hits", sum(r["hits"] for r in rows)),
        ("HIGH risk", estimate["high"]),
        ("Open requests", len(report["open_requests"])),
    ], colour=NAVY)  # fmt: skip
    pdf.heading("What changed")
    changes = report["changes"]
    pdf.table(
        [("Item", 24), ("Old", 38), ("New", 38)],
        [[c["item"], _short(c["old"]), _short(c["new"])] for c in changes]
        or ["No changes listed."],
    )


def _capability_page(pdf: PdfReport, rows: list[dict]) -> None:
    checked = [r for r in rows if r["how"] != COULD_NOT_CHECK]
    counts = _count_by(checked, lambda r: r.get("capability") or NOT_PLACED)
    ordered = sorted(counts.items(), key=lambda kv: (kv[0] == NOT_PLACED, -kv[1], kv[0]))
    pdf.heading("By capability")
    pdf.bar_chart(
        "Affected modules per capability",
        [(name, n, MUTED if name == NOT_PLACED else BLUE) for name, n in ordered],
        note="Not placed = the module has no capability tag yet.",
    )


def _risk_page(pdf: PdfReport, rows: list[dict]) -> None:
    pdf.heading("Risk")
    by_risk = _count_by([r for r in rows if r["risk"]], lambda r: r["risk"])
    pdf.bar_chart(
        "Affected modules per risk",
        [(w, by_risk.get(w, 0), RISK_COLOUR[w]) for w in (LOW, MEDIUM, HIGH)],
    )
    reasons: dict[str, int] = {}
    for row in rows:
        if row["reason"]:
            reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
    pdf.heading("Reasons")
    pdf.table([("Reason", 80), ("Rows", 20)], [[k, str(v)] for k, v in sorted(reasons.items())]
              or ["No risk was rated."])


def _module_rows(rows: list[dict]) -> list:
    return [[r["module"], r.get("capability") or NOT_PLACED, r["item"], str(r["hits"]),
             _lines_text(r["lines"]), str(r["users"]),
             *([str(r["agent_readers"])] if "agent_readers" in r else []),
             r["risk"] or "-", f"{r['hours']:g}" if r["risk"] else "-", r["how"]]
            for r in rows]  # fmt: skip


def _modules_page(pdf: PdfReport, rows: list[dict]) -> None:
    pdf.heading("Modules")
    # every row of a report has the number, or none has (a report from before G31, no agent data)
    columns = AGENT_COLUMNS if rows and "agent_readers" in rows[0] else MODULE_COLUMNS
    pdf.table(columns, _module_rows(rows) or ["No module is affected."])


def _requests_page(pdf: PdfReport, requests: list[dict]) -> None:
    pdf.heading("Open requests")
    if not requests:
        pdf.paragraph(NO_REQUESTS_NOTE)
        return
    pdf.paragraph(REQUESTS_NOTE)
    pdf.table(REQUEST_COLUMNS, [[r["request_id"], r["title"], f"v{r['version']}"]
                                for r in requests])  # fmt: skip


def _notes_page(pdf: PdfReport, report: dict) -> None:
    estimate = report["estimate"]
    pdf.heading("Notes")
    pdf.paragraph(
        f"Estimate: about {estimate['hours']:g} hours, {estimate['lines']} lines in "
        f"{estimate['modules']} modules, {estimate['ai_rounds']} AI build rounds."
    )
    pdf.paragraph(HOURS_NOTE)
    for line in report["coverage_lines"]:
        pdf.paragraph(line)
    pdf.paragraph(NO_TESTS_NOTE)
    if report.get("agent_note"):  # G31 S4: the card changed after the last rebuild
        pdf.paragraph(report["agent_note"])
    if report.get("other_notes"):
        pdf.heading("Other effects")
        for line in report["other_notes"]:
            pdf.paragraph("- " + line)
    if report["not_checked"]:
        pdf.heading("Not checked against the code")
        for line in report["not_checked"]:
            pdf.paragraph("- " + line)


def build_pdf(report: dict) -> bytes:
    """The whole report as PDF bytes."""
    footer = f"Rule impact report {report['draft_id']} (rulebook v{report['base_version']})"
    pdf = PdfReport(footer)
    rows = report["rows"]
    _summary_page(pdf, report)
    for page in (
        lambda: _capability_page(pdf, rows),
        lambda: _risk_page(pdf, rows),
        lambda: _modules_page(pdf, rows),
        lambda: _requests_page(pdf, report["open_requests"]),
        lambda: _notes_page(pdf, report),
    ):
        pdf.page_break()
        page()
    return pdf.to_bytes()
