"""The logo pictures (fix G34) and the icon of the browser tab (fix G47). They are not in git: each
code folder gets its own copy.

A logo travels inside the page as text (`data:image/png;base64,...`), so it has no web address and
the sign-in guard needs no exception. No usable file = None, and the page shows its text instead.
The tab icon does have an address: see `da_tab_icon.py`.
"""

from base64 import b64encode

from configs.da_config import PROJECT_ROOT
from da_logging import get_logger

logger = get_logger(__name__)

# Not under src/web/assets: Dash serves that folder by itself, also to people not signed in.
BRAND_DIR = PROJECT_ROOT / "assets" / "brand"
CODEVISION_LOGO = "codevision-logo.png"
UOB_LOGO = "uob-logo.png"
TAB_ICON = "favicon.ico"
MAX_BYTES = 1024 * 1024
PNG_START = b"\x89PNG\r\n\x1a\n"  # the first 8 bytes of every PNG file
ICO_START = b"\x00\x00\x01\x00"  # the first 4 bytes of every ICO file


def logo_image(name: str) -> str | None:
    """The logo as an inline image, or None. Read at each call, so a new file shows after F5."""
    data = _read("logo", name, PNG_START, "a PNG picture")
    return "data:image/png;base64," + b64encode(data).decode("ascii") if data else None


def tab_icon() -> bytes | None:
    """The icon of the browser tab (fix G47), or None. Same rules as the logos, but an ICO file."""
    return _read("icon", TAB_ICON, ICO_START, "an ICO file")


def _read(kind: str, name: str, start: bytes, wanted: str) -> bytes | None:
    """The bytes of a file that is there and can be used, else None (with the reason in the log)."""
    try:
        with (BRAND_DIR / name).open("rb") as file:
            data = file.read(MAX_BYTES + 1)  # one byte more shows that the file is too big
    except FileNotFoundError:
        return None  # normal: the file was not copied in
    except OSError as error:
        return _not_used(kind, name, f"it cannot be read ({type(error).__name__})")
    if len(data) > MAX_BYTES:
        return _not_used(kind, name, "it is over 1 MB")
    if not data.startswith(start):
        return _not_used(kind, name, f"it is not {wanted}")
    return data


def _not_used(kind: str, name: str, reason: str) -> None:
    logger.warning("The %s file %s is not used: %s.", kind, name, reason)
