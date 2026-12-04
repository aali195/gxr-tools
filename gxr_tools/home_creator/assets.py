"""Asset inspection helpers for the panorama creator."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image


class AssetError(ValueError):
    """Raised when a source asset is invalid for a home build."""


@dataclass
class ImageInfo:
    path: Path
    width: int
    height: int
    mode: str
    size: int


def inspect_image(path: str | Path) -> ImageInfo:
    source = Path(path)
    try:
        with Image.open(source) as image:
            width, height = image.size
            mode = image.mode
            size = source.stat().st_size
    except Exception as exc:
        raise AssetError(f"could not read image {source.name}: {exc}") from exc
    if width <= 0 or height <= 0:
        raise AssetError(f"image has invalid dimensions: {source.name}")
    return ImageInfo(path=source, width=width, height=height, mode=mode, size=size)
