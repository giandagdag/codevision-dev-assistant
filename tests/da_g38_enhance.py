"""Shared by the G38 Enhance tests: an index folder with the made-up Harbour agents, and a rulebook
that lets a request change them. No real AI, no real index."""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from agents import da_agent_yaml
from agents import da_enhance_flow as enhance
from agents.da_agent_links_store import make_links, save_links
from agents.da_search_index import FakeSearchIndex, IndexData, IndexPiece
from db_table_functions.db_tbl_da_rulebook import get_active_version, save_new_version
from pydantic_classes.da_rulebook_models import Capability
from tests.da_g31_demo import G38_ENTRIES, LIST_FILE, demo_texts

ADMIN = "admin-0001"
LOOKUP_FLOW = "src/harbour_flows/rate/flow_lookup.py"
CHECK_FLOW = "src/harbour_flows/rate/flow_check.py"
WRITER_FLOW = "src/harbour_flows/answer/flow_writer.py"
LOOKUP_STEP = "src/harbour_steps/rate/step_lookup.py"
CHECK_STEP = "src/harbour_steps/rate/step_check.py"  # also a step file of ANSWER_WRITER
WRITER_STEP = "src/harbour_steps/answer/step_writer.py"
LIMITS = "src/agents/limits_expiry_report.py"  # belongs to no agent
AGENT_FILES = [LOOKUP_FLOW, CHECK_FLOW, WRITER_FLOW, LOOKUP_STEP, CHECK_STEP, WRITER_STEP]
FLOWS = Capability(name="Rates", description="Made-up rates", named_senior="Rates lead",
                   path_patterns=["*harbour_flows/rate/*"])  # fmt: skip


def pieces_of(paths: list[str], flags: dict[str, dict] | None = None) -> list[IndexPiece]:
    """One piece per path. The symbol is the file name with "do_" in front."""
    return [
        IndexPiece(piece_no=n, path=path, symbol=f"do_{Path(path).stem}", line_start=1, kind="code",
                   language="python", snippet="def SECRET_BODY(): made up",
                   **(flags or {}).get(path, {}))
        for n, path in enumerate(paths)
    ]  # fmt: skip


def search_index(*paths: str) -> FakeSearchIndex:
    """What the search can find. It may hold less than the saved piece list."""
    return FakeSearchIndex(IndexData("t", "", tuple(pieces_of(list(paths)))))


@dataclass
class Harbour:
    settings: object
    folder: Path  # the index folder

    def save_pieces(self, paths: list[str], flags: dict[str, dict] | None = None) -> None:
        pieces = [piece.model_dump() for piece in pieces_of(paths, flags)]
        data = {"build_id": "t", "built_at": "", "pieces": pieces}
        (self.folder / "da_code_index.json").write_text(json.dumps(data), encoding="utf-8")

    def save_agents(self, texts: dict[str, str] | None = None) -> None:
        policy = get_active_version(self.settings.db_path).rulebook.policy
        on = policy.model_copy(update={"agent_standard_on": True})
        save_links(make_links(texts or demo_texts(), on), self.folder)

    def change_policy(self, **changes) -> None:
        """A new active rulebook version. A request that exists already keeps its own."""
        active = get_active_version(self.settings.db_path)
        policy = active.rulebook.policy.model_copy(update=changes)
        save_new_version(self.settings.db_path, active.rulebook.model_copy(
            update={"policy": policy}), active.version_number, ADMIN, "Made-up change")  # fmt: skip

    def find(self, text: str, *found: str, view=None):
        """One search on a new request (or on `view`), where the search can find only `found`."""
        view = view or enhance.start_enhance_request(self.settings)
        return enhance.find_program(self.settings, view.request_id, text, view.revision,
                                    index=search_index(*found))  # fmt: skip


@pytest.fixture
def harbour(make_settings, published_rulebook, monkeypatch, tmp_path):
    monkeypatch.setattr(da_agent_yaml, "load_yaml_text", lambda _text: G38_ENTRIES)
    folder = tmp_path / "index"
    folder.mkdir(exist_ok=True)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(folder))
    made = Harbour(make_settings(admin_ids=(ADMIN,), developer_id=ADMIN), folder)
    policy = published_rulebook.rulebook.policy
    made.change_policy(
        capabilities=[*policy.capabilities, FLOWS],
        allowed_folders=[*policy.allowed_folders, "src/harbour_flows", "src/harbour_steps"],
    )
    made.save_pieces([*AGENT_FILES, LIMITS])
    made.save_agents()
    return made


def without_src(texts: dict[str, str]) -> list[str]:
    """The paths as an index of the folder `src` itself has them."""
    return [path.removeprefix("src/") for path in texts if path != LIST_FILE]
