"""Fix G41 D8: one scorecard run as a PDF, with the PDF maker of the test report. Pure code: the
run, its verdict and the fact lines of the tab in, PDF bytes out."""

from agents.da_evidence_helper import hide_secret
from agents.da_pdf_writer import PdfReport
from agents.da_scorecard_scores import (
    Verdict,
    hand_line,
    outcome_word,
    red_numbers,
    request_score,
    total,
)
from pydantic_classes.da_scorecard_models import ScorecardRun, TryResult
from web.da_web_components import format_singapore_time

ROW_COLUMNS = [("No.", 5), ("Type", 13), ("Request", 38), ("This run", 18), ("Last run", 9),
               ("Change", 7), ("Questions", 10)]  # fmt: skip
TRY_COLUMNS = [("No.", 5), ("Try", 5), ("Result", 10), ("Why", 80)]


def pdf_file_name(run: ScorecardRun) -> str:
    return f"ai-scorecard-{run.run_id.removeprefix('run-')}.pdf"


def scorecard_pdf(run: ScorecardRun, found: Verdict, facts: list[str]) -> bytes:
    """`facts`: the lines under the verdict on the tab, the starter rules included."""
    title = f"AI scorecard {format_singapore_time(run.started)}"
    pdf = PdfReport(title)
    pdf.heading(title)
    pdf.paragraph(f"{found.word}. Score: {total(run)} of {run.size}.", bold=True)
    if found.why:
        pdf.paragraph(found.why)
    if found.earlier:
        pdf.paragraph(f"Compared with {format_singapore_time(found.earlier.started)}.")
    for line in facts:
        pdf.paragraph(line)
    pdf.heading(f"The {len(run.rows)} requests")
    red = set(red_numbers(run))
    pdf.table(ROW_COLUMNS, [_row(run, found, row, row.number in red) for row in run.rows])
    # The tries that passed with every key point need no reader.
    look = [t for t in run.tries if t.by_hand or not t.counts_as_passed]
    if look:
        pdf.heading("Tries that did not pass, or to check by hand")
        look.sort(key=lambda t: (t.number, t.attempt))
        pdf.table(
            TRY_COLUMNS, [[str(t.number), str(t.attempt), outcome_word(t), _why(t)] for t in look]
        )
    return pdf.to_bytes()


def _row(run: ScorecardRun, found: Verdict, row, red: bool) -> list[str]:
    tries = [t for t in run.tries if t.number == row.number]
    score = f"{request_score(run, row.number)} of {run.attempts}" if tries else "Not run yet"
    earlier, change = found.earlier, found.changes.get(row.number, 0)
    return [
        str(row.number), row.type, row.name,
        f"{score}, must pass" if red else score,  # in words, because the PDF has no red
        f"{request_score(earlier, row.number)} of {earlier.attempts}" if earlier else "",
        f"{change:+d}" if change else "",
        str(sum(len(t.asked) for t in tries)),
    ]  # fmt: skip


def _why(t: TryResult) -> str:
    missing = [f"Not found: {name}" for name, there in t.points.items() if not there]
    return hide_secret("\n".join(line for line in (t.reason, *missing, hand_line(t)) if line))
