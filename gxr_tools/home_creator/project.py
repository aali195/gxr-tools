"""Project schema for ``gxr-home-creator``.

A project describes one panorama Home environment and one or more theme
variants. Paths are resolved relative to the project file. Validation is split
between cheap name/path checks and optional asset inspection so the GUI can show
errors as the user edits.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from .assets import ImageInfo, inspect_image
from .audio import AMBIENT_CHANNELS, AudioInfo, inspect_ogg
from .panorama import (
    DEFAULT_IMAGE_WIDTH,
    DEFAULT_JPEG_QUALITY,
    MAX_IMAGE_BYTES,
    MAX_IMAGE_PIXELS,
    MIN_IMAGE_WIDTH,
)

PACKAGE_RE = re.compile(r"^dev\.gxr\.homes\.[a-z][a-z0-9_]{1,31}$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
MAX_DISPLAY_NAME = 80
MAX_QUALITY = 100
MIN_QUALITY = 90
REMOVED_MESSAGE = "GLB/model and custom IBL support was removed; this project uses unsupported fields"


class ProjectError(ValueError):
    """Raised when a project is invalid."""


@dataclass
class Variant:
    name: str
    panorama: Path | None = None
    thumbnail: Path | None = None
    ambient: Path | None = None
    yaw: float = 0.0
    size: int | None = None
    quality: int | None = None


@dataclass
class Project:
    package: str
    environment: str
    name: str
    variants: dict[str, Variant]
    version_code: int = 1
    version_name: str = "1.0"
    size: int = DEFAULT_IMAGE_WIDTH
    quality: int = DEFAULT_JPEG_QUALITY
    thumbnail: Path | None = None
    base_dir: Path = field(default_factory=Path.cwd)
    auto: bool = False


def _resolve(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        root = base.resolve()
        resolved = (root / path).resolve()
        if not resolved.is_relative_to(root):
            raise ProjectError(f"asset path escapes the project directory: {value}")
        return resolved
    return path.resolve()


def parse_size(value) -> int:
    if isinstance(value, int):
        width = value
    elif isinstance(value, str):
        text = value.strip().lower()
        if text in {"4k", "4096"}:
            width = 4096
        elif text in {"8k", "8192"}:
            width = 8192
        else:
            try:
                width = int(text)
            except ValueError as exc:
                raise ProjectError(f"invalid size: {value!r}") from exc
    else:
        raise ProjectError(f"invalid size: {value!r}")
    if not 1024 <= width <= 8192:
        raise ProjectError("size must be between 1024 and 8192 pixels wide")
    return width


def parse_quality(value) -> int:
    try:
        quality = int(value)
    except (TypeError, ValueError) as exc:
        raise ProjectError(f"invalid JPEG quality: {value!r}") from exc
    if not MIN_QUALITY <= quality <= MAX_QUALITY:
        raise ProjectError(f"quality must be between {MIN_QUALITY} and {MAX_QUALITY}")
    return quality


def validate_package(value: str) -> str:
    text = str(value or "").strip()
    if not PACKAGE_RE.match(text):
        raise ProjectError("package must look like dev.gxr.homes.<lowercase name>")
    return text


def validate_environment(value: str) -> str:
    text = str(value or "").strip()
    if not NAME_RE.match(text):
        raise ProjectError("environment must be 2-32 lowercase letters, digits or underscores")
    return text


def validate_display_name(value: str) -> str:
    text = str(value or "").strip()
    if not text or len(text) > MAX_DISPLAY_NAME:
        raise ProjectError(f"name must be 1-{MAX_DISPLAY_NAME} characters")
    return text


def validate_variant_name(value: str) -> str:
    text = str(value or "").strip()
    if not NAME_RE.match(text):
        raise ProjectError(f"invalid variant name: {value!r}")
    return text


def validate_panorama_image(info: ImageInfo, *, label: str = "") -> None:
    prefix = f"{label}: " if label else ""
    if info.width < MIN_IMAGE_WIDTH:
        raise ProjectError(f"{prefix}panorama must be at least {MIN_IMAGE_WIDTH}px wide")
    if abs(info.width / info.height - 2.0) > 0.04:
        raise ProjectError(f"{prefix}panorama must be 2:1 equirectangular")
    if info.width * info.height > MAX_IMAGE_PIXELS:
        raise ProjectError(f"{prefix}panorama has too many pixels")
    if info.size > MAX_IMAGE_BYTES:
        raise ProjectError(f"{prefix}panorama is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB")


def _finite_float(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ProjectError(f"invalid {label}") from exc
    if not math.isfinite(number):
        raise ProjectError(f"invalid {label}")
    return number


def parse_yaw(value, label: str = "yaw") -> float:
    return _finite_float(value, label) % 360.0


def _variant_from_dict(base: Path, name: str, data: dict, project_size: int, project_quality: int) -> Variant:
    if not isinstance(data, dict):
        raise ProjectError(f"variant {name!r} must be an object")
    validate_variant_name(name)
    if data.get("model") or data.get("skybox") or data.get("animationName") or data.get("kind") == "model":
        raise ProjectError(REMOVED_MESSAGE)
    panorama = _resolve(base, data.get("panorama"))
    if panorama is None:
        raise ProjectError(f"variant {name!r} must set a panorama image")
    if not panorama.is_file():
        raise ProjectError(f"variant {name!r}: panorama not found: {panorama}")
    thumbnail = _resolve(base, data.get("thumbnail"))
    ambient = _resolve(base, data.get("ambientSound") or data.get("ambient"))
    for path, label in ((thumbnail, "thumbnail"), (ambient, "ambientSound")):
        if path is not None and not path.is_file():
            raise ProjectError(f"variant {name!r}: {label} not found: {path}")
    if ambient is not None and ambient.suffix.lower() not in {".ogg", ".opus"}:
        raise ProjectError(f"variant {name!r}: ambientSound must be an .ogg or .opus file")
    effect = str(data.get("effect") or "")
    if effect:
        raise ProjectError(f"variant {name!r}: effects are not supported yet")
    yaw = parse_yaw(data.get("yaw", 0.0), f"variant {name!r} yaw")
    size = parse_size(data["size"]) if "size" in data else project_size
    quality = parse_quality(data["quality"]) if "quality" in data else project_quality
    return Variant(
        name=name,
        panorama=panorama,
        thumbnail=thumbnail,
        ambient=ambient,
        yaw=yaw,
        size=size,
        quality=quality,
    )


def load_project(path: str | Path) -> Project:
    source = Path(path).resolve()
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ProjectError(f"could not read project: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ProjectError(f"project JSON is invalid: {exc}") from exc
    if not isinstance(data, dict):
        raise ProjectError("project JSON must be an object")
    if data.get("schema") != 1:
        raise ProjectError("unsupported project schema (expected 1)")
    if data.get("model") or data.get("skybox") or data.get("animationName"):
        raise ProjectError(REMOVED_MESSAGE)
    package = validate_package(data.get("package") or "")
    environment = validate_environment(data.get("environment") or "")
    name = validate_display_name(data.get("name") or "")
    variants_data = data.get("variants")
    if not isinstance(variants_data, dict) or not variants_data:
        raise ProjectError("at least one variant is required")
    size = parse_size(data.get("size", DEFAULT_IMAGE_WIDTH))
    quality = parse_quality(data.get("quality", DEFAULT_JPEG_QUALITY))
    auto = data.get("auto")
    if auto is None:
        auto = data.get("autoTheme", False)
    if not isinstance(auto, bool):
        raise ProjectError("auto must be true or false")
    try:
        version_code = int(data.get("versionCode") or 1)
    except (TypeError, ValueError) as exc:
        raise ProjectError("versionCode must be an integer") from exc
    if version_code < 1:
        raise ProjectError("versionCode must be at least 1")
    variants = {
        variant_name: _variant_from_dict(source.parent, variant_name, variant_data, size, quality)
        for variant_name, variant_data in variants_data.items()
    }
    thumbnail = _resolve(source.parent, data.get("thumbnail"))
    if thumbnail is not None and not thumbnail.is_file():
        raise ProjectError(f"thumbnail not found: {thumbnail}")
    return Project(
        package=package,
        environment=environment,
        name=name,
        variants=variants,
        version_code=version_code,
        version_name=str(data.get("versionName") or "1.0"),
        size=size,
        quality=quality,
        thumbnail=thumbnail,
        base_dir=source.parent,
        auto=auto,
    )


def project_from_panorama(
    image: str | Path,
    *,
    name: str,
    package: str,
    environment: str,
    yaw: float = 0.0,
    size: int = DEFAULT_IMAGE_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    version_code: int = 1,
) -> Project:
    source = Path(image).resolve()
    if not source.is_file():
        raise ProjectError(f"image not found: {source}")
    package = validate_package(package)
    environment = validate_environment(environment)
    name = validate_display_name(name)
    size = parse_size(size)
    quality = parse_quality(quality)
    yaw = parse_yaw(yaw)
    try:
        version_code = int(version_code)
    except (TypeError, ValueError) as exc:
        raise ProjectError("versionCode must be an integer") from exc
    if version_code < 1:
        raise ProjectError("versionCode must be at least 1")
    return Project(
        package=package,
        environment=environment,
        name=name,
        variants={"day": Variant(name="day", panorama=source, yaw=yaw, size=size, quality=quality)},
        version_code=version_code,
        size=size,
        quality=quality,
        base_dir=source.parent,
    )


def project_to_dict(project: Project, *, base_dir: str | Path | None = None) -> dict:
    root = Path(base_dir).resolve() if base_dir is not None else None

    def path_text(path: Path) -> str:
        resolved = path.resolve()
        if root is not None:
            try:
                return resolved.relative_to(root).as_posix()
            except ValueError:
                pass
        return str(resolved)

    variants: dict[str, dict] = {}
    for name, variant in project.variants.items():
        item: dict = {}
        if variant.panorama is not None:
            item["panorama"] = path_text(variant.panorama)
        if variant.thumbnail is not None:
            item["thumbnail"] = path_text(variant.thumbnail)
        if variant.ambient is not None:
            item["ambientSound"] = path_text(variant.ambient)
        item["yaw"] = variant.yaw
        if variant.size is not None:
            item["size"] = variant.size
        if variant.quality is not None:
            item["quality"] = variant.quality
        variants[name] = item
    result = {
        "schema": 1,
        "package": project.package,
        "environment": project.environment,
        "name": project.name,
        "versionCode": project.version_code,
        "versionName": project.version_name,
        "size": project.size,
        "quality": project.quality,
        "variants": variants,
    }
    if project.thumbnail is not None:
        result["thumbnail"] = path_text(project.thumbnail)
    if project.auto:
        result["auto"] = True
    return result


@dataclass
class AssetReport:
    images: dict[str, ImageInfo] = field(default_factory=dict)
    audio: dict[str, AudioInfo] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "images": {key: vars(value) | {"path": str(value.path)} for key, value in self.images.items()},
            "audio": {key: vars(value) | {"path": str(value.path)} for key, value in self.audio.items()},
            "warnings": self.warnings,
        }


def validate_project(project: Project, *, inspect_assets: bool = True) -> AssetReport:
    report = AssetReport()
    validate_package(project.package)
    validate_environment(project.environment)
    validate_display_name(project.name)
    parse_size(project.size)
    parse_quality(project.quality)
    if not project.variants:
        raise ProjectError("at least one variant is required")
    if not isinstance(project.auto, bool):
        raise ProjectError("auto must be true or false")
    if project.auto and not {"day", "night"} <= set(project.variants):
        raise ProjectError("auto theme requires variants named day and night")
    if not inspect_assets:
        return report
    for variant_name, variant in project.variants.items():
        validate_variant_name(variant_name)
        if variant.name != variant_name:
            raise ProjectError(f"variant {variant_name!r} has conflicting names")
        if variant.panorama is None:
            raise ProjectError(f"variant {variant_name}: panorama is required")
        info = inspect_image(variant.panorama)
        validate_panorama_image(info, label=f"variant {variant_name}")
        report.images[variant_name] = info
        if variant.ambient is not None:
            audio = inspect_ogg(variant.ambient)
            if audio.channels not in (1, 2, AMBIENT_CHANNELS):
                raise ProjectError(
                    f"variant {variant_name}: ambient audio must be mono, stereo or 4-channel; "
                    f"{audio.channels} channels are not supported"
                )
            if audio.channels != AMBIENT_CHANNELS:
                report.warnings.append(
                    f"variant {variant_name}: {audio.channels}-channel ambient audio will be converted to "
                    "4-channel first-order ambisonics for Home"
                )
            elif audio.codec == "opus":
                report.warnings.append(
                    f"variant {variant_name}: Opus audio is accepted; Vorbis is the stock-proven default"
                )
            report.audio[variant_name] = audio
        if variant.thumbnail is not None:
            report.images[f"{variant_name}:thumbnail"] = inspect_image(variant.thumbnail)
    if project.thumbnail is not None:
        report.images["picker"] = inspect_image(project.thumbnail)
    return report
