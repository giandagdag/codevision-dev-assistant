"""The logo pictures (fix G34). They are not in git: each code folder gets its own copy.

A logo travels inside the page as text (`data:image/png;base64,...`), so it has no web address and
the sign-in guard needs no exception. No usable file = None, and the page shows its text instead.
"""

from base64 import b64encode

from configs.da_config import PROJECT_ROOT
from da_logging import get_logger

logger = get_logger(__name__)

# Not under src/web/assets: Dash serves that folder by itself, also to people not signed in.
BRAND_DIR = PROJECT_ROOT / "assets" / "brand"
CODEVISION_LOGO = "codevision-logo.png"
UOB_LOGO = "uob-logo.png"
MAX_BYTES = 1024 * 1024
PNG_START = b"\x89PNG\r\n\x1a\n"  # the first 8 bytes of every PNG file


def logo_image(name: str) -> str | None:
    """The logo as an inline image, or None. Read at each call, so a new file shows after F5."""
    try:
        with (BRAND_DIR / name).open("rb") as file:
            data = file.read(MAX_BYTES + 1)  # one byte more shows that the file is too big
    except FileNotFoundError:
        return None  # normal: no logo was copied in
    except OSError as error:
        return _not_used(name, f"it cannot be read ({type(error).__name__})")
    if len(data) > MAX_BYTES:
        return _not_used(name, "it is over 1 MB")
    if not data.startswith(PNG_START):
        return _not_used(name, "it is not a PNG picture")
    return "data:image/png;base64," + b64encode(data).decode("ascii")


def _not_used(name: str, reason: str) -> None:
    logger.warning("The logo file %s is not used: %s.", name, reason)
