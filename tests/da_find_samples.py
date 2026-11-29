"""Made-up graph and catalog shared by the Find related tests (Fix G11 steps 10 to 12).

Markdown holds md_writer. md_utils is next to it, md_deep two steps away, md_far three, md_end four.
Config (a Shared foundation) is used by md_writer and by cfg_user, so cfg_user is only reachable
through Config. Limits holds limit_check; lim_helper is only linked to it.
"""

from types import SimpleNamespace


def _file(module, defs=(), uses=()):
    return {"module": module, "defs": {d: 1 for d in defs},
            "edges": [["imports", module, u] for u in uses]}


GRAPH = {"files": {
    "agents/md_writer.py": _file("agents.md_writer", ["write"], ["agents.md_utils", "core.config"]),
    "agents/md_utils.py": _file("agents.md_utils", ["export_markdown"], ["agents.md_deep"]),
    "agents/md_deep.py": _file("agents.md_deep", ["tidy"], ["agents.md_far"]),
    "agents/md_far.py": _file("agents.md_far", ["far"], ["agents.md_end"]),
    "agents/md_end.py": _file("agents.md_end", ["end"]),
    "core/config.py": _file("core.config", ["load"]),
    "agents/cfg_user.py": _file("agents.cfg_user", ["use"], ["core.config"]),
    "limits/limit_check.py": _file("limits.limit_check", ["check"]),
    "agents/lim_helper.py": _file("agents.lim_helper", ["help"], ["limits.limit_check"]),
}}


def _cap(name, description, kind="Business"):
    return SimpleNamespace(name=name, description=description, kind=kind, path_patterns=[])


CAPS = [
    _cap("Markdown", "Writes markdown export files"),
    _cap("Config", "Settings and defaults", "Shared foundation"),
    _cap("Limits", "Checks limits"),
]


def approved(capability):
    return {"state": "approved", "proposed_capability": capability}


TAGS = {
    "agents/md_writer.py": approved("Markdown"),
    "core/config.py": approved("Config"),
    "limits/limit_check.py": approved("Limits"),
}
