"""The key that signs the sign-in cookie (fix G29, Z-2).

DA_SECRET_KEY wins. Empty: a random key is made once and saved as `da_secret.key` next to the
database, so nobody has to invent one. The key is never logged.
"""

import os
import secrets

from configs.da_config import Settings

KEY_FILE_NAME = "da_secret.key"


def get_secret_key(settings: Settings) -> str:
    if settings.secret_key:
        return settings.secret_key
    path = settings.db_path.parent / KEY_FILE_NAME
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    key = secrets.token_hex(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 0o600 = owner read and write only. Windows ignores the mode (the file still works there).
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(key)
    return key
