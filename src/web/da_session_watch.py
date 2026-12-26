"""Fix G40 A5: puts da_session_watch.js straight into the page, like the error boundary (G15 L3)."""

from pathlib import Path

SCRIPT = Path(__file__).with_name("da_session_watch.js").read_text(encoding="utf-8")


def add_session_watch(app) -> None:
    """The script stands before Dash's own start, so it sees the very first call."""
    with_script = "{%scripts%}\n<script>\n" + SCRIPT + "\n</script>"
    app.index_string = app.index_string.replace("{%scripts%}", with_script)
