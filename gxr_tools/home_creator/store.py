"""Project workspace, asset uploads, previews and builds for the panorama creator."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from functools import wraps
from pathlib import Path

from .artifact import bundle
from .assets import AssetError, inspect_image
from .audio import AudioError, inspect_ogg, waveform_peaks
from .build import build_project
from .panorama import (
    MAX_IMAGE_BYTES,
    PanoramaError,
    encode_texture,
    load_equirectangular,
    normalize_width,
    perspective_preview,
)
from .paths import ensure_layout, exports_dir, keys_dir, projects_dir
from .project import (
    ProjectError,
    load_project,
    parse_quality,
    parse_size,
    parse_yaw,
    validate_display_name,
    validate_environment,
    validate_package,
    validate_panorama_image,
    validate_project,
    validate_variant_name,
)

ASSET_KINDS = {
    "panorama": {
        "field": "panorama",
        "label": "Panorama",
        "title": "Panorama",
        "noun": "a 2:1 panorama",
        "hint": "JPG, PNG or WebP, at least 1024px wide",
        "extensions": (".jpg", ".jpeg", ".png", ".webp"),
        "wide": True,
        "limit": MAX_IMAGE_BYTES,
    },
    "thumbnail": {
        "field": "thumbnail",
        "label": "Thumbnail",
        "title": "Picker thumbnail",
        "noun": "a thumbnail",
        "hint": "PNG, JPG or WebP, 512px recommended",
        "extensions": (".png", ".jpg", ".jpeg", ".webp"),
        "wide": False,
        "limit": 20 * 1024 * 1024,
    },
    "ambient": {
        "field": "ambientSound",
        "label": "Ambient sound",
        "title": "Ambient sound",
        "noun": "an OGG or Opus file",
        "hint": "OGG Vorbis or Opus (.ogg, .opus)",
        "extensions": (".ogg", ".opus"),
        "wide": False,
        "limit": 25 * 1024 * 1024,
    },
}
ASSET_FIELDS = {kind: str(spec["field"]) for kind, spec in ASSET_KINDS.items()}
ASSET_EXTENSIONS = {kind: tuple(spec["extensions"]) for kind, spec in ASSET_KINDS.items()}
ASSET_LIMITS = {kind: int(spec["limit"]) for kind, spec in ASSET_KINDS.items()}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")


def asset_schema() -> dict:
    kinds = {}
    for kind, spec in ASSET_KINDS.items():
        extensions = list(spec["extensions"])
        kinds[kind] = {
            **{key: value for key, value in spec.items() if key != "field"},
            "extensions": extensions,
            "accept": ",".join(extensions),
        }
    return {"kinds": kinds}


class CreatorError(RuntimeError):
    status = 400


class CreatorNotFound(CreatorError):
    status = 404


def _locked(method: Callable):
    """Serialize mutating operations on a ProjectStore instance."""

    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


def _asset_mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError as exc:
        raise CreatorNotFound("the asset is no longer available") from exc


def _asset_read(path: Path, label: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise CreatorNotFound(f"the {label} is no longer available") from exc


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    os.close(fd)
    temporary = Path(raw)
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_json(path: Path, data: dict) -> None:
    _write_text(path, json.dumps(data, indent=2))


def _extension_mime(path: Path) -> str:
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
    }.get(path.suffix.lower(), "application/octet-stream")


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "home"
    if not slug[0].isalnum():
        slug = "home-" + slug
    slug = slug[:48].strip("-")
    return slug or "home"


class ProjectStore:
    def __init__(
        self,
        root: str | Path | None = None,
        exports: str | Path | None = None,
        key_dir: str | Path | None = None,
    ) -> None:
        if root is None or exports is None:
            ensure_layout()
        self.root = Path(root) if root is not None else projects_dir()
        self.exports = Path(exports) if exports is not None else exports_dir()
        self.key_dir = Path(key_dir) if key_dir is not None else keys_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self.exports.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._active: str = ""
        self._active_file = self.root / ".last-project"
        self._preview_cache: dict[tuple, bytes] = {}
        self._waveform_cache: dict[tuple, list[float]] = {}
        self.last_build: dict | None = None
        self._restore_active()

    # ---------------------------------------------------------- active state
    def _restore_active(self) -> None:
        try:
            slug = self._active_file.read_text(encoding="utf-8").strip()
        except OSError:
            return
        if SLUG_RE.match(slug) and (self.root / slug / "project.json").is_file():
            self._active = slug

    def _remember_active(self) -> None:
        try:
            _write_text(self._active_file, self._active)
        except OSError:
            pass

    # ------------------------------------------------------------- projects
    @_locked
    def list_projects(self) -> list[dict]:
        items = []
        try:
            entries = list(self.root.iterdir())
        except OSError:
            return items
        for directory in entries:
            project_path = directory / "project.json"
            if not project_path.is_file():
                continue
            try:
                data = json.loads(project_path.read_text(encoding="utf-8"))
                stat = project_path.stat()
            except (OSError, json.JSONDecodeError):
                continue
            items.append(
                {
                    "slug": directory.name,
                    "name": data.get("name") or directory.name,
                    "package": data.get("package") or "",
                    "environment": data.get("environment") or "",
                    "updated": stat.st_mtime,
                    "active": directory.name == self._active,
                }
            )
        items.sort(key=lambda item: item["updated"], reverse=True)
        return items

    def _workspace(self, slug: str | None = None) -> Path:
        name = slug if slug is not None else self._active
        if not name or not SLUG_RE.match(name):
            raise CreatorNotFound("no project is open")
        workspace = self.root / name
        if not (workspace / "project.json").is_file():
            raise CreatorNotFound("project not found")
        return workspace

    def _data(self) -> dict:
        workspace = self._workspace()
        try:
            data = json.loads((workspace / "project.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CreatorError(f"could not read project: {exc}") from exc
        if not isinstance(data, dict):
            raise CreatorError("project.json is not an object")
        return data

    def _save(self, data: dict) -> None:
        workspace = self._workspace()
        _write_json(workspace / "project.json", data)

    @_locked
    def new(self, payload: dict) -> dict:
        try:
            name = validate_display_name(payload.get("name") or "My Home")
            base = _slug(name)
            environment = validate_environment(
                str(payload.get("environment") or "").strip() or re.sub(r"[^a-z0-9_]+", "", base)
            )
            package = validate_package(str(payload.get("package") or "").strip() or f"dev.gxr.homes.{environment}")
            size_text = str(payload.get("size") or "8k").strip().lower()
            parse_size(size_text)
            quality = parse_quality(payload.get("quality") or 98)
        except ProjectError as exc:
            raise CreatorError(str(exc)) from exc
        slug = base
        index = 2
        while (self.root / slug).exists():
            slug = f"{base}-{index}"
            index += 1
        workspace = self.root / slug
        (workspace / "assets").mkdir(parents=True)
        data = {
            "schema": 1,
            "package": package,
            "environment": environment,
            "name": name,
            "versionCode": 1,
            "versionName": "1.0",
            "size": size_text,
            "quality": quality,
            "auto": False,
            "variants": {},
        }
        _write_json(workspace / "project.json", data)
        self._active = slug
        self._remember_active()
        self.last_build = None
        return self.state()

    @_locked
    def open(self, slug: str) -> dict:
        workspace = self._workspace(slug)
        self._active = workspace.name
        self._remember_active()
        self.last_build = None
        return self.state()

    @_locked
    def close(self) -> dict:
        self._active = ""
        self._active_file.unlink(missing_ok=True)
        self.last_build = None
        return self.state()

    @_locked
    def delete_project(self, slug: str) -> dict:
        if not SLUG_RE.match(slug):
            raise CreatorNotFound("project not found")
        root = self.root.resolve()
        workspace = (self.root / slug).resolve()
        if not workspace.is_relative_to(root) or not (workspace / "project.json").is_file():
            raise CreatorNotFound("project not found")
        try:
            data = json.loads((workspace / "project.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        package = str(data.get("package") or "")
        shutil.rmtree(workspace)
        if package:
            library_root = (self.root.parent / "library").resolve()
            library = (library_root / package).resolve()
            if library.is_relative_to(library_root) and library.is_dir():
                shutil.rmtree(library, ignore_errors=True)
        if self._active == slug:
            self._active = ""
            self._active_file.unlink(missing_ok=True)
            self.last_build = None
        return self.state()

    # --------------------------------------------------------------- fields
    @_locked
    def update_fields(self, payload: dict) -> dict:
        data = self._data()
        try:
            if "name" in payload:
                data["name"] = validate_display_name(payload["name"])
            if "package" in payload:
                data["package"] = validate_package(payload["package"])
            if "environment" in payload:
                data["environment"] = validate_environment(payload["environment"])
            if "versionCode" in payload:
                try:
                    version_code = int(payload["versionCode"])
                except (TypeError, ValueError) as exc:
                    raise CreatorError("versionCode must be an integer") from exc
                if version_code < 1:
                    raise CreatorError("versionCode must be at least 1")
                data["versionCode"] = version_code
            if "versionName" in payload:
                data["versionName"] = str(payload["versionName"]).strip() or "1.0"
            if "size" in payload:
                size = str(payload["size"]).strip().lower()
                if size not in {"4k", "8k", "4096", "8192"}:
                    raise CreatorError("size must be 4k or 8k")
                parse_size(size)
                data["size"] = size
            if "quality" in payload:
                data["quality"] = parse_quality(payload["quality"])
            if "auto" in payload:
                enabled = payload["auto"]
                if not isinstance(enabled, bool):
                    raise CreatorError("auto must be true or false")
                names = set((data.get("variants") or {}).keys())
                if enabled and not {"day", "night"} <= names:
                    raise CreatorError("auto theme requires variants named day and night")
                data["auto"] = enabled
        except ProjectError as exc:
            raise CreatorError(str(exc)) from exc
        self._save(data)
        return self.state()

    # ------------------------------------------------------------- variants
    @_locked
    def add_variant(self, payload: dict) -> dict:
        name = str(payload.get("name") or "").strip().lower()
        try:
            validate_variant_name(name)
        except ProjectError as exc:
            raise CreatorError("variant names must be 2-32 lowercase letters, digits or underscores") from exc
        data = self._data()
        variants = data.setdefault("variants", {})
        if name in variants:
            raise CreatorError("that variant already exists")
        variants[name] = {}
        self._save(data)
        return self.state()

    @_locked
    def remove_variant(self, name: str) -> dict:
        data = self._data()
        variants = data.setdefault("variants", {})
        if name not in variants:
            raise CreatorNotFound("variant not found")
        variants.pop(name)
        self._save(data)
        workspace = self._workspace()
        shutil.rmtree(workspace / "assets" / name, ignore_errors=True)
        return self.state()

    @_locked
    def update_variant(self, name: str, payload: dict) -> dict:
        data = self._data()
        variants = data.setdefault("variants", {})
        if name not in variants:
            raise CreatorNotFound("variant not found")
        item = variants[name]
        try:
            if "yaw" in payload:
                item["yaw"] = parse_yaw(payload["yaw"])
            if "size" in payload and payload["size"]:
                size = str(payload["size"]).strip().lower()
                parse_size(size)
                item["size"] = size
            if "quality" in payload and payload["quality"]:
                item["quality"] = parse_quality(payload["quality"])
        except ProjectError as exc:
            message = str(exc)
            if "yaw" in message:
                raise CreatorError("yaw must be a number") from exc
            raise CreatorError(message) from exc
        self._save(data)
        return self.state()

    # --------------------------------------------------------------- assets
    @_locked
    def upload(self, variant: str, kind: str, filename: str, data: bytes) -> dict:
        if kind not in ASSET_FIELDS:
            raise CreatorError("unknown asset type")
        if not data:
            raise CreatorError("the uploaded file is empty")
        if len(data) > ASSET_LIMITS[kind]:
            raise CreatorError(f"file is larger than {ASSET_LIMITS[kind] // (1024 * 1024)} MB")
        extension = Path(str(filename or "")).suffix.lower()
        if extension not in ASSET_EXTENSIONS[kind]:
            raise CreatorError(f"expected {', '.join(ASSET_EXTENSIONS[kind])} for {kind}")
        project = self._data()
        variants = project.setdefault("variants", {})
        if variant not in variants:
            raise CreatorNotFound("variant not found")
        workspace = self._workspace()
        target_dir = workspace / "assets" / variant
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{kind}{extension}"
        temporary = target_dir / f".upload-{kind}{extension}"
        existing = variants[variant].get(ASSET_FIELDS[kind])
        try:
            temporary.write_bytes(data)
            self._validate_asset(kind, temporary)
            temporary.replace(target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        if existing:
            old = (workspace / existing).resolve()
            if old != target.resolve() and old.is_relative_to(workspace.resolve()):
                old.unlink(missing_ok=True)
        variants[variant][ASSET_FIELDS[kind]] = target.relative_to(workspace).as_posix()
        if kind == "ambient":
            # Older projects used "ambient"; keep the canonical key only.
            variants[variant].pop("ambient", None)
        self._save(project)
        return self.state()

    def _validate_asset(self, kind: str, path: Path) -> None:
        if kind == "panorama":
            try:
                validate_panorama_image(inspect_image(path))
            except ProjectError as exc:
                raise CreatorError(str(exc)) from exc
        elif kind == "ambient":
            audio = inspect_ogg(path)
            if audio.channels not in (1, 2, 4):
                raise CreatorError(
                    f"ambient audio must be mono, stereo or 4-channel; {audio.channels} channels are not supported"
                )
        elif kind == "thumbnail":
            inspect_image(path)

    @_locked
    def remove_asset(self, variant: str, kind: str) -> dict:
        if kind not in ASSET_FIELDS:
            raise CreatorError("unknown asset type")
        data = self._data()
        variants = data.setdefault("variants", {})
        if variant not in variants:
            raise CreatorNotFound("variant not found")
        field = ASSET_FIELDS[kind]
        relative = variants[variant].pop(field, "")
        if not relative and kind == "ambient":
            relative = variants[variant].pop("ambient", "")
        if relative:
            workspace = self._workspace().resolve()
            path = (workspace / relative).resolve()
            if path.is_relative_to(workspace):
                path.unlink(missing_ok=True)
        self._save(data)
        return self.state()

    def asset_bytes(self, variant: str, kind: str) -> bytes:
        if kind not in ASSET_FIELDS:
            raise CreatorError("unknown asset type")
        data = self._data()
        relative = (data.get("variants", {}).get(variant) or {}).get(ASSET_FIELDS[kind])
        if not relative:
            raise CreatorNotFound(f"{kind} is not set")
        workspace = self._workspace().resolve()
        path = (workspace / relative).resolve()
        if not path.is_relative_to(workspace) or not path.is_file():
            raise CreatorNotFound(f"{kind} is not available")
        return path.read_bytes()

    def asset_media_type(self, variant: str, kind: str) -> str:
        data = self._data()
        relative = (data.get("variants", {}).get(variant) or {}).get(ASSET_FIELDS[kind])
        if not relative:
            raise CreatorNotFound(f"{kind} is not set")
        return _extension_mime(Path(relative))

    # -------------------------------------------------------------- previews
    def _variant_path(
        self,
        variant: str,
        field: str,
        *,
        data: dict | None = None,
        workspace: Path | None = None,
    ) -> Path | None:
        project = data if data is not None else self._data()
        item = project.get("variants", {}).get(variant) or {}
        relative = item.get(field)
        if not relative and field == "ambientSound":
            # Older projects used "ambient"; load_project accepts both.
            relative = item.get("ambient")
        if not relative:
            return None
        root = (workspace or self._workspace()).resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            return None
        return path

    def preview_panorama(self, variant: str, yaw: float = 0.0, size: int = 768) -> bytes:
        path = self._variant_path(variant, "panorama")
        if path is None:
            raise CreatorNotFound("panorama is not set")
        key = ("pano", str(path), _asset_mtime(path), round(float(yaw) % 360, 2), int(size))
        with self._lock:
            if key in self._preview_cache:
                return self._preview_cache[key]
        panorama = load_equirectangular(_asset_read(path, "panorama"))
        data = perspective_preview(panorama.image, yaw_deg=float(yaw), size=size)
        with self._lock:
            self._cache_put(key, data)
        return data

    def preview_equirectangular(self, variant: str, width: int = 2048) -> bytes:
        path = self._variant_path(variant, "panorama")
        if path is None:
            raise CreatorNotFound("panorama is not set")
        target = max(1024, min(int(width), 4096))
        key = ("equirect", str(path), _asset_mtime(path), target)
        with self._lock:
            if key in self._preview_cache:
                return self._preview_cache[key]
        panorama = load_equirectangular(_asset_read(path, "panorama"))
        resized = normalize_width(panorama.image, target)
        data = encode_texture(resized, quality=88, subsampling=0)
        with self._lock:
            self._cache_put(key, data)
        return data

    def preview_thumbnail(self, variant: str, yaw: float | None = None) -> bytes:
        path = self._variant_path(variant, "thumbnail")
        if path is not None:
            return _asset_read(path, "thumbnail")
        pano = self._variant_path(variant, "panorama")
        if pano is None:
            raise CreatorNotFound("thumbnail is not set")
        if yaw is None:
            item = self._data().get("variants", {}).get(variant) or {}
            try:
                yaw = float(item.get("yaw") or 0.0)
            except (TypeError, ValueError):
                yaw = 0.0
        yaw = float(yaw) % 360.0
        key = ("thumb", str(pano), _asset_mtime(pano), round(yaw, 2))
        with self._lock:
            if key in self._preview_cache:
                return self._preview_cache[key]
        panorama = load_equirectangular(_asset_read(pano, "panorama"))
        data = perspective_preview(panorama.image, yaw_deg=yaw, size=512)
        with self._lock:
            self._cache_put(key, data)
        return data

    def preview_waveform(self, variant: str, buckets: int = 240) -> list[float]:
        path = self._variant_path(variant, "ambientSound")
        if path is None:
            raise CreatorNotFound("ambient sound is not set")
        buckets = max(32, min(int(buckets), 1024))
        key = ("wave", str(path), _asset_mtime(path), buckets)
        with self._lock:
            if key in self._waveform_cache:
                return self._waveform_cache[key]
        peaks = waveform_peaks(path, buckets)
        with self._lock:
            if len(self._waveform_cache) > 60:
                self._waveform_cache.clear()
            self._waveform_cache[key] = peaks
        return peaks

    def _cache_put(self, key: tuple, data: bytes) -> None:
        if len(self._preview_cache) > 60:
            self._preview_cache.clear()
        self._preview_cache[key] = data

    # ----------------------------------------------------------------- state
    @_locked
    def state(self) -> dict:
        projects = self.list_projects()
        if not self._active:
            return {"active": None, "projects": projects, "exports": str(self.exports)}
        workspace = self._workspace()
        data = self._data()
        project_path = workspace / "project.json"
        validation = self._validation(project_path)
        assets = {
            name: self._variant_info(name, item, data=data, workspace=workspace)
            for name, item in (data.get("variants") or {}).items()
        }
        return {
            "active": self._active,
            "projects": projects,
            "exports": str(self.exports),
            "workspace": str(workspace),
            "project": data,
            "assets": assets,
            "validation": validation,
            "build": self.last_build,
        }

    def _validation(self, project_path: Path) -> dict:
        try:
            project = load_project(project_path)
            if not project.variants:
                raise ProjectError("add at least one variant")
            report = validate_project(project)
            return {"ok": True, "errors": [], "warnings": list(report.warnings)}
        except (ProjectError, AssetError, AudioError, PanoramaError, OSError, ValueError) as exc:
            return {"ok": False, "errors": [str(exc)], "warnings": []}

    def _variant_info(self, name: str, item: dict, *, data: dict | None = None, workspace: Path | None = None) -> dict:
        info: dict = {}
        try:
            yaw = parse_yaw(item.get("yaw") or 0.0)
        except ProjectError:
            yaw = 0.0
        panorama = self._variant_path(name, "panorama", data=data, workspace=workspace)
        if panorama is not None:
            try:
                image = inspect_image(panorama)
                info["panorama"] = {
                    "filename": panorama.name,
                    "width": image.width,
                    "height": image.height,
                    "size": image.size,
                    "preview_url": (f"/api/preview/pano?variant={name}&yaw={yaw:.2f}&v={panorama.stat().st_mtime_ns}"),
                    "asset_url": f"/api/preview/equirect?variant={name}&v={panorama.stat().st_mtime_ns}",
                }
            except AssetError:
                pass
        thumbnail = self._variant_path(name, "thumbnail", data=data, workspace=workspace)
        if thumbnail is not None:
            try:
                image = inspect_image(thumbnail)
                info["thumbnail"] = {
                    "filename": thumbnail.name,
                    "width": image.width,
                    "height": image.height,
                    "size": image.size,
                    "url": f"/api/preview/thumbnail?variant={name}&v={thumbnail.stat().st_mtime_ns}",
                }
            except AssetError:
                pass
        elif panorama is not None:
            info["thumbnail"] = {
                "generated": True,
                "url": (f"/api/preview/thumbnail?variant={name}&yaw={yaw:.2f}&v={panorama.stat().st_mtime_ns}"),
            }
        ambient = self._variant_path(name, "ambientSound", data=data, workspace=workspace)
        if ambient is not None:
            try:
                audio = inspect_ogg(ambient)
                info["ambient"] = {
                    "filename": ambient.name,
                    "codec": audio.codec,
                    "sample_rate": audio.sample_rate,
                    "channels": audio.channels,
                    "duration": audio.duration,
                    "size": audio.size,
                    "url": f"/api/asset/audio?variant={name}&v={ambient.stat().st_mtime_ns}",
                    "waveform_url": (f"/api/preview/waveform?variant={name}&v={ambient.stat().st_mtime_ns}"),
                }
            except AudioError:
                pass
        return info

    # ----------------------------------------------------------------- build
    @_locked
    def build(self) -> dict:
        workspace = self._workspace()
        project = load_project(workspace / "project.json")
        if not project.variants:
            raise CreatorError("add at least one variant before building")
        report = validate_project(project)
        staged = Path(tempfile.mkdtemp(prefix=".build-", dir=str(workspace)))
        try:
            outcome = build_project(
                project,
                staged,
                key_dir=self.key_dir,
                generate_previews=True,
                report=report,
            )
            target = self.exports / f"{project.environment}.gxrhome"
            bundle(outcome.artifact_dir, target)
            output = workspace / "build"
            previous = None
            if output.exists():
                previous = workspace / f".build-old-{os.urandom(4).hex()}"
                os.replace(output, previous)
            try:
                os.replace(staged, output)
            except Exception:
                if previous is not None and previous.exists() and not output.exists():
                    os.replace(previous, output)
                raise
            if previous is not None:
                shutil.rmtree(previous, ignore_errors=True)
            outcome.artifact_dir = output
        except Exception:
            shutil.rmtree(staged, ignore_errors=True)
            raise
        self.last_build = {
            "ok": True,
            "path": str(target),
            "size": target.stat().st_size,
            "manifest": outcome.manifest,
            "warnings": report.warnings,
            "at": time.time(),
        }
        return self.last_build
