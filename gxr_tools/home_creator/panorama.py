"""Equirectangular 360 images to signed, data-only home APKs.

The visible sky is an inside-out UV sphere with the image embedded as an
unlit texture. A black IBL ZIP is emitted separately because Home requires the
skybox resource even when the visible material is unlit.
"""

from __future__ import annotations

import io
import json
import math
import shutil
import struct
import tempfile
import warnings
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .apkbuild import BuildResult
from .vendor.sign_apk.keys import KeyMaterial

MAX_IMAGE_BYTES = 200 * 1024 * 1024
MAX_IMAGE_PIXELS = 250_000_000
MIN_IMAGE_WIDTH = 1024
MAX_IMAGE_WIDTH = 8192
DEFAULT_IMAGE_WIDTH = 8192
DEFAULT_JPEG_QUALITY = 98


class PanoramaError(ValueError):
    """Raised when an uploaded image cannot become a home environment."""


@dataclass
class Panorama:
    image: Image.Image
    width: int
    height: int


def load_equirectangular(data: bytes) -> Panorama:
    """Decode and validate a 2:1 equirectangular image."""
    if not data:
        raise PanoramaError("the image is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise PanoramaError(f"the image is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")
    try:
        image = Image.open(io.BytesIO(data))
        width, height = image.size
        if width * height > MAX_IMAGE_PIXELS:
            raise PanoramaError("the image has too many pixels")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            image.load()
    except PanoramaError:
        raise
    except Exception as exc:
        raise PanoramaError(f"the image could not be decoded: {exc}") from exc
    image = ImageOps.exif_transpose(image).convert("RGB")
    width, height = image.size
    if width < MIN_IMAGE_WIDTH:
        raise PanoramaError(f"the image must be at least {MIN_IMAGE_WIDTH}px wide")
    if height <= 0 or abs(width / height - 2.0) > 0.04:
        raise PanoramaError("a 360 home image must be equirectangular with a 2:1 aspect ratio")
    return Panorama(image=image, width=width, height=height)


def normalize_width(image: Image.Image, width: int = DEFAULT_IMAGE_WIDTH) -> Image.Image:
    target = max(MIN_IMAGE_WIDTH, min(int(width), MAX_IMAGE_WIDTH))
    if image.width <= target:
        return image
    return image.resize((target, target // 2), Image.Resampling.LANCZOS)


def encode_texture(image: Image.Image, quality: int = DEFAULT_JPEG_QUALITY, subsampling: int = 0) -> bytes:
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=int(quality), subsampling=int(subsampling), optimize=True)
    return output.getvalue()


def perspective_preview(
    image: Image.Image,
    *,
    yaw_deg: float = 0.0,
    size: int = 512,
    fov_deg: float = 80.0,
) -> bytes:
    """Render a gnomonic view of the equirectangular image for the picker UI."""
    size = max(64, min(int(size), 1024))
    arr = np.asarray(image.convert("RGB"), dtype=np.uint8)
    height, width = arr.shape[:2]
    yaw = math.radians(float(yaw_deg))
    forward = np.array([math.sin(yaw), 0.0, math.cos(yaw)], dtype=np.float32)
    right = np.array([math.cos(yaw), 0.0, -math.sin(yaw)], dtype=np.float32)
    up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    extent = math.tan(math.radians(float(fov_deg)) / 2.0)
    xs = np.linspace(-extent, extent, size, dtype=np.float32)
    ys = np.linspace(extent, -extent, size, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    dirs = forward[None, None, :] + gx[..., None] * right + gy[..., None] * up
    dirs /= np.linalg.norm(dirs, axis=2, keepdims=True)
    lon = np.arctan2(dirs[..., 0], dirs[..., 2])
    lat = np.arcsin(np.clip(dirs[..., 1], -1.0, 1.0))
    u = (lon / (2.0 * math.pi) + 0.5) % 1.0
    v = 0.5 - lat / math.pi
    px = np.clip((u * (width - 1)).astype(np.int32), 0, width - 1)
    py = np.clip((v * (height - 1)).astype(np.int32), 0, height - 1)
    output = io.BytesIO()
    Image.fromarray(arr[py, px]).save(output, format="PNG", optimize=True)
    return output.getvalue()


def build_panorama_sphere_glb(
    texture: bytes,
    *,
    mime_type: str = "image/jpeg",
    yaw_deg: float = 0.0,
    radius: float = 50.0,
    segments: int = 64,
    rings: int = 48,
    name: str = "PanoramaSphere",
) -> bytes:
    """Build an inside-out UV sphere with an embedded equirectangular texture."""
    if not texture:
        raise ValueError("a panorama texture is required")
    if radius <= 0:
        raise ValueError("the sphere radius must be positive")
    segments = max(12, min(int(segments), 192))
    rings = max(8, min(int(rings), 128))
    yaw_offset = (float(yaw_deg) % 360.0) / 360.0

    positions: list[float] = []
    uvs: list[float] = []
    for ring in range(rings + 1):
        v = ring / rings
        phi = math.pi * v
        sin_phi = math.sin(phi)
        cos_phi = math.cos(phi)
        for segment in range(segments + 1):
            theta = 2.0 * math.pi * (segment / segments)
            positions.extend(
                [
                    sin_phi * math.sin(theta) * radius,
                    cos_phi * radius,
                    sin_phi * math.cos(theta) * radius,
                ]
            )
            # Put the chosen yaw at the sphere's -Z "front" and keep the
            # equirectangular image centered when yaw is zero. U decreases as
            # theta increases so world-right samples the right side of the image
            # (an increasing U would mirror the panorama and swap left/right).
            # Do not modulo here: the seam vertex must stay at U=1.0 so the
            # first and last segments interpolate locally instead of sweeping
            # the entire texture into the seam. The sampler repeats in S.
            u = 0.5 + yaw_offset - (theta - math.pi) / (2.0 * math.pi)
            uvs.extend([u, v])

    indices: list[int] = []
    stride = segments + 1
    for ring in range(rings):
        for segment in range(segments):
            a = ring * stride + segment
            b = a + 1
            c = a + stride
            d = c + 1
            indices.extend([a, c, b, b, c, d])

    vertex_count = len(positions) // 3
    position_bytes = struct.pack(f"<{len(positions)}f", *positions)
    uv_bytes = struct.pack(f"<{len(uvs)}f", *uvs)
    if vertex_count <= 0xFFFF:
        index_bytes = struct.pack(f"<{len(indices)}H", *indices)
        index_component = 5123
    else:
        index_bytes = struct.pack(f"<{len(indices)}I", *indices)
        index_component = 5125

    blob = bytearray()
    views: list[dict] = []

    def add_view(data: bytes, target: int | None = None) -> int:
        while len(blob) % 4:
            blob.append(0)
        offset = len(blob)
        blob.extend(data)
        view: dict = {"buffer": 0, "byteOffset": offset, "byteLength": len(data)}
        if target is not None:
            view["target"] = target
        views.append(view)
        return len(views) - 1

    position_view = add_view(position_bytes, 34962)
    uv_view = add_view(uv_bytes, 34962)
    index_view = add_view(index_bytes, 34963)
    texture_view = add_view(texture)

    doc = {
        "asset": {"version": "2.0", "generator": "GXR Tools panorama"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "extensionsRequired": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": name, "mesh": 0}],
        "meshes": [
            {
                "name": "Panorama",
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "TEXCOORD_0": 1},
                        "indices": 2,
                        "material": 0,
                    }
                ],
            }
        ],
        "materials": [
            {
                "name": "PanoramaMaterial",
                "doubleSided": True,
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicFactor": 0.0,
                    "roughnessFactor": 1.0,
                },
                "extensions": {"KHR_materials_unlit": {}},
            }
        ],
        "samplers": [{"magFilter": 9729, "minFilter": 9729, "wrapS": 10497, "wrapT": 33071}],
        "images": [{"bufferView": texture_view, "mimeType": mime_type}],
        "textures": [{"sampler": 0, "source": 0}],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": views,
        "accessors": [
            {
                "bufferView": position_view,
                "componentType": 5126,
                "count": vertex_count,
                "type": "VEC3",
                "min": [-radius, -radius, -radius],
                "max": [radius, radius, radius],
            },
            {
                "bufferView": uv_view,
                "componentType": 5126,
                "count": vertex_count,
                "type": "VEC2",
            },
            {
                "bufferView": index_view,
                "componentType": index_component,
                "count": len(indices),
                "type": "SCALAR",
            },
        ],
    }
    encoded = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((-len(encoded)) % 4)
    while len(blob) % 4:
        blob.append(0)
    json_chunk = struct.pack("<I4s", len(encoded), b"JSON") + encoded
    bin_chunk = struct.pack("<I4s", len(blob), b"BIN\x00") + bytes(blob)
    total = 12 + len(json_chunk) + len(bin_chunk)
    return struct.pack("<4sII", b"glTF", 2, total) + json_chunk + bin_chunk


