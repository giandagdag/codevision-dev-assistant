"""The Admin console "AI scorecard" tab (Fix G41, Part D). Presentation only.

The shell is fixed; `da_admin_scorecard_callbacks.py` fills it when the tab opens. AS400 picture: a
WRKSBMJOB line for the test run on top, and below it the spooled result with a drill-down panel."""

from datetime import timedelta

import dash_mantine_components as dmc
from dash import dcc, html

from agents.da_admin_job import _duration_text, percent, progress_line
from agents.da_scorecard_scores import (
    BETTER,
    BUILD_COLUMNS,
    FALSE_READY,
    GUARDED,
    WORSE,
    Verdict,
    build_row,
    built_text,
    compared_with,
    false_ready,
    hand_line,
    outcome_word,
    red_numbers,
    request_score,
    tokens_of,
    total,
)
from agents.da_scorecard_store import CANNOT_READ, NOTE_LIMIT, StoredRun
from layouts.da_admin_card import admin_card
from pydantic_classes.da_scorecard_models import Asked, BuildResult, ScorecardRun, TryResult
from styles import da_admin_styles as admin_styles
from styles import da_styles
from web.da_web_components import format_singapore_time

TOP_ID = "da-score-top"
RUN_ID = "da-score-run"
FULL_ID = "da-score-full"
KIND_ID = "da-score-kind"  # True when the question box was opened by the button of the full check
BUILDS_ID = "da-score-builds"
WHY_OFF_ID = "da-score-why-off"
STOP_ID = "da-score-stop"
STOP_BOX_ID = "da-score-stop-box"
PROGRESS_ID = "da-score-progress"
POLL_ID = "da-score-poll"
REFRESH_ID = "da-score-refresh"
MODAL_ID = "da-score-modal"
MODAL_TEXT_ID = "da-score-modal-text"
START_ID = "da-score-start"
CANCEL_ID = "da-score-cancel"
SHOWN_ID = "da-score-shown"
AGAINST_ID = "da-score-against"
TABLE_ID = "da-score-table"
PICK_ID = "da-score-pick"
DETAIL_ID = "da-score-detail"
HAND_ERROR_ID = "da-score-hand-error"
RUNS_ID = "da-score-runs"
PDF_ID = "da-score-pdf"
PDF_FILE_ID = "da-score-pdf-file"
ROW_TYPE = "da-score-row"
NOTE_TYPE = "da-score-note"
MARK_TYPE = "da-score-mark"

POLL_MS = 3000
SHOW, HIDE = {"display": "block"}, {"display": "none"}
RUN_LABEL = "Run the quick check"
FULL_LABEL = "Run the full check"
STARTER_RULES = (
    "This run used the starter rules that come with the app, not your live rules. "
    "So a changed rule never looks like a worse model."
)
LIMITS = (
    "20 requests are a sample: a good score does not prove that every request goes well. Small "
    "differences are normal, so only 6 points or more count."
)
NO_RUN = "No scorecard yet. The first run gives the numbers that later runs are compared with."
NO_PROGRAMS = (
    "This run was a quick check, so no programs were built. To see the programs of a full check, "
    "choose that run in the box \"Run\" above."
)
PROGRAMS_NOTE = (
    "A full check also builds 6 of the requests, once each, and tests every program with our own "
    "fixed cases. The AI never sees those cases. This count is never added to the score."
)
PICK_A_ROW = "Click a request in the table to see its tries."
STATUS_WORDS = {
    "running": "Running", "complete": "Complete", "stopped": "Stopped",
    "unreachable": "Stopped: the AI cannot be reached", "interrupted": "Interrupted",
    "error": "Stopped on an app error",
}  # fmt: skip
HOW_WORDS = {
    "prepared": "prepared answer", "recommended": "recommended option", "simplest": "fallback",
}  # fmt: skip


