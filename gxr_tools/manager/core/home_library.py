"""Import, preview and deploy ``.gxrhome`` artifacts.

The manager no longer builds homes. It accepts bundles produced by
``gxr-home-creator`` (or compatible tools), stores them in a local library next
to the executable, and pushes the APK through the existing Home deployment
path.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

from gxr_tools.core.paths import ensure_writable_dir, runtime_dir
from gxr_tools.home_creator.artifact import ArtifactError, read_artifact
from gxr_tools.home_creator.manifest import MAX_BUNDLE_BYTES, HomeManifest

from .homes import CUSTOM_PREFIXES, HomesService

IMPORT_RE = re.compile(r"^[0-9a-f]{16}$")
PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")


class HomeImportError(RuntimeError):
    status = 400


class HomeImportNotFound(HomeImportError):
    status = 404


class HomeLibraryService:
    def __init__(self, homes: HomesService, root: str | Path | None = None) -> None:
        self.homes = homes
        base = Path(root) if root is not None else runtime_dir() / "homes"
        self.root = base / "library"
        self.imports = base / "imports"
        self._lock = threading.RLock()
        self._export_cache: dict[str, tuple[int, dict]] = {}
        self._export_thumbs: dict[str, tuple[int, bytes]] = {}
        self._prune_staging()
        self._clear_imports()

    def _prune_staging(self) -> None:
        """Drop staging/rotation directories left by an interrupted deploy."""
        try:
            entries = list(self.root.glob(".*"))
        except OSError:
            return
        for path in entries:
            if path.name.startswith((".deploy-", ".old-")):
                shutil.rmtree(path, ignore_errors=True)

    def cleanup(self) -> None:
        """Drop the pending staged bundle on shutdown."""
        with self._lock:
            self._clear_imports()

    def _clear_imports(self, keep: Path | None = None) -> None:
        """Discard every staged bundle except ``keep``.

        Only one bundle is staged at a time; a new upload replaces the old one
        and closing or restarting the manager drops the pending file.
        """
        try:
            entries = list(self.imports.glob("*.gxrhome"))
        except OSError:
            return
        for path in entries:
            if keep is not None and path == keep:
                continue
            path.unlink(missing_ok=True)

    def _import_path(self, import_id: str) -> Path:
        if not IMPORT_RE.match(str(import_id or "")):
            raise HomeImportNotFound("unknown import")
        path = self.imports / f"{import_id}.gxrhome"
        if not path.is_file():
            raise HomeImportNotFound("unknown import")
        return path

    def preview(self, data: bytes, filename: str = "") -> dict:
        with self._lock:
            if not data:
                raise HomeImportError("the bundle is empty")
            if len(data) > MAX_BUNDLE_BYTES:
                raise HomeImportError("the bundle is larger than 250 MB")
            import_id = secrets.token_hex(8)
            ensure_writable_dir(str(self.imports))
            path = self.imports / f"{import_id}.gxrhome"
            path.write_bytes(data)
            try:
                artifact = read_artifact(path)
            except ArtifactError as exc:
                path.unlink(missing_ok=True)
                raise HomeImportError(str(exc)) from exc
            self._clear_imports(keep=path)
            manifest = artifact.manifest_model or HomeManifest.from_dict(artifact.manifest)
            warnings = []
            if not manifest.package.startswith(CUSTOM_PREFIXES):
                warnings.append("This package is outside the GXR home namespace; GXR Manager will refuse to deploy it.")
            for variant in manifest.variants:
                if variant.audio.codec == "opus":
                    warnings.append(
                        f"variant {variant.name}: Opus audio is accepted; Vorbis is the stock-proven default"
                    )
            return {
                "ok": True,
                "import_id": import_id,
                "filename": filename,
                "manifest": manifest.to_dict(),
                "thumbnail_url": f"/api/homes/import/{import_id}/thumbnail",
                "warnings": warnings,
            }

    def _exports_dir(self) -> Path:
        return self.root.parent / "exports"

    def _export_path(self, name: str) -> Path:
        name = str(name or "").strip()
        if not name or name != Path(name).name or "/" in name or "\\" in name or not name.lower().endswith(".gxrhome"):
            raise HomeImportError("invalid export name")
        root = self._exports_dir().resolve()
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise HomeImportNotFound("export not found")
        return path

    def list_exports(self) -> list[dict]:
        """List ``homes/exports`` bundles with their deployment status."""
        root = self._exports_dir()
        try:
            paths = sorted(root.glob("*.gxrhome"), key=lambda path: path.name.lower())
        except OSError:
            return []
        names = {path.name for path in paths}
        for cached_name in list(self._export_cache):
            if cached_name not in names:
                self._export_cache.pop(cached_name, None)
                self._export_thumbs.pop(cached_name, None)
        try:
            snapshot = self.homes.snapshot()
        except Exception:
            snapshot = {}
        root_active = bool((snapshot.get("root") or {}).get("active"))
        entries = {str(item.get("packageName") or ""): item for item in snapshot.get("server_entries") or []}

        items: list[dict] = []
        for path in paths:
            try:
                stat = path.stat()
            except OSError:
                continue
            cached = self._export_cache.get(path.name)
            if not cached or cached[0] != stat.st_mtime_ns:
                try:
                    artifact = read_artifact(path)
                except (ArtifactError, OSError):
                    continue
                manifest = artifact.manifest_model or HomeManifest.from_dict(artifact.manifest)
                base = {
                    "name": path.name,
                    "display_name": manifest.display_name or path.stem,
                    "package": manifest.package,
                    "environment": manifest.environment,
                    "version_code": manifest.version_code,
                    "version_name": manifest.version_name,
                    "variants": [variant.name for variant in manifest.variants],
                    "sha256": manifest.sha256,
                    "size": stat.st_size,
                    "updated": int(stat.st_mtime),
                    "thumbnail_url": (f"/api/homes/exports/{quote(path.name)}/thumbnail?v={stat.st_mtime_ns}"),
                }
                self._export_cache[path.name] = (stat.st_mtime_ns, base)
                self._export_thumbs[path.name] = (stat.st_mtime_ns, artifact.thumbnail_bytes)
            else:
                base = dict(cached[1])

            package = str(base["package"])
            entry = entries.get(package)
            installed = entry is not None
            deployed_version = int(entry.get("versionCode") or 0) if entry else 0
            deployed_sha = ""
            try:
                data = json.loads((self.root / package / "home.json").read_text(encoding="utf-8"))
                deployed_sha = str(data.get("sha256") or "")
            except (OSError, json.JSONDecodeError, TypeError):
                pass
            update_available = installed and (
                int(base["version_code"]) > deployed_version or (bool(deployed_sha) and deployed_sha != base["sha256"])
            )
            if not root_active:
                status = "unknown"
            elif not installed:
                status = "missing"
            elif update_available:
                status = "update"
            else:
                status = "installed"
            applied = str((snapshot.get("current") or {}).get("packageName") or "") == package
            item = dict(base)
            item.update(
                status=status,
                installed=installed,
                update_available=update_available,
                applied=applied,
            )
            items.append(item)
        return items

    def export_thumbnail(self, name: str) -> bytes:
        path = self._export_path(name)
        try:
            mtime = path.stat().st_mtime_ns
        except OSError as exc:
            raise HomeImportNotFound("export not found") from exc
        cached = self._export_thumbs.get(path.name)
        if cached and cached[0] == mtime:
            data = cached[1]
        else:
            try:
                artifact = read_artifact(path)
            except ArtifactError as exc:
                raise HomeImportError(str(exc)) from exc
            data = artifact.thumbnail_bytes
            self._export_thumbs[path.name] = (mtime, data)
        if not data:
            raise HomeImportNotFound("the export has no thumbnail")
        return data

    def stage_export(self, name: str) -> dict:
        path = self._export_path(name)
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise HomeImportError(f"could not read the export: {exc}") from exc
        return self.preview(data, path.name)

    def thumbnail(self, import_id: str) -> bytes:
        with self._lock:
            path = self._import_path(import_id)
            try:
                artifact = read_artifact(path)
            except ArtifactError as exc:
                raise HomeImportError(str(exc)) from exc
            if not artifact.thumbnail_bytes:
                raise HomeImportNotFound("the bundle has no thumbnail")
            return artifact.thumbnail_bytes

    def deploy(
        self,
        import_id: str,
        *,
        confirm: bool = False,
        freeze: bool = True,
        open_picker: bool = True,
    ) -> dict:
        if not confirm:
            raise HomeImportError("deployment requires confirmation")
        with self._lock:
            path = self._import_path(import_id)
            try:
                artifact = read_artifact(path)
            except ArtifactError as exc:
                raise HomeImportError(str(exc)) from exc
            manifest = artifact.manifest_model or HomeManifest.from_dict(artifact.manifest)
            package = manifest.package
            if not PACKAGE_RE.match(package):
                raise HomeImportError("the bundle package is invalid")
            if not artifact.apk_bytes:
                raise HomeImportError("the bundle has no APK")
            library = self.root / package
            ensure_writable_dir(str(self.root))
            staging = Path(tempfile.mkdtemp(prefix=f".deploy-{package}-", dir=str(self.root)))
            try:
                apk_path = staging / "home.apk"
                thumbnail_path = staging / "thumbnail.png"
                apk_path.write_bytes(artifact.apk_bytes)
                thumbnail_path.write_bytes(artifact.thumbnail_bytes)
                manifest_data = manifest.to_dict()
                (staging / "home.json").write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
                shutil.copy2(path, staging / "home.gxrhome")
                meta = dict(manifest_data)
                meta["apk_path"] = str(apk_path)
                meta["thumbnail_path"] = str(thumbnail_path)
                result = self.homes.deploy_built(
                    apk_path=str(apk_path),
                    meta=meta,
                    confirm=confirm,
                    freeze=freeze,
                    open_picker=open_picker,
                )
                previous = None
                if library.exists():
                    previous = self.root / f".old-{package}-{secrets.token_hex(4)}"
                    os.replace(library, previous)
                try:
                    os.replace(staging, library)
                except Exception:
                    if previous is not None and previous.exists() and not library.exists():
                        os.replace(previous, library)
                    raise
                if previous is not None:
                    shutil.rmtree(previous, ignore_errors=True)
            except Exception:
                shutil.rmtree(staging, ignore_errors=True)
                raise
            path.unlink(missing_ok=True)
            return result

    def list_library(self) -> list[dict]:
        with self._lock:
            items: list[dict] = []
            try:
                directories = [path for path in self.root.iterdir() if path.is_dir() and not path.name.startswith(".")]
            except OSError:
                return items
            for directory in sorted(directories, key=lambda path: path.name):
                manifest_path = directory / "home.json"
                if not manifest_path.is_file():
                    continue
                try:
                    manifest = HomeManifest.from_dict(json.loads(manifest_path.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError, TypeError, ValueError):
                    continue
                items.append(
                    {
                        "package": manifest.package,
                        "display_name": manifest.display_name,
                        "environment": manifest.environment,
                        "version": manifest.version_name,
                        "variants": [variant.to_dict() for variant in manifest.variants],
                        "has_bundle": (directory / "home.gxrhome").is_file(),
                    }
                )
            return items

    def delete_library(self, package: str) -> dict:
        if not PACKAGE_RE.match(str(package or "")):
            raise HomeImportError("invalid package")
        with self._lock:
            directory = self.root / package
            if not directory.is_dir():
                raise HomeImportNotFound("library item not found")
            try:
                shutil.rmtree(directory)
            except OSError as exc:
                raise HomeImportError(f"could not delete the library item: {exc}") from exc
            if directory.exists():
                raise HomeImportError("could not delete the library item")
            return {"ok": True, "package": package}
