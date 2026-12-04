"""Assemble and sign a data-only home-environment APK."""

from __future__ import annotations

import hashlib
import os
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .axml import build_manifest, empty_resources_arsc
from .signing import apk_signature_metadata, sign_home_apk
from .vendor.sign_apk.keys import KeyMaterial


@dataclass
class BuildResult:
    apk_path: Path
    package: str
    environment: str
    display_name: str
    version_code: int
    version_name: str
    thumbnail: str
    signature: str
    certificate_sha256: str
    sha256: str
    size: int
    metadata: dict = field(default_factory=dict)


def _asset_files(assets: dict[str, bytes]) -> dict[str, bytes]:
    """Normalise creator-provided asset keys to ``assets/...`` paths."""
    out: dict[str, bytes] = {}
    for name, data in assets.items():
        clean = name.replace("\\", "/").lstrip("/")
        if clean.startswith("assets/"):
            clean = clean[7:]
        parts = clean.split("/")
        if not clean or any(part in {"", ".", ".."} for part in parts):
            raise ValueError(f"invalid asset path: {name}")
        out[f"assets/{clean}"] = data
    return out


def build_home_apk(
    output_path: str | Path,
    *,
    package: str,
    environment: str,
    label: str,
    assets: dict[str, bytes],
    key: KeyMaterial,
    version_code: int = 1,
    version_name: str = "1.0",
    thumbnail: str = "thumb.png",
    min_sdk: int = 26,
    target_sdk: int = 34,
) -> BuildResult:
    """Build a signed home APK.

    ``assets`` keys are relative to the APK's ``assets/`` directory. They must
    include ``environment_list.xml`` and the environment descriptor/resources.
    """
    if not environment or "/" in environment or "\\" in environment:
        raise ValueError("invalid environment name")
    if not assets:
        raise ValueError("no assets were provided")

    manifest = build_manifest(
        package=package,
        label=label,
        version_code=version_code,
        version_name=version_name,
        min_sdk=min_sdk,
        target_sdk=target_sdk,
    )
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="gxr-home-", suffix=".unsigned.apk", dir=str(output.parent))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("AndroidManifest.xml", manifest)
            archive.writestr("resources.arsc", empty_resources_arsc())
            for name, data in _asset_files(assets).items():
                archive.writestr(name, data)
        sign_home_apk(tmp, output, key)
        data = output.read_bytes()
        sig = apk_signature_metadata(output)
        metadata = {
            "apk": output.name,
            "package": package,
            "environment": environment,
            "displayName": label,
            "versionCode": version_code,
            "versionName": version_name,
            "thumbnail": thumbnail,
            "signature": sig["signature"],
            "certificate_sha256": sig["certificate_sha256"],
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        }
        return BuildResult(
            apk_path=output,
            package=package,
            environment=environment,
            display_name=label,
            version_code=version_code,
            version_name=version_name,
            thumbnail=thumbnail,
            signature=sig["signature"],
            certificate_sha256=sig["certificate_sha256"],
            sha256=metadata["sha256"],
            size=len(data),
            metadata=metadata,
        )
    finally:
        tmp.unlink(missing_ok=True)