def scorecard_shell() -> html.Div:
    """The fixed frame: the buttons and boxes the callbacks fill."""
    run = admin_card(
        "Latest result",
        html.Div(
            [
                dcc.Store(id=REFRESH_ID),
                dcc.Store(id=PICK_ID),
                dcc.Store(id=KIND_ID, data=False),
                dcc.Interval(id=POLL_ID, interval=POLL_MS, disabled=True),
                _start_box(),
                html.Div(id=TOP_ID),
                dmc.Group(
                    [
                        dmc.Button(RUN_LABEL, id=RUN_ID, disabled=True),
                        dmc.Button(FULL_LABEL, id=FULL_ID, disabled=True, variant="light"),
                        html.Div(
                            dmc.Button("Stop", id=STOP_ID, color="red", variant="light"),
                            id=STOP_BOX_ID, style=HIDE,
                        ),
                        dmc.Text("", id=WHY_OFF_ID, size="sm", c=da_styles.MUTED),
                    ],
                    mt="md",
                ),
                html.Div(id=PROGRESS_ID),
            ]
        ),
        "🎯",
    )  # fmt: skip
    table = admin_card(
        "The 20 requests",
        html.Div(
            [
                dmc.Group(
                    [
                        dmc.Select(id=SHOWN_ID, label="Run", data=[], w=330, clearable=True,
                                   placeholder="The newest run"),
                        dmc.Select(id=AGAINST_ID, label="Compare with", data=[], w=330,
                                   clearable=True, placeholder="The last complete run before it"),
                        dmc.Button("Download as PDF", id=PDF_ID, variant="default", disabled=True),
                        dcc.Download(id=PDF_FILE_ID),
                    ],
                    mb="sm", align="flex-end",
                ),
                html.Div(id=TABLE_ID),
            ]
        ),
        "📋",
    )  # fmt: skip
    detail = admin_card(
        "The tries of one request",
        html.Div([dmc.Text("", id=HAND_ERROR_ID, c="red", size="sm"), html.Div(id=DETAIL_ID)]),
        "🔎",
    )
    programs = admin_card("The 6 programs", html.Div(id=BUILDS_ID), "🧩")
    runs = admin_card("Earlier runs", html.Div(id=RUNS_ID), "🗂")
    return html.Div([run, table, detail, programs, runs], style=admin_styles.CARD_STACK)


def _start_box() -> dmc.Modal:
    return dmc.Modal(
        [
            dmc.Text("", id=MODAL_TEXT_ID, size="sm"),
            dmc.Group(
                [dmc.Button("Start", id=START_ID),
                 dmc.Button("Cancel", id=CANCEL_ID, variant="default")],
                mt="md",
            ),
        ],
        id=MODAL_ID, opened=False, title=start_title(False), withCloseButton=False,
    )  # fmt: skip


def start_title(full: bool) -> str:
    return f"{FULL_LABEL if full else RUN_LABEL}?"


def start_text(requests: int, model: str, took: timedelta | None) -> str:
    """D2. `requests`: how many AI calls the last complete run made, else an estimate."""
    time = f"Last time it took {_duration_text(took)}." if took else "It is not known yet how long."
    return f"This sends about {requests:,} requests to {model}. {time} Developers go first."


# --- the top card and the progress ---


def verdict_line(run: ScorecardRun, found: Verdict) -> html.Div:
    """The verdict in one sentence, with a colour, and the score."""
    colour = {WORSE: "red", BETTER: "green"}.get(found.word, "blue")
    if red_numbers(run) or false_ready(run):
        colour = "red"
    score = [dmc.Text(f"{total(run)} of {run.size}", fw=700, size="lg", c=da_styles.NAVY)]
    if run.full:  # beside the score and never added to it (Fix G42 E6)
        words = f"Built and correct: {built_text(run)}"
        score.append(dmc.Text(words, fw=700, size="lg", c=da_styles.NAVY))
    return html.Div(
        [
            dmc.Group(
                [
                    dmc.Badge(found.word, size="lg", tt="none", variant="light",
                              style={**admin_styles.pill_style(colour), "maxWidth": "none"}),
                    *score,
                ]
            ),
            dmc.Text(f"{found.why} {compared_with(found)}".strip(), size="sm", mt=4),
        ]
    )  # fmt: skip


