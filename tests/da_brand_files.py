"""Made-up logos for the G34 tests: plain grey blocks, never a real logo."""

import struct
import zlib

from web import da_brand


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def grey_png(width: int, height: int, grey: int = 150) -> bytes:
    row = b"\x00" + bytes([grey]) * width
    return (da_brand.PNG_START
            + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(row * height)) + _chunk(b"IEND", b""))


def put_logo(name: str, data: bytes | None = None) -> None:
    """Write a logo file into the temporary folder that conftest.py gives each test."""
    da_brand.BRAND_DIR.mkdir(exist_ok=True)
    (da_brand.BRAND_DIR / name).write_bytes(grey_png(160, 40) if data is None else data)
