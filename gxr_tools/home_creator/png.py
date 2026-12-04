"""Tiny PNG writer for solid/generated home thumbnails and IBL maps.

The home-environment format happily accepts PNG thumbnails and the black IBL
maps used by the sample. Keeping the writer local avoids a hard Pillow
dependency for the sample path; the 360-image pipeline can still use Pillow for
decoding and resizing user photos.
"""

from __future__ import annotations

import binascii
import struct
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + kind
        + payload
        + struct.pack(">I", binascii.crc32(kind + payload) & 0xFFFFFFFF)
    )


def encode_rgba_png(width: int, height: int, pixels: bytes) -> bytes:
    """Encode top-down RGBA8 pixels as a PNG.

    ``pixels`` must contain exactly ``width * height * 4`` bytes.
    """
    if width <= 0 or height <= 0:
        raise ValueError("PNG dimensions must be positive")
    stride = width * 4
    if len(pixels) != stride * height:
        raise ValueError("pixel buffer does not match PNG dimensions")

    # Filter type 0 (None) per scanline. Solid images compress extremely well.
    raw = b"".join(b"\x00" + pixels[row * stride : (row + 1) * stride] for row in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def solid_rgba_png(width: int, height: int, rgba: tuple[int, int, int, int]) -> bytes:
    return encode_rgba_png(width, height, bytes(rgba) * (width * height))


def black_void_thumbnail_png(size: int = 512) -> bytes:
    """A near-black thumbnail with a subtle inner border so the picker card is visible."""
    if size < 32:
        raise ValueError("thumbnail size is too small")
    border = max(1, size // 128)
    edge = (18, 18, 20, 255)
    fill = (0, 0, 0, 255)
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            inside = border <= x < size - border and border <= y < size - border
            row.extend(fill if inside else edge)
        rows.append(bytes(row))
    return encode_rgba_png(size, size, b"".join(rows))