def top_content(run: ScorecardRun | None, found: Verdict | None):
    """D1: the latest verdict, score, model and date."""
    if run is None:
        return dmc.Text(NO_RUN, size="sm")
    return html.Div(
        [verdict_line(run, found), *[dmc.Text(line, size="sm") for line in facts(run)]]
    )


def when(run: ScorecardRun) -> str:
    return format_singapore_time(run.started)


def models_text(run: ScorecardRun) -> str:
    """The models that answered, as the server named them. One name when they are all the same."""
    names = set(run.models.values())
    if len(names) == 1:
        return names.pop()
    return ", ".join(f"{role}: {name}" for role, name in sorted(run.models.items())) or "not known"


def facts(run: ScorecardRun) -> list[str]:
    """What the run was made with, and what was counted in it (C2, C5)."""
    lines = [
        f"{STATUS_WORDS[run.status]}. {when(run)}, started by {run.who}. "
        f"App version {run.app_version}, test set {run.set_number}.",
        f"Model, as the AI server reported it: {models_text(run)}",
    ]
    if run.ai_settings:
        shown = "; ".join(f"{name}: {value}" for name, value in run.ai_settings.items())
        lines.append(f"AI settings: {shown}")
    if run.tries:
        lines.append(_counts_line(run.tries))
    if run.builds:
        lines.append(f"The programs, our own cases {run.checks_number}: {_counts_line(run.builds)}")
    return [*lines, STARTER_RULES]


def _counts_line(tries: list[TryResult] | list[BuildResult]) -> str:
    def add(name: str) -> int:
        return sum(getattr(t, name) or 0 for t in tries)

    asked = sum(len(t.asked) for t in tries)
    parts = [
        f"{asked} questions asked",
        *([f"{add('asked_twice')} asked twice"] if isinstance(tries[0], TryResult) else []),
        f"{add('calls')} AI calls", f"{add('unusable')} unusable replies",
        f"{add('cut')} cut-off replies",
    ]  # fmt: skip
    tokens = [n for n in map(tokens_of, tries) if n is not None]
    if tokens:
        parts.append(f"{sum(tokens):,} tokens")
    return f"{', '.join(parts)}, {add('seconds') / 60:.1f} minutes."


def progress_content(status: dict) -> list:
    """D3: "12 of 60 done. Now: number 13, ... About 40 min left", and the bar."""
    if not status:
        return []
    return [
        dmc.Text(progress_line(status), size="sm", mt="md"),
        dmc.Progress(value=percent(status), size="sm"),
        dmc.Text(f"Started by {status.get('started_by', '')}", size="xs", c=da_styles.MUTED),
    ]


# --- the table (D4) ---

COLUMNS = ("No.", "Type", "Request", "This run", "Last run", "Change", "Questions asked")


def table_content(run: ScorecardRun | None, found: Verdict | None, picked: int | None = None):
    if run is None:
        return dmc.Text(NO_RUN, size="sm")
    red = set(red_numbers(run))
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh(name) for name in COLUMNS]))
    rows = [_row(run, found, row, row.number in red, row.number == picked) for row in run.rows]
    return html.Div(
        [
            verdict_line(run, found),
            dmc.Text(LIMITS, size="xs", c=da_styles.MUTED, mb="xs"),
            dmc.Table([head, dmc.TableTbody(rows)], withTableBorder=True),
        ]
    )


def _row(run: ScorecardRun, found: Verdict, row, red: bool, picked: bool):
    tries = [t for t in run.tries if t.number == row.number]
    earlier = found.earlier
    change = found.changes.get(row.number, 0)
    cells = [
        str(row.number), row.type,
        # The click of this button goes up to the row, so the keyboard works too.
        html.Button(row.name, type="button", style=NAME_BUTTON, title="Show the tries"),
        dmc.Badge(
            f"{request_score(run, row.number)} of {run.attempts}" if tries else "Not run yet",
            variant="light", tt="none", style=admin_styles.pill_style("red" if red else "blue"),
        ),
        f"{request_score(earlier, row.number)} of {earlier.attempts}" if earlier else "",
        f"{change:+d}" if change else "",
        str(sum(len(t.asked) for t in tries)),
    ]  # fmt: skip
    if red:
        cells[3] = dmc.Group([cells[3], dmc.Text("Must pass", size="xs", c="red")], gap=6)
    style = {"cursor": "pointer", "borderBottom": f"1px solid {da_styles.LINE}"}
    if picked:
        style["background"] = admin_styles.BLUE_LIGHT
    return html.Tr(
        [dmc.TableTd(cell) for cell in cells],
        id={"type": ROW_TYPE, "number": row.number}, style=style,
    )  # fmt: skip


