"""Fix G41 Part A: the test set of the AI scorecard, its word lists and its sample code. Plain code,
no AI: a key point is found when one of its wordings is in the text."""

import re
from functools import lru_cache
from pathlib import Path

from agents.da_code_splitter import split_folder
from agents.da_search_index import FakeSearchIndex, IndexData, IndexPiece
from pydantic_classes.da_scorecard_models import Point, PreparedAnswer, ScorecardSet

DATA_FOLDER = Path(__file__).resolve().parents[1] / "data"
SET_FILE = DATA_FOLDER / "da_scorecard_requests.json"
SAMPLE_CODE = DATA_FOLDER / "da_scorecard_code"
BUILD_ID = "scorecard-sample"


@lru_cache(maxsize=1)
def load_set() -> ScorecardSet:
    return ScorecardSet.model_validate_json(SET_FILE.read_text(encoding="utf-8"))


def matches(words: list[str], text: str) -> bool:
    """True when one wording is in the text. "a+b" needs both. A word may go on ("paragraph" finds
    "paragraphs") but must start a word ("cl" does not find "include"). Capitals do not count."""
    plain = " ".join(text.lower().split())
    return any(
        all(re.search(rf"(?<!\w){re.escape(part)}", plain) for part in wording.split("+"))
        for wording in words
    )


def find_points(points: list[Point], text: str) -> dict[str, bool]:
    """Each key point by name: found or not (A4)."""
    return {
        point.name: matches(point.words, text) and not matches(point.unless, text)
        for point in points
    }


def prepared_answer(answers: list[PreparedAnswer], question: str) -> str:
    """The prepared answer of the first one whose trigger words are in the question, or ""."""
    return next((a.answer for a in answers if matches(a.triggers, question)), "")


def sample_pieces() -> tuple[IndexPiece, ...]:
    """The sample code cut into pieces by the app's own splitter, as the index job does it."""
    return tuple(
        IndexPiece(
            piece_no=number, path=piece.path, symbol=piece.symbol, line_start=piece.line_start,
            kind="code", language="python", snippet=piece.snippet,
        )
        for number, piece in enumerate(split_folder(SAMPLE_CODE))
    )  # fmt: skip


def sample_index() -> FakeSearchIndex:
    return FakeSearchIndex(IndexData(build_id=BUILD_ID, built_at="", pieces=sample_pieces()))
