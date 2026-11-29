"""Fix G11 step 8 (H1, G11-16): how each program was placed. Made-up paths only."""

from types import SimpleNamespace

from agents import da_placed_by as pb
from agents.da_admin_tag_cards import approve_card
from agents.da_admin_tag_store import read_tags, save_store

CAPS = [SimpleNamespace(path_patterns=["md/*", "zz/exact.py"])]


def _how(path, tags):
    return pb.placed_by(path, CAPS, tags)["how"]


def test_all_seven_outcomes():
    tags = {
        "zz/ai.py": {"state": "approved", "decided_at": "2026-11-27T02:00:00+00:00"},
        "zz/links.py": {"state": "approved", "source": "links"},
        "zz/find.py": {"state": "approved", "source": "find"},
        "zz/open.py": {"state": "proposed", "source": "links"},
    }
    assert _how("md/a.py", tags) == pb.FOLDER_PATTERN
    assert _how("zz/ai.py", tags) == pb.AI_TAG
    assert _how("zz/links.py", tags) == pb.CODE_LINKS
    assert _how("zz/find.py", tags) == pb.FIND_RELATED
    assert _how("zz/exact.py", tags) == pb.ADDED_BY_ADMIN
    assert _how("zz/open.py", tags) == f"{pb.WAITING} (code links)"
    assert _how("zz/none.py", tags) == pb.NOT_PLACED


def test_approved_card_beats_added_by_admin_and_shows_date():
    tags = {"zz/exact.py": {"state": "approved", "decided_at": "2026-11-27T02:00:00+00:00"}}
    text = pb.placed_text(pb.placed_by("zz/exact.py", CAPS, tags))
    assert text == "AI tag, confirmed by Admin, 27 Nov"


def test_g11_16_old_entry_has_no_date():
    info = pb.placed_by("zz/old.py", CAPS, {"zz/old.py": {"state": "approved"}})
    assert info["date"] == "" and "confirmed by Admin" in pb.placed_text(info)


def test_counts_line():
    tags = {"zz/ai.py": {"state": "approved"}}
    assert pb.placed_counts(["md/a.py", "md/b.py", "zz/ai.py"], CAPS, tags) == (
        "Placed: 2 folder pattern, 1 AI tag"
    )


def test_approve_writes_decided_at(db_path, published_rulebook, make_settings, tmp_path):
    entry = {"summary": "s", "proposed_capability": "Uploads", "confidence": "high",
             "reason": "r", "state": "proposed"}
    save_store({"modules": {"zz/new.py": entry}, "runs": []}, tmp_path)
    approve_card(make_settings(), "zz/new.py", "Uploads", "admin-0001", 1, directory=tmp_path)
    assert read_tags(tmp_path)["zz/new.py"]["decided_at"].startswith("20")