NAME_BUTTON = {"background": "none", "border": 0, "padding": 0, "cursor": "pointer",
               "color": da_styles.BLUE, "font": "inherit", "textAlign": "left"}  # fmt: skip


# --- the tries of one request (D5, D6) ---


def detail_content(run: ScorecardRun | None, number: int | None):
    row = next((r for r in run.rows if r.number == number), None) if run else None
    if row is None:
        return dmc.Text(PICK_A_ROW, size="sm", c=da_styles.MUTED)
    tries = [t for t in run.tries if t.number == number]
    guard = " This kind must always pass." if row.type in GUARDED else ""
    return dmc.Stack(
        [
            dmc.Text(f"Number {row.number}: {row.name} ({row.type}).{guard}", fw=600),
            *[_try_box(run, t) for t in tries],
            *([] if tries else [dmc.Text("Not run yet.", size="sm")]),
        ],
        gap="sm",
    )


def _try_box(run: ScorecardRun, t: TryResult):
    colour = "green" if t.counts_as_passed else "red"
    parts = [
        dmc.Group(
            [
                dmc.Text(f"Try {t.attempt}", fw=600, size="sm"),
                dmc.Badge(outcome_word(t), variant="light", tt="none",
                          style=admin_styles.pill_style(colour)),
                *([dmc.Badge("Check by hand", variant="light", tt="none",
                             style=admin_styles.pill_style("amber"))]
                  if t.by_hand and t.hand is None else []),
            ]
        ),
        dmc.Text(t.reason, size="sm"),
    ]  # fmt: skip
    if t.hand:
        parts.append(dmc.Text(hand_line(t), size="sm", fw=600))
    parts += [
        dmc.Text(f"{'✓ Found' if there else '✗ Not found: check by hand'}: {name}", size="sm")
        for name, there in t.points.items()
    ]
    parts += _talk_parts(t)
    if t.by_hand and run.status != "running":
        parts.append(_hand_form(run, t))
    return dmc.Paper(dmc.Stack(parts, gap=6), withBorder=True, p="sm")


def _talk_parts(t: TryResult | BuildResult) -> list:
    """What was counted, the questions with their answers, and the requirement."""
    parts = [dmc.Text(_counts_line([t]), size="xs", c=da_styles.MUTED)]
    if t.asked:
        title = html.Summary(f"Questions and answers ({len(t.asked)})")
        parts.append(html.Details([title, *map(_qa, t.asked)]))
    if t.requirement:  # the reason above says whether it was agreed
        text = dmc.Text(t.requirement, size="xs", style={"whiteSpace": "pre-wrap"})
        parts.append(html.Details([html.Summary("Requirement"), text]))
    return parts


def _qa(asked: Asked):
    return html.Div(
        [
            dmc.Text(asked.question, size="sm", style={"whiteSpace": "pre-wrap"}),
            dmc.Text(f"Answer ({HOW_WORDS[asked.how]}): {asked.answer}", size="sm",
                     c=da_styles.MUTED),
        ],
        style=admin_styles.ROW,
    )  # fmt: skip


