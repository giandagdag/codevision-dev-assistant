"""What is installed in the test Python (Fix G13, K1).

Asks the same Python the sandbox starts (`da_sandbox_python.test_python`) once, through the same
bare-environment probe, and keeps the answer for 10 minutes. "Check again" forgets it. Like an
AS400 object list (DSPOBJD output) that you read once instead of asking the system for every name.
"""

import sys
import time
from dataclasses import dataclass

from agents.da_admin_timing import part
from agents.da_sandbox_python import _probe, test_python

CACHE_SECONDS = 600
# One line per import name: "<import name>\t<install name>\t<version>".
_LIST_CODE = (
    "import importlib.metadata as m\n"
    "for top, dists in sorted(m.packages_distributions().items()):\n"
    "    for d in sorted(set(dists)):\n"
    "        try:\n"
    "            v = m.version(d)\n"
    "        except Exception:\n"
    "            v = ''\n"
    "        print(top + '\\t' + d + '\\t' + v)\n"
)
_STDLIB = frozenset(name.lower() for name in sys.stdlib_module_names)
_cache: dict[str, InstalledList] = {}  # test Python path -> last good answer


@dataclass(frozen=True)
class Package:
    import_name: str  # what the code writes after `import`
    name: str  # what pip installs
    version: str


@dataclass(frozen=True)
class InstalledList:
    packages: tuple[Package, ...] = ()
    read_at: float = 0.0  # wall-clock seconds, for "time read" on screen
    error: str = ""  # empty when the list could be read
    _taken: float = 0.0  # monotonic seconds, for the cache age

    @property
    def import_names(self) -> frozenset[str]:
        return frozenset(p.import_name.lower() for p in self.packages)


@part("package list")
def installed_packages(settings, force: bool = False) -> InstalledList:
    """The installed list; asks again only when older than 10 minutes or `force` is set."""
    python = test_python(settings)
    if python.error:
        return InstalledList(error=python.error)
    kept = _cache.get(python.path)
    if kept and not force and time.monotonic() - kept._taken < CACHE_SECONDS:
        return kept
    out = _probe(python.path, ["-c", _LIST_CODE])
    if out is None:
        # A failed read is not kept: the next screen asks again. An older good list still serves.
        return kept or InstalledList(error="Could not read the installed packages.")
    found = InstalledList(_parse(out), time.time(), "", time.monotonic())
    _cache[python.path] = found
    return found


_settings = None  # set once by create_app; unset (most tests) means "use the old approved list"


def configure(settings) -> None:
    global _settings
    _settings = settings


def _top(name: str) -> str:
    return name.strip().lower().replace("-", "_").split(".")[0]


def allowed(name: str, policy) -> bool:
    """K2: the standard library or installed on the server, minus the blocked imports."""
    top = _top(name)
    if not top or top in {_top(item) for item in policy.build_blocked_imports}:
        return False
    if top in _STDLIB:
        return True
    found = installed_packages(_settings) if _settings is not None else None
    if found is not None and not found.error:
        return top in {n.replace("-", "_") for n in found.import_names}
    # No settings or the server list could not be read: the old approved list still serves, so a
    # failed read never blocks every library.
    return top in {_top(item) for item in policy.approved_libraries}


def check_again(settings) -> InstalledList:
    """The "Check again" button: forget the list and read it fresh."""
    return installed_packages(settings, force=True)


def _parse(text: str) -> tuple[Package, ...]:
    rows = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].strip():
            rows.append(Package(parts[0].strip(), parts[1].strip(), parts[2].strip()))
    return tuple(rows)
