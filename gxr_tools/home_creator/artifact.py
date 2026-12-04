"""``.gxrhome`` bundle handling.

The bundle is a plain ZIP so users can rename it to ``.zip`` and inspect it.
The manager only needs ``home.json`` and ``home.apk``; the thumbnail, project
and previews are for humans and for redeploying later.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .manifest import (
    APK_NAME,
    MANIFEST_NAME,
    MAX_APK_BYTES,
    MAX_BUNDLE_BYTES,
    PICKER_THUMB_NAME,
    PROJECT_NAME,
    README_NAME,
    REQUIRED_FILES,
    ArtifactError,
    HomeManifest,
    manifest_summary,
    readme_text,
    validate_manifest,
)

__all__ = [
    "Artifact",
    "ArtifactError",
    "bundle",
    "extract_artifact",
    "manifest_summary",
    "read_artifact",
]


@dataclass
class Artifact:
    manifest: dict
    manifest_model: HomeManifest | None = None
    apk_path: Path | None = None
    apk_bytes: bytes = b""
    thumbnail_path: Path | None = None
    thumbnail_bytes: bytes = b""
    project: dict = field(default_factory=dict)
    source: Path | None = None

    @property
    def sha256(self) -> str:
        if self.apk_bytes:
            return hashlib.sha256(self.apk_bytes).hexdigest()
        if self.apk_path is not None:
            return hashlib.sha256(self.apk_path.read_bytes()).hexdigest()
        return ""


MAX_EXTRACTED_BYTES = MAX_BUNDLE_BYTES * 2
MAX_COMPRESSION_RATIO = 200


def _safe_member(name: str) -> bool:
    if not name or "\\" in name or ":" in name or "\x00" in name:
        return False
    if any(ord(char) < 32 for char in name):
        return False
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        return False
    return all(part not in {"", "."} for part in path.parts)


def _validated_infos(archive: zipfile.ZipFile, *, check_ratio: bool = True) -> list[zipfile.ZipInfo]:
    infos = archive.infolist()
    seen: set[str] = set()
    total = 0
    for info in infos:
        if not _safe_member(info.filename):
            raise ArtifactError("bundle contains an unsafe path")
        if info.filename in seen:
            raise ArtifactError(f"bundle contains a duplicate entry: {info.filename}")
        seen.add(info.filename)
        total += info.file_size
        if total > MAX_EXTRACTED_BYTES:
            raise ArtifactError("bundle expands to too much data")
        if check_ratio and info.file_size and info.compress_size:
            ratio = info.file_size / info.compress_size
            if ratio > MAX_COMPRESSION_RATIO:
                raise ArtifactError(f"suspicious compression ratio in {info.filename}")
    return infos


def bundle(artifact_dir: str | Path, output: str | Path) -> Path:
    source = Path(artifact_dir)
    manifest_path = source / MANIFEST_NAME
    apk_path = source / APK_NAME
    if not manifest_path.is_file() or not apk_path.is_file():
        raise ArtifactError("artifact directory needs home.json and home.apk")
    if not (source / PICKER_THUMB_NAME).is_file():
        raise ArtifactError("artifact directory needs thumbnail.png")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtifactError(f"could not read {MANIFEST_NAME}: {exc}") from exc
    validate_manifest(manifest)
    if hashlib.sha256(apk_path.read_bytes()).hexdigest() != manifest.get("sha256"):
        raise ArtifactError("home.apk does not match home.json")
    target = Path(output)
    if target.suffix.lower() != ".gxrhome":
        target = target.with_suffix(".gxrhome")
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, raw = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    os.close(fd)
    temporary = Path(raw)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(source.rglob("*")):
                if path.is_symlink():
                    raise ArtifactError(f"artifact contains a symbolic link: {path.name}")
                if not path.is_file():
                    continue
                relative = path.relative_to(source).as_posix()
                if not _safe_member(relative):
                    raise ArtifactError(f"artifact contains an unsafe path: {relative}")
                archive.write(path, relative)
            if README_NAME not in archive.namelist():
                archive.writestr(README_NAME, readme_text())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def read_artifact(path: str | Path, *, verify_hash: bool = True) -> Artifact:
    source = Path(path)
    if source.is_dir():
        return _read_directory(source, verify_hash=verify_hash)
    if not source.is_file():
        raise ArtifactError(f"artifact not found: {source}")
    if source.stat().st_size > MAX_BUNDLE_BYTES:
        raise ArtifactError("bundle is too large")
    try:
        with zipfile.ZipFile(source) as archive:
            infos = _validated_infos(archive, check_ratio=False)
            names = {info.filename for info in infos}
            for required in REQUIRED_FILES:
                if required not in names:
                    raise ArtifactError(f"bundle is missing {required}")
            if archive.getinfo(MANIFEST_NAME).file_size > 5 * 1024 * 1024:
                raise ArtifactError("home.json is too large")
            try:
                manifest = json.loads(archive.read(MANIFEST_NAME))
            except json.JSONDecodeError as exc:
                raise ArtifactError(f"home.json is invalid: {exc}") from exc
            validate_manifest(manifest)
            try:
                manifest_model = HomeManifest.from_dict(manifest)
            except (TypeError, ValueError) as exc:
                raise ArtifactError(f"home.json has an invalid typed shape: {exc}") from exc
            apk_info = archive.getinfo(APK_NAME)
            if apk_info.file_size > MAX_APK_BYTES:
                raise ArtifactError("APK is too large")
            thumbnail_info = archive.getinfo(PICKER_THUMB_NAME)
            if thumbnail_info.file_size > 10 * 1024 * 1024:
                raise ArtifactError("thumbnail is too large")
            apk_bytes = archive.read(APK_NAME)
            if verify_hash and hashlib.sha256(apk_bytes).hexdigest() != manifest.get("sha256"):
                raise ArtifactError("home.apk does not match home.json")
            thumbnail = archive.read(PICKER_THUMB_NAME)
            project = {}
            if PROJECT_NAME in names and archive.getinfo(PROJECT_NAME).file_size <= 20 * 1024 * 1024:
                try:
                    project = json.loads(archive.read(PROJECT_NAME))
                except json.JSONDecodeError:
                    project = {}
    except zipfile.BadZipFile as exc:
        raise ArtifactError("not a valid .gxrhome ZIP") from exc
    return Artifact(
        manifest=manifest,
        manifest_model=manifest_model,
        apk_bytes=apk_bytes,
        thumbnail_bytes=thumbnail,
        project=project,
        source=source,
    )


def _read_directory(source: Path, *, verify_hash: bool) -> Artifact:
    try:
        manifest = json.loads((source / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtifactError(f"could not read {MANIFEST_NAME}: {exc}") from exc
    validate_manifest(manifest)
    try:
        manifest_model = HomeManifest.from_dict(manifest)
    except (TypeError, ValueError) as exc:
        raise ArtifactError(f"home.json has an invalid typed shape: {exc}") from exc
    apk_path = source / APK_NAME
    if not apk_path.is_file():
        raise ArtifactError("artifact is missing home.apk")
    if verify_hash and hashlib.sha256(apk_path.read_bytes()).hexdigest() != manifest.get("sha256"):
        raise ArtifactError("home.apk does not match home.json")
    thumbnail = source / PICKER_THUMB_NAME
    project = {}
    project_path = source / PROJECT_NAME
    if project_path.is_file():
        try:
            project = json.loads(project_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            project = {}
    return Artifact(
        manifest=manifest,
        manifest_model=manifest_model,
        apk_path=apk_path,
        thumbnail_path=thumbnail if thumbnail.is_file() else None,
        project=project,
        source=source,
    )


def extract_artifact(path: str | Path, destination: str | Path) -> Path:
    """Safely extract a bundle into a destination directory."""
    source = Path(path)
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        if source.is_symlink():
            raise ArtifactError("artifact directory is a symbolic link")
        total = 0
        for path in sorted(source.rglob("*")):
            if path.is_symlink():
                raise ArtifactError(f"artifact contains a symbolic link: {path.name}")
            if not path.is_file():
                continue
            relative = path.relative_to(source).as_posix()
            if not _safe_member(relative):
                raise ArtifactError(f"artifact contains an unsafe path: {relative}")
            total += path.stat().st_size
            if total > MAX_EXTRACTED_BYTES:
                raise ArtifactError("artifact expands to too much data")
            destination_path = target / relative
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination_path)
        return target
    try:
        with zipfile.ZipFile(source) as archive:
            _validated_infos(archive)
            archive.extractall(target)
    except zipfile.BadZipFile as exc:
        raise ArtifactError("not a valid .gxrhome ZIP") from exc
    return target