def _hand_form(run: ScorecardRun, t: TryResult):
    """The ids name the run, so a click never lands on another run than the one on the screen."""
    key = {"run": run.run_id, "number": t.number, "attempt": t.attempt}
    return dmc.Group(
        [
            dmc.TextInput(
                id={"type": NOTE_TYPE, **key}, w=420, size="xs",
                label=f"Your own look: a short note (up to {NOTE_LIMIT} characters)",
            ),
            dmc.Button("Pass", id={"type": MARK_TYPE, "passed": 1, **key}, size="xs",
                       variant="light", color="green"),
            dmc.Button("Not pass", id={"type": MARK_TYPE, "passed": 0, **key}, size="xs",
                       variant="light", color="red"),
        ],
        align="flex-end", gap="xs",
    )  # fmt: skip


# --- the 6 programs of a full check (Fix G42 E5) ---


def builds_content(run: ScorecardRun | None, found: Verdict | None):
    note = dmc.Text(PROGRAMS_NOTE, size="xs", c=da_styles.MUTED, mb="xs")
    if run is None or not run.full:
        return html.Div([note, dmc.Text(NO_PROGRAMS if run else NO_RUN, size="sm")])
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh(name) for name in BUILD_COLUMNS]))
    red = set(false_ready(run))
    rows = [_program_row(build_row(run, found, n), n in red) for n in run.to_build]
    return html.Div(
        [
            note,
            dmc.Table([head, dmc.TableTbody(rows)], withTableBorder=True),
            dmc.Stack([_program_box(run, build) for build in run.builds], gap="sm", mt="md"),
        ]
    )


def _program_row(texts: list[str], red: bool):
    cells: list = [*texts]
    place = BUILD_COLUMNS.index("Result")
    colour = {"Pass": "green", "Not pass": "red"}.get(texts[place], "blue")
    cells[place] = dmc.Badge(
        texts[place], variant="light", tt="none", style=admin_styles.pill_style(colour)
    )
    if red:
        cells[place] = dmc.Stack(
            [cells[place], dmc.Text(FALSE_READY, size="xs", c="red", fw=700)], gap=2
        )
    return dmc.TableTr([dmc.TableTd(cell) for cell in cells])


def _program_box(run: ScorecardRun, build: BuildResult):
    """One program, closed until it is clicked: every case of our own, and how it was agreed."""
    name = next(row.name for row in run.rows if row.number == build.number)
    cases = [
        dmc.Text(
            f"{'✓' if case.passed else '✗'} {case.name}{' (negative)' if case.negative else ''}"
            f"{': ' if case.message else ''}{case.message}",
            size="sm", style={"whiteSpace": "pre-wrap", "overflowWrap": "anywhere"},
        )
        for case in build.checks
    ]  # fmt: skip
    inside = [dmc.Text(build.reason, size="sm"), *cases, *_talk_parts(build)]
    title = html.Summary(f"Number {build.number}: {name}")
    return dmc.Paper(
        html.Details([title, dmc.Stack(inside, gap=6, mt="xs")]), withBorder=True, p="sm"
    )


# --- the list of runs (D7) ---


def run_label(run: ScorecardRun) -> str:
    """One line for the two choice boxes."""
    built = f", built {built_text(run)}" if run.full else ""
    state = "" if run.status == "complete" else f", {STATUS_WORDS[run.status].lower()}"
    return f"{when(run)}: {total(run)} of {run.size}{built}{state}"


def runs_content(runs: list[StoredRun]):
    if not runs:
        return dmc.Text(NO_RUN, size="sm")
    names = ("Date", "Started by", "Status", "Score", "Built", "Model", "Test set", "App version")
    head = dmc.TableThead(dmc.TableTr([dmc.TableTh(name) for name in names]))
    return dmc.Table(
        [head, dmc.TableTbody([_run_row(stored) for stored in runs])], withTableBorder=True
    )


def _run_row(stored: StoredRun):
    run = stored.run
    if run is None:
        date = format_singapore_time(stored.started) if stored.started else stored.run_id
        cells = [date, "", dmc.Text(CANNOT_READ, size="sm", c="red"), "", "", "", "", ""]
    else:
        cells = [
            when(run), run.who, STATUS_WORDS[run.status], f"{total(run)} of {run.size}",
            built_text(run), models_text(run), str(run.set_number), run.app_version,
        ]  # fmt: skip
    return dmc.TableTr([dmc.TableTd(cell) for cell in cells])
