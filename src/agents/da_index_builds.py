"""Numbered index builds and saved copies (Upgrade G, G5a and G5b). Plain code, no AI.

AS400 picture: a save file for every build. Each saved Full or Delta run gets a number K and a
manifest. The newest KEPT_INDEX_COPIES builds also keep full copies of the index files, so they
can be compared and restored; older builds keep the manifest only.
"""

import json
import shutil
from datetime import datetime
from pathlib import Path

from agents.da_agent_links_store import LINKS_NAME
from agents.da_code_graph import GRAPH_NAME
from agents.da_code_index import FAISS_NAME, PIECES_NAME
from agents.da_safe_replace import replace_file

BUILDS_NAME = "da_code_index_builds"
MANIFEST_NAME = "manifest.json"
KEPT_INDEX_COPIES = 5  # fixed in code on purpose, not an Admin setting
COPY_NAMES = (FAISS_NAME, PIECES_NAME, GRAPH_NAME)
# G31: copied when there is one. A build without it (made before G31) can still be used.
OPTIONAL_COPY_NAMES = (LINKS_NAME,)


def builds_dir(out: Path) -> Path:
    return out / BUILDS_NAME


def build_numbers(out: Path) -> list[int]:
    """Every saved build number, oldest first (a folder is a build when its manifest exists)."""
    try:
        folders = [p for p in builds_dir(out).iterdir() if (p / MANIFEST_NAME).is_file()]
    except OSError:
        return []
    return sorted(int(p.name) for p in folders if p.name.isdigit())


def next_build_number(out: Path) -> int:
    """Highest saved number + 1, so a rollback never reuses a number."""
    numbers = build_numbers(out)
    return numbers[-1] + 1 if numbers else 1


def current_build(out: Path | None = None) -> int | None:
    """The build number the saved index carries (G5e), or None: no index, or a command-line
    build that was not numbered."""
    from agents.da_admin_index import index_dir  # late: that module is imported by many callers

    try:
        raw = json.loads(((out or index_dir()) / PIECES_NAME).read_text(encoding="utf-8"))
        return int(raw.get("build") or 0) or None
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def read_manifest(out: Path, number: int) -> dict | None:
    try:
        manifest = json.loads((builds_dir(out) / str(number) / MANIFEST_NAME).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) else None


def short_sgt(iso: str) -> str:
    """"20 Nov 03:10 SGT" from a saved time (saved as the server's clock; naive = local time)."""
    from db_table_functions.db_tbl_da_requests import SINGAPORE_TIME

    try:
        return datetime.fromisoformat(iso).astimezone(SINGAPORE_TIME).strftime("%d %b %H:%M SGT")
    except (TypeError, ValueError):
        return ""  # a damaged row must not stop the confirm box from opening


def build_confirm_text(manifest: dict | None, number: int) -> str:
    """The "Use build K" question names the build it brings back."""
    when = short_sgt(manifest.get("time")) if manifest else ""
    if not when:
        return f"Use build {number}?"
    mode = str(manifest.get("mode", "")).capitalize()
    return f"Use build {number} ({when}, {mode}, {manifest.get('pieces', 0):,} pieces)?"


def has_copy(out: Path, number: int) -> bool:
    folder = builds_dir(out) / str(number)
    return all((folder / name).is_file() for name in COPY_NAMES)


def save_build(out: Path, number: int, mode: str, started_by: str, when: datetime) -> dict:
    """Write the manifest and a copy of the index files for build `number`, then drop the copies
    (never the manifests) of builds older than the newest KEPT_INDEX_COPIES.

    A folder that already holds a manifest is never touched: the build takes the next free number
    (the manifest says which), and the saved index file is renumbered to match."""
    record = json.loads((out / PIECES_NAME).read_text(encoding="utf-8"))
    if (builds_dir(out) / str(number) / MANIFEST_NAME).is_file():
        number = next_build_number(out)
        record["build"] = number
        side = out / (PIECES_NAME + ".new")
        side.write_text(json.dumps(record), encoding="utf-8")
        replace_file(side, out / PIECES_NAME)
    try:
        graph_files = json.loads((out / GRAPH_NAME).read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError):
        graph_files = {}
    pieces = record.get("pieces", [])
    manifest = {
        "build": number,
        "time": when.isoformat(timespec="seconds"),
        "mode": mode,
        "started_by": started_by,
        "files": {p["path"]: p["file_hash"] for p in pieces if "file_hash" in p},
        "pieces": len(pieces),
        "edges": sum(len(f.get("edges", [])) for f in graph_files.values()),
        "modules": len({p["path"] for p in pieces}),
    }
    folder = builds_dir(out) / str(number)
    folder.mkdir(parents=True, exist_ok=True)
    for name in COPY_NAMES + OPTIONAL_COPY_NAMES:
        if (out / name).is_file():
            shutil.copy2(out / name, folder / name)
    (folder / MANIFEST_NAME).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    _drop_old_copies(out)
    return manifest


def compare_builds(out: Path, first: int, second: int) -> dict | None:
    """What changed from build `first` to build `second`, or None when a manifest is missing."""
    a, b = read_manifest(out, first), read_manifest(out, second)
    if a is None or b is None:
        return None
    old, new = a.get("files", {}), b.get("files", {})
    return {
        "added": sorted(set(new) - set(old)),
        "removed": sorted(set(old) - set(new)),
        "changed": sorted(p for p in set(old) & set(new) if old[p] != new[p]),
        "pieces": b.get("pieces", 0) - a.get("pieces", 0),
        "edges": b.get("edges", 0) - a.get("edges", 0),
    }


def compare_text(result: dict | None, first: int, second: int) -> str:
    if result is None:
        return "One of these builds has no saved manifest."

    def group(key: str) -> str:
        names = result[key]
        more = f", and {len(names) - 3} more" if len(names) > 3 else ""
        listed = f" ({', '.join(names[:3])}{more})" if names else ""
        return f"{len(names)} {key}{listed}"

    return (
        f"Build {first} to build {second}: {group('added')}; {group('removed')}; "
        f"{group('changed')}. Pieces {result['pieces']:+d}, links {result['edges']:+d}."
    )


def _drop_old_copies(out: Path) -> None:
    for number in build_numbers(out)[:-KEPT_INDEX_COPIES]:
        for name in COPY_NAMES + OPTIONAL_COPY_NAMES:
            (builds_dir(out) / str(number) / name).unlink(missing_ok=True)
