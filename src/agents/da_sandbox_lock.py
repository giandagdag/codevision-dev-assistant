"""What the app itself knows about the lock of the test sandbox (Fix G39).

The lock (da_sandbox_guard.py) lets the tests read Python's own folders. This file checks that none
of the app's private files stands in one of them (A4), and that no extra folder an Admin allows
holds one (A10). Words for a person name the kind of file only, never its place.
"""

import os
from pathlib import Path

from agents.da_admin_index import index_dir
from agents.da_admin_list import ADMINS_FILE_NAME
from agents.da_rejected_reply_log import LOG_FILE
from agents.da_sandbox_guard import GUARD_NAME, readable
from agents.da_sandbox_python import TestPython, probe_folders
from agents.da_secret_key import KEY_FILE_NAME
from configs.da_config import DEFAULT_ENV_FILE
from da_logging import get_logger

logger = get_logger(__name__)

GUARD_SOURCE = Path(__file__).with_name(GUARD_NAME)


def private_files(settings) -> list[tuple[str, Path]]:
    """(kind, place) of everything the tests may never read. A file that does not exist yet counts
    too: the app may make it tomorrow."""
    found = [("the settings file", DEFAULT_ENV_FILE), ("the logs", LOG_FILE.parent),
             ("the index", index_dir())]  # fmt: skip
    database = getattr(settings, "db_path", None)
    if database is not None:
        admins = getattr(settings, "admins_file", None) or database.parent / ADMINS_FILE_NAME
        found += [("the database", database), ("the Admin list", admins),
                  ("the sign-in key", database.parent / KEY_FILE_NAME)]  # fmt: skip
    return found


def exposed_kinds(settings, folders) -> list[str]:
    """The kinds of private files that stand in one of these folders."""
    places = [_clean(folder) for folder in folders]
    return [
        kind for kind, path in private_files(settings)
        if any(_clean(path) == place or _clean(path).startswith(place.rstrip(os.sep) + os.sep)
               for place in places)
    ]  # fmt: skip


def _clean(path) -> str:
    return os.path.normcase(os.path.realpath(path))


def exposed_to_tests(settings, python: TestPython) -> list[str] | None:
    """A4: the private files that a test run with this Python could read. Empty is good, None means
    that nobody could check it. Said in the app log too; it does not stop the run."""
    extra = getattr(settings, "sandbox_read_dirs", ())
    if python.source == "own":
        folders = readable(extra)
    else:
        folders = probe_folders(python.path, GUARD_SOURCE)
        if folders is None:
            logger.warning("The folders that the test Python may read could not be checked.")
            return None
        folders = [*folders, *extra]
    kinds = exposed_kinds(settings, folders)
    if kinds:
        logger.warning(
            "The test sandbox lock is not working: the tests could read %s.", ", ".join(kinds)
        )
    return kinds
