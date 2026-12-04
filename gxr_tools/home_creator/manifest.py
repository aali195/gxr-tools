"""Lightweight artifact manifest constants and validation.

Kept free of Pillow/numpy imports so the manager can validate bundles without
pulling in the creator's image pipeline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MANIFEST_NAME = "home.json"
APK_NAME = "home.apk"
PICKER_THUMB_NAME = "thumbnail.png"
PROJECT_NAME = "project.json"
README_NAME = "README.txt"

MAX_BUNDLE_BYTES = 250 * 1024 * 1024
MAX_APK_BYTES = 120 * 1024 * 1024
REQUIRED_FILES = (MANIFEST_NAME, APK_NAME, PICKER_THUMB_NAME)

ENVIRONMENT_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
ARTIFACT_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
AUDIO_CODECS = {"vorbis", "opus"}


class ArtifactError(ValueError):
    """Raised when an artifact or bundle is invalid."""


@dataclass
class AudioMetadata:
    codec: str = ""
    channels: int = 0
    converted: bool = False
    duration: float = 0.0

    def to_dict(self) -> dict:
        return {
            "audioCodec": self.codec,
            "audioChannels": self.channels,
            "audioConverted": self.converted,
            "audioDuration": self.duration,
        }

    @classmethod
    def from_dict(cls, item: dict) -> AudioMetadata:
        if not isinstance(item, dict):
            raise ValueError("audio metadata must be an object")
        return cls(
            codec=str(item.get("audioCodec") or ""),
            channels=int(item.get("audioChannels") or 0),
            converted=bool(item.get("audioConverted") or False),
            duration=float(item.get("audioDuration") or 0.0),
        )


@dataclass
class VariantManifest:
    name: str
    thumbnail: str
    model: str
    kind: str = "panorama"
    width: int | None = None
    height: int | None = None
    yaw: float = 0.0
    ambient_sound: str = ""
    audio: AudioMetadata = field(default_factory=AudioMetadata)

    def to_dict(self) -> dict:
        result = {
            "kind": self.kind,
            "name": self.name,
            "thumbnail": self.thumbnail,
            "model": self.model,
            "width": self.width,
            "height": self.height,
            "yaw": self.yaw,
            "ambientSound": self.ambient_sound,
        }
        result.update(self.audio.to_dict())
        return result

    @classmethod
    def from_dict(cls, item: dict) -> VariantManifest:
        if not isinstance(item, dict):
            raise ValueError("a variant must be an object")
        width = item.get("width")
        height = item.get("height")
        return cls(
            name=str(item.get("name") or ""),
            thumbnail=str(item.get("thumbnail") or ""),
            model=str(item.get("model") or ""),
            kind=str(item.get("kind") or "panorama"),
            width=int(width) if width is not None else None,
            height=int(height) if height is not None else None,
            yaw=float(item.get("yaw") or 0.0),
            ambient_sound=str(item.get("ambientSound") or ""),
            audio=AudioMetadata.from_dict(item),
        )


@dataclass
class HomeManifest:
    package: str
    environment: str
    display_name: str
    variants: list[VariantManifest]
    schema: int = 1
    generator: str = ""
    created_at: str = ""
    thumbnail: str = ""
    apk: str = ""
    version_code: int = 1
    version_name: str = "1.0"
    signature: str = ""
    certificate_sha256: str = ""
    sha256: str = ""
    size: int = 0
    auto: bool | None = None
    compatibility: dict = field(default_factory=dict)
    project: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        result = dict(self.extra)
        result.update(
            {
                "schema": self.schema,
                "package": self.package,
                "environment": self.environment,
                "displayName": self.display_name,
                "variants": [variant.to_dict() for variant in self.variants],
                "versionCode": self.version_code,
                "versionName": self.version_name,
                "signature": self.signature,
                "certificate_sha256": self.certificate_sha256,
                "sha256": self.sha256,
                "size": self.size,
            }
        )
        if self.generator:
            result["generator"] = self.generator
        if self.created_at:
            result["createdAt"] = self.created_at
        if self.thumbnail:
            result["thumbnail"] = self.thumbnail
        if self.apk:
            result["apk"] = self.apk
        if self.auto is not None:
            result["auto"] = self.auto
        if self.compatibility:
            result["compatibility"] = self.compatibility
        if self.project:
            result["project"] = self.project
        return result

    @classmethod
    def from_dict(cls, data: dict) -> HomeManifest:
        if not isinstance(data, dict):
            raise ValueError("home.json must be an object")
        variants = data.get("variants")
        if variants is None:
            variants = []
        elif not isinstance(variants, list):
            raise ValueError("variants must be a list")
        known = _HOME_MANIFEST_KEYS
        return cls(
            package=str(data.get("package") or ""),
            environment=str(data.get("environment") or ""),
            display_name=str(data.get("displayName") or ""),
            variants=[VariantManifest.from_dict(item) for item in variants],
            schema=int(data.get("schema") or 1),
            generator=str(data.get("generator") or ""),
            created_at=str(data.get("createdAt") or ""),
            thumbnail=str(data.get("thumbnail") or ""),
            apk=str(data.get("apk") or ""),
            version_code=int(data.get("versionCode") or 1),
            version_name=str(data.get("versionName") or "1.0"),
            signature=str(data.get("signature") or ""),
            certificate_sha256=str(data.get("certificate_sha256") or ""),
            sha256=str(data.get("sha256") or ""),
            size=int(data.get("size") or 0),
            auto=data.get("auto") if isinstance(data.get("auto"), bool) else None,
            compatibility=data.get("compatibility") if isinstance(data.get("compatibility"), dict) else {},
            project=str(data.get("project") or ""),
            extra={key: value for key, value in data.items() if key not in known},
        )


_HOME_MANIFEST_KEYS = {
    "schema",
    "package",
    "environment",
    "displayName",
    "variants",
    "versionCode",
    "versionName",
    "signature",
    "certificate_sha256",
    "sha256",
    "size",
    "generator",
    "createdAt",
    "thumbnail",
    "apk",
    "auto",
    "compatibility",
    "project",
}


def _validate_variant(variant: object, index: int) -> None:
    if not isinstance(variant, dict):
        raise ArtifactError(f"artifact variant {index} is not an object")
    if not str(variant.get("name") or "").strip():
        raise ArtifactError(f"artifact variant {index} has no name")
    if not str(variant.get("thumbnail") or "").strip():
        raise ArtifactError(f"artifact variant {index} has no thumbnail")
    codec = str(variant.get("audioCodec") or "")
    if codec and codec not in AUDIO_CODECS:
        raise ArtifactError(f"artifact variant {index} has an unknown audio codec")
    channels = variant.get("audioChannels")
    if channels is not None and (not isinstance(channels, int) or not 0 <= channels <= 8):
        raise ArtifactError(f"artifact variant {index} has an invalid audio channel count")
    if "audioConverted" in variant and not isinstance(variant["audioConverted"], bool):
        raise ArtifactError(f"artifact variant {index} has an invalid audioConverted flag")
    duration = variant.get("audioDuration")
    if duration is not None and (not isinstance(duration, (int, float)) or duration < 0):
        raise ArtifactError(f"artifact variant {index} has an invalid audio duration")


def validate_manifest(manifest: dict | HomeManifest) -> None:
    if isinstance(manifest, HomeManifest):
        manifest = manifest.to_dict()
    if not isinstance(manifest, dict):
        raise ArtifactError("home.json must be an object")
    if manifest.get("schema") != 1:
        raise ArtifactError("unsupported artifact schema (expected 1)")
    package = str(manifest.get("package") or "")
    environment = str(manifest.get("environment") or "")
    if not ARTIFACT_PACKAGE_RE.match(package):
        raise ArtifactError("artifact package is invalid")
    if not ENVIRONMENT_RE.match(environment):
        raise ArtifactError("artifact environment is invalid")
    if not str(manifest.get("displayName") or "").strip():
        raise ArtifactError("artifact displayName is missing")
    if not str(manifest.get("signature") or ""):
        raise ArtifactError("artifact signature is missing")
    if not SHA256_RE.match(str(manifest.get("sha256") or "")):
        raise ArtifactError("artifact sha256 is invalid")
    certificate_sha = str(manifest.get("certificate_sha256") or "")
    if certificate_sha and not SHA256_RE.match(certificate_sha):
        raise ArtifactError("artifact certificate_sha256 is invalid")
    variants = manifest.get("variants")
    if not isinstance(variants, list) or not variants:
        raise ArtifactError("artifact has no variants")
    for index, variant in enumerate(variants):
        _validate_variant(variant, index)
    if "auto" in manifest and not isinstance(manifest["auto"], bool):
        raise ArtifactError("artifact auto flag is invalid")
    version_code = manifest.get("versionCode")
    if version_code is not None and (not isinstance(version_code, int) or version_code < 1):
        raise ArtifactError("artifact versionCode is invalid")
    size = manifest.get("size")
    if size is not None and (not isinstance(size, int) or size < 0):
        raise ArtifactError("artifact size is invalid")


def manifest_summary(manifest: dict | HomeManifest) -> str:
    if isinstance(manifest, HomeManifest):
        manifest = manifest.to_dict()
    variants = ", ".join(str(item.get("name") or "?") for item in manifest.get("variants") or [])
    if manifest.get("auto"):
        variants = (variants + " (auto)") if variants else "auto"
    return (
        f"{manifest.get('displayName')} - {manifest.get('package')} - "
        f"{manifest.get('versionName', '1.0')} - {variants or 'no variants'}"
    )


def readme_text() -> str:
    return (
        "GXR Home bundle\n"
        "===============\n\n"
        "This is a ZIP file with a .gxrhome extension. It contains:\n\n"
        "  home.apk       signed data-only Home environment APK\n"
        "  home.json      package, variants, hashes and signature metadata\n"
        "  thumbnail.png  picker thumbnail\n"
        "  project.json   source project used to build this home\n"
        "  previews/      generated previews and asset metadata\n\n"
        "Open it directly in GXR Manager (Homes -> Import .gxrhome),\n"
        "or rename it to .zip to inspect the contents.\n\n"
        "Ambient sound\n"
        "-------------\n"
        "Home receives ambient audio as 4-channel first-order ambisonics.\n"
        "Mono/stereo sources are converted during build; 4-channel sources are\n"
        "stored unchanged.\n"
    )
