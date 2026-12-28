"""G38 T3 and T9: what must stay the same. Written before any G38 source line: the two catalog
buttons with every control behind them, and one Enhance search from the text to the AI messages."""

import hashlib

import pytest

from agents import da_enhance_flow as enhance
from agents.da_approach_agent import ApproachContext, format_enhance
from agents.da_enhance_agent import build_today_prompt
from agents.da_search_index import FakeSearchIndex, IndexData, IndexPiece
from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from layouts.da_admin_page import TAB_CAPABILITY, tab_content
from layouts.da_enhance_panel import enhance_buttons, find_panel
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_tree import all_text
from tests.test_da_admin_catalog_screen import ADMIN, add_row
from tests.test_da_admin_page import walk
from tests.test_da_enhance_approach import make_discovery

LIMITS = "src/agents/limits_expiry_report.py"
ODD = "src/agents/tidy_helper.py"
# Read from the code before G38: (how many items have an id, a fingerprint of all those ids).
CATALOG_TODAY = ((17, "1381c44fa6a9c2ed"), (40, "24dfea589817622b"))
# The fingerprint of the "what does it do today" message, read again when G45 added its lines.
TODAY_PROMPT = "fd22c3f001541bb7"


@pytest.fixture(autouse=True)
def own_index(monkeypatch, tmp_path):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


# --- T3: the catalog ---


def ids_in(content, pane: str) -> list[str]:
    """The id of every item inside a pane, in the order they are drawn."""
    box = next(c for c in walk(content) if getattr(c, "id", None) == pane)
    return [str(c.id) for c in walk(box) if getattr(c, "id", None) is not None and c is not box]


def digest(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def check_catalog_today(content) -> None:
    switch = next(c for c in walk(content) if getattr(c, "id", None) == "adm-cat-view")
    assert switch.data[:2] == [
        {"value": "caps", "label": "Capabilities"},
        {"value": "queue", "label": "Review queue (2)"},
    ]
    caps, queue = ids_in(content, "adm-cat-pane-caps"), ids_in(content, "adm-cat-pane-queue")
    assert ((len(caps), digest(caps)), (len(queue), digest(queue))) == CATALOG_TODAY


@pytest.fixture
def admin_settings(make_settings, published_rulebook):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    add_row(settings.db_path, "src/x/zzz.py", "Uploads")
    add_row(settings.db_path, "src/x/yyy.py", "Uploads")
    return settings


@pytest.mark.parametrize("view", ["caps", "queue"])
def test_t3_both_catalog_views_keep_every_control(admin_settings, published_rulebook, view):
    queue = admin_cb.queue_data(admin_settings, review={"view": view})
    content = tab_content(TAB_CAPABILITY, published_rulebook, queue=queue, modules=[LIMITS])

    check_catalog_today(content)
    shown = {
        name: next(c for c in walk(content) if getattr(c, "id", None) == f"adm-cat-pane-{name}")
        for name in ("caps", "queue")
    }
    assert [name for name, box in shown.items() if box.style == {}] == [view]


# --- T9: Enhance ---


@pytest.fixture
def settings(make_settings, published_rulebook):
    return make_settings()


def searched(settings):
    pieces = tuple(
        IndexPiece(piece_no=n, path=path, symbol=symbol, line_start=1, kind="code",
                   language="python", snippet=snippet)
        for n, (path, symbol, snippet) in enumerate([
            (LIMITS, "format_expiry", "def format_expiry(day, month, year): date text"),
            (ODD, "tidy_values", "def tidy_values(): cleans up stray limits values"),
        ]))  # fmt: skip
    index = FakeSearchIndex(IndexData(build_id="t", built_at="", pieces=pieces))
    started = enhance.start_enhance_request(settings)
    return enhance.find_program(
        settings, started.request_id, "limits_expiry_report tidy limits", started.revision,
        index=index,
    )


def test_t9_a_search_gives_the_same_candidates_buttons_and_page(settings):
    view = searched(settings)

    found = [(c.path, c.how_found, c.best_match, c.capability) for c in view.candidates]
    assert found == [(LIMITS, "name+meaning", True, "Limits"), (ODD, "name+meaning", False, "")]
    labels = [label for _key, label in enhance_buttons(view)]
    assert labels[0] == f"Yes, that's it: {LIMITS}"
    assert labels[1:-2] == [f"{ODD}: it belongs to {name}" for name in view.capability_names]
    assert labels[-2:] == ["This is a fix", "Get help"]
    page = find_panel(view)
    group = next(c for part in page for c in walk(part)
                 if getattr(c, "id", None) == "da-pick-group")
    assert group.value == [LIMITS]
    boxes = [c for c in walk(group) if type(c).__name__ == "Checkbox"]
    assert [(b.label, b.value) for b in boxes] == [(LIMITS, LIMITS), (ODD, ODD)]
    text = " ".join(all_text(part) for part in page)
    assert "Programs found" in text and "Change more than one program?" in text
    assert "agent" not in text.replace("src/agents", "").lower()


def test_t9_the_ai_messages_of_a_request_without_agents():
    files = {LIMITS: "def format_expiry(day):\n    return str(day)\n"}
    prompt, names_only = build_today_prompt("Modernise.", "Fix the date", files, 100_000)
    assert not names_only and digest([prompt]) == TODAY_PROMPT

    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1, kind="enhance",
                           targets=[LIMITS], functions_in_scope=["format_expiry"])
    context = ApproachContext(None, record, make_discovery(), None)
    assert format_enhance(context) == (
        "\n## The existing program being changed\n\n"
        f"- Target (list it in files with action modify): {LIMITS}\n"
        "- Functions in scope (the only ones that may change): format_expiry\n"
    )