def build_panorama_home(
    output_path: str | Path,
    image_data: bytes,
    *,
    package: str,
    environment: str,
    label: str,
    key: KeyMaterial,
    yaw_deg: float = 0.0,
    width: int = DEFAULT_IMAGE_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    version_code: int = 1,
    version_name: str = "1.0",
) -> BuildResult:
    """Build one panorama through the shared project/build pipeline."""
    # Import here to avoid the project -> panorama -> build import cycle.
    from .build import build_project
    from .project import ProjectError, project_from_panorama

    try:
        with tempfile.TemporaryDirectory(prefix="gxr-pano-source-") as source_dir:
            image_path = Path(source_dir) / "source.jpg"
            image_path.write_bytes(image_data)
            project = project_from_panorama(
                image_path,
                name=label,
                package=package,
                environment=environment,
                yaw=yaw_deg,
                size=width,
                quality=quality,
                version_code=version_code,
            )
            project.version_name = version_name
            with tempfile.TemporaryDirectory(prefix="gxr-pano-build-") as work:
                outcome = build_project(
                    project,
                    work,
                    key_dir=Path(work) / "keys",
                    key=key,
                    generate_previews=False,
                )
                target = Path(output_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(outcome.apk_path, target)
                metadata = dict(outcome.result.metadata)
                metadata["apk"] = target.name
                return replace(outcome.result, apk_path=target, metadata=metadata)
    except ProjectError as exc:
        raise PanoramaError(str(exc)) from exc
