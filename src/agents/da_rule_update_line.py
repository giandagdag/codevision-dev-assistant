"""The line on an open request whose rulebook version is older than the active one (Upgrade H, D7).

Nothing else changes for the open request: it keeps its version (spec D7, H-21).
"""

from pathlib import Path

from db_table_functions.da_db import DatabaseBusyError
from db_table_functions.db_tbl_da_requests import get_request
from db_table_functions.db_tbl_da_rulebook import get_active_version


def rules_updated_line(db_path: Path, request_id: str) -> str:
    """"Rules were updated to v9. This request stays on v8." or an empty string."""
    try:
        request = get_request(db_path, request_id)
        active = get_active_version(db_path)
    except DatabaseBusyError:
        return ""  # the page itself already shows that problem
    if request is None or active is None or not request.rulebook_version:
        return ""
    if request.rulebook_version >= active.version_number:
        return ""
    return (
        f"Rules were updated to v{active.version_number}. "
        f"This request stays on v{request.rulebook_version}."
    )
