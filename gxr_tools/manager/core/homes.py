"""Galaxy XR home-environment management over root ADB.

The manager only deploys and removes data-only environment APKs here. Building
assets belongs to ``gxr_tools.home_creator``; this module deliberately knows
nothing about GLB/PNG generation.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from urllib.parse import urlencode

from gxr_tools.core.adb import (
    CONNECT_POLL_S,
    CONNECT_WAIT_S,
    AdbClient,
    AdbError,
    RealAdb,
    resolve_serial,
)
from gxr_tools.core.device.root import root_info
from gxr_tools.core.paths import default_reports_dir, ensure_writable_dir, runtime_dir

from ..core.file_paths import validate_name
from ..core.install_files import push_timeout
from .apk import read_apk_metadata

log = logging.getLogger(__name__)

HOME_PACKAGE = "com.samsung.android.app.xr.home"
HOME_ACTIVITY = "com.samsung.android.app.xr.home/.SettingsActivity"
HOME_FORCE_STOP = f"am force-stop {HOME_PACKAGE}"
HOME_START = "am start -a android.intent.action.MAIN -c android.intent.category.HOME"
HOME_PICKER = f"am start -n {HOME_ACTIVITY}"
HOME_DATA_DIR = f"/data/user/0/{HOME_PACKAGE}"
HOME_DE_DIR = f"/data/user_de/0/{HOME_PACKAGE}"
HOME_APK_DIR = f"{HOME_DATA_DIR}/apk"
HOME_THUMB_DIR = f"{HOME_DATA_DIR}/thumbnail"
HOME_PREFS_DIR = f"{HOME_DE_DIR}/shared_prefs"
HOME_ENVIRONMENT_PREFS = "environment.xml"
HOME_PICK_PREFS = "mds_pick_data.xml"
SAMPLE_PACKAGE = "dev.gxr.samples.blackvoid"
FREEZE_TIMESTAMP_MS = 4102444800000  # 2100-01-01; Home treats a future stamp as "do not refresh".
CUSTOM_PREFIXES = ("dev.gxr.samples.", "dev.gxr.homes.")
HOME_PLAN_ACTIONS = ("deploy", "remove", "freeze")
BACKUP_KEEP = 25
THUMB_CACHE_MAX_FILES = 200
THUMB_CACHE_MAX_BYTES = 64 * 1024 * 1024
ACTION_LOG_MAX_BYTES = 1_000_000
ACTION_LOG_KEEP_LINES = 2000
STAGING_KEEP_SECONDS = 24 * 60 * 60
SNAPSHOT_TTL_S = 2.0
HOME_INFO_TTL_S = 5.0
INSTALLED_ENV_TTL_S = 5.0
APK_ASSET_TTL_S = 60.0
APK_ASSET_CACHE_MAX = 128
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
_ERROR_MARKERS = (
    "permission denied",
    "operation not permitted",
    "read-only file system",
    "no such file",
    "not found",
    "failed",
    "error",
)


class HomeOperationError(RuntimeError):
    status = 400


class RootRequired(HomeOperationError):
    status = 403


class HomeNotInstalled(HomeOperationError):
    status = 404


class HomeConflict(HomeOperationError):
    status = 409


class HomeUnavailable(HomeOperationError):
    status = 503


@dataclass
class DeployMetadata:
    package: str
    environment: str
    signature: str
    version_code: int = 1
    thumbnail: str = ""
    display_name: str = ""
    sha256: str = ""
    certificate_sha256: str = ""
    apk_path: str = ""
    thumbnail_path: str = ""
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> DeployMetadata:
        return cls(
            package=str(data.get("package") or ""),
            environment=str(data.get("environment") or ""),
            signature=str(data.get("signature") or ""),
            version_code=int(data.get("versionCode") or 1),
            thumbnail=str(data.get("thumbnail") or ""),
            display_name=str(data.get("displayName") or ""),
            sha256=str(data.get("sha256") or ""),
            certificate_sha256=str(data.get("certificate_sha256") or ""),
            apk_path=str(data.get("apk_path") or ""),
            thumbnail_path=str(data.get("thumbnail_path") or ""),
            extra={key: value for key, value in data.items() if key not in _DEPLOY_METADATA_KEYS},
        )


@dataclass
class TransactionStep:
    label: str
    commands: list[str]

    def to_dict(self) -> dict:
        return {"label": self.label, "commands": self.commands}


@dataclass
class TransactionPlan:
    action: str
    package: str
    environment: str
    steps: list[TransactionStep]
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ok": True,
            "action": self.action,
            "package": self.package,
            "environment": self.environment,
            "steps": [step.to_dict() for step in self.steps],
            "notes": self.notes,
        }


_DEPLOY_METADATA_KEYS = {
    "package",
    "environment",
    "signature",
    "versionCode",
    "thumbnail",
    "displayName",
    "sha256",
    "certificate_sha256",
    "apk_path",
    "thumbnail_path",
}


def _serialized(method):
    """Serialize mutating operations on a HomesService instance."""

    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


def _now_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")


def _append_action_log(log_dir: str, filename: str, entry: dict) -> None:
    try:
        ensure_writable_dir(log_dir)
        path = Path(log_dir) / filename
        record = {"at": datetime.now(UTC).isoformat(), **entry}
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        if path.stat().st_size > ACTION_LOG_MAX_BYTES:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            path.write_text(
                "\n".join(lines[-ACTION_LOG_KEEP_LINES:]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
    except Exception:
        log.warning("could not write home action log", exc_info=True)


def _valid_name(value: str) -> bool:
    try:
        validate_name(value)
        return bool(value)
    except Exception:
        return False


def _json_text(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _install_shell(staging: str, target_tmp: str, remote: str, mode: str, owner: str, context: str) -> str:
    """Build the atomic root install command shared by execution and plans."""
    return (
        f"cp {shlex.quote(staging)} {shlex.quote(target_tmp)} && "
        f"chown {shlex.quote(owner)} {shlex.quote(target_tmp)} && "
        f"chmod {shlex.quote(mode)} {shlex.quote(target_tmp)} && "
        f"chcon {shlex.quote(context)} {shlex.quote(target_tmp)} && "
        f"mv -f {shlex.quote(target_tmp)} {shlex.quote(remote)}"
    )


def _remove_shell(paths: list[str]) -> str:
    return "rm -f " + " ".join(shlex.quote(path) for path in paths)


def _parse_xml(text: str) -> ET.Element:
    return ET.fromstring(text)


def _xml_text(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _find_pref(root: ET.Element, tag: str, name: str) -> ET.Element | None:
    for node in root.findall(tag):
        if node.get("name") == name:
            return node
    return None


def _name_list(root: ET.Element) -> list[dict]:
    out: list[dict] = []
    for node in root.findall("environment"):
        out.append(
            {
                "package": (node.findtext("packageName") or "").strip(),
                "name": (node.findtext("name") or "").strip(),
                "display_name": (node.findtext("displayName") or node.findtext("name") or "").strip(),
                "thumbnail": (node.findtext("thumbnail") or "").strip(),
                "theme_support": (node.findtext("themeSupport") or "false").strip().lower() == "true",
            }
        )
    return out


def _variants_from_descriptor(text: str) -> list[str]:
    try:
        root = _parse_xml(text)
    except ET.ParseError:
        return []
    return [
        (node.findtext("name") or "").strip()
        for node in root.findall("environment")
        if (node.findtext("name") or "").strip()
    ]


class HomesService:
    """Root-managed deployment of Galaxy XR home environments."""

    def __init__(
        self,
        serial: str | None = None,
        reports_dir: str | None = None,
        adb_factory: Callable[..., AdbClient] = RealAdb,
        busy_check: Callable[[], bool] | None = None,
    ) -> None:
        self.serial = serial
        self.reports_dir = reports_dir or str(Path(default_reports_dir()) / "homes")
        self.adb_factory = adb_factory
        self.busy_check = busy_check
        self.sample_dir = Path(__file__).resolve().parents[1] / "samples" / "blackvoid"
        self.backup_dir = Path(runtime_dir()) / "homes" / "backups"
        self.staging_dir = Path(runtime_dir()) / "homes" / "staging" / str(os.getpid())
        self.thumb_cache_dir = Path(runtime_dir()) / "homes" / "thumbs"
        self._lock = threading.Lock()
        self._thumbnail_cache: dict[str, bytes] = {}
        self._snapshot_cache: tuple[float, dict] | None = None
        self._home_info_cache: tuple[float, dict] | None = None
        self._installed_packages_cache: tuple[float, list[str]] | None = None
        self._package_path_cache: dict[str, tuple[float, str]] = {}
        self._apk_asset_cache: dict[tuple[str, str, bool], tuple[float, bytes]] = {}
        self._home_frozen_pids: list[int] = []
        self._prune_staging()
        self._prune_backups()

    # ------------------------------------------------------------------ ADB
    def _adb(self) -> AdbClient:
        return self.adb_factory(
            serial=resolve_serial(
                self.serial,
                wait_seconds=CONNECT_WAIT_S,
                poll_seconds=CONNECT_POLL_S,
            )
        )

    def _shell(self, script: str, timeout: float = 25.0) -> str:
        try:
            return self._adb().shell(script, timeout=timeout)
        except AdbError as exc:
            raise HomeUnavailable(str(exc)) from exc

    def _root(self, script: str, timeout: float = 30.0, *, check: bool = True) -> str:
        marker = f"__GXR_HOME_EXIT_{os.urandom(4).hex()}__"
        wrapped = f"{script}\nprintf '\\n{marker}%s\\n' \"$?\""
        try:
            text = self._adb().shell(f"su -c {shlex.quote(wrapped)}", timeout=timeout)
        except AdbError as exc:
            raise HomeUnavailable(str(exc)) from exc
        lines = (text or "").replace("\r\n", "\n").rstrip("\n").split("\n")
        code: int | None = None
        for index in range(len(lines) - 1, -1, -1):
            if lines[index].startswith(marker):
                try:
                    code = int(lines[index][len(marker) :].strip())
                except ValueError:
                    code = None
                del lines[index]
                break
        text = "\n".join(lines)
        if check and code is not None and code != 0:
            raise HomeUnavailable(text.strip() or f"root command failed: {script}")
        if check and code is None:
            low = text.lower()
            if any(item in low for item in _ERROR_MARKERS):
                raise HomeUnavailable(text.strip() or f"root command failed: {script}")
        return text

    def _exec_bytes(self, argv: list[str], *, root: bool = False, timeout: float = 30.0) -> bytes:
        """Read binary output without ADB's shell LF/CRLF translation.

        ``adb exec-out shell ...`` still introduces CR bytes on this Windows
        host. Running the command directly through ``exec-out`` keeps PNG/APK
        data intact; root commands go through ``exec-out su -c ...``.
        """
        adb = self._adb()
        if root:
            args = ["exec-out", "su", "-c", shlex.join(argv)]
        else:
            args = ["exec-out", *argv]
        proc = None
        try:
            proc = adb.exec_out(args)
            data, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            if proc is not None:
                try:
                    proc.kill()
                except Exception:
                    pass
            raise HomeUnavailable("timed out reading device data") from exc
        except Exception as exc:
            raise HomeUnavailable(f"could not read device data: {exc}") from exc
        if proc.returncode not in (0, None):
            raise HomeUnavailable(f"could not read device data (adb exit {proc.returncode})")
        return data or b""

    def _push(self, local: Path, remote: str) -> None:
        try:
            proc = self._adb().run(["push", str(local), remote], timeout=push_timeout(local.stat().st_size))
        except AdbError as exc:
            raise HomeUnavailable(str(exc)) from exc
        if proc.returncode != 0 or "error" in (proc.stderr or "").lower():
            raise HomeUnavailable((proc.stderr or proc.stdout or "adb push failed").strip())

    def _require_idle(self) -> None:
        if self.busy_check and self.busy_check():
            raise HomeConflict("home changes are blocked while GXR Profiler is recording")

    def _require_root(self) -> dict:
        try:
            info = root_info(self._adb(), active=True)
        except AdbError as exc:
            raise HomeUnavailable(str(exc)) from exc
        if not info.get("active"):
            raise RootRequired("root is required to manage home environments")
        return info

    # ------------------------------------------------------------- filesystem
    def _owner_group(self, path: str) -> tuple[str, str]:
        text = self._root(f"ls -ld -- {shlex.quote(path)}", timeout=10)
        lines = [line for line in text.splitlines() if line.strip() and not line.lower().startswith("ls:")]
        if not lines:
            raise HomeUnavailable(f"could not read ownership for {path}")
        parts = lines[-1].split()
        if len(parts) < 4:
            raise HomeUnavailable(f"could not parse ownership for {path}")
        return parts[2], parts[3]

    def _context(self, path: str) -> str:
        text = self._root(f"ls -Zd -- {shlex.quote(path)}", timeout=10)
        for line in text.splitlines():
            parts = line.split()
            if parts and parts[0].startswith("u:object_r:"):
                return parts[0]
        raise HomeUnavailable(f"could not read SELinux context for {path}")

    def _ensure_apk_dir(self) -> None:
        self._root(f"mkdir -p {shlex.quote(HOME_APK_DIR)}", timeout=15)
        owner, group = self._owner_group(HOME_DATA_DIR)
        context = self._context(HOME_DATA_DIR)
        self._root(
            f"chown {shlex.quote(owner + ':' + group)} {shlex.quote(HOME_APK_DIR)} && "
            f"chmod 700 {shlex.quote(HOME_APK_DIR)} && "
            f"chcon {shlex.quote(context)} {shlex.quote(HOME_APK_DIR)}",
            timeout=15,
        )

    def _install_file(self, local: Path, remote: str, *, mode: str, reference: str) -> None:
        owner, group = self._owner_group(reference)
        context = self._context(reference)
        token = os.urandom(6).hex()
        staging = f"/data/local/tmp/gxr-homes-{token}"
        target_tmp = f"{remote}.gxr-tmp-{token}"
        try:
            self._push(local, staging)
            script = _install_shell(staging, target_tmp, remote, mode, owner + ":" + group, context)
            self._root(script, timeout=30)
        finally:
            for path in (staging, target_tmp):
                try:
                    self._root(f"rm -f {shlex.quote(path)}", timeout=10, check=False)
                except Exception:
                    log.debug("could not remove staging file %s", path, exc_info=True)

    def _read_text(self, path: str) -> str:
        return self._exec_bytes(["cat", path], root=True, timeout=15).decode("utf-8", "replace")

    def _read_bytes(self, path: str) -> bytes:
        return self._exec_bytes(["cat", path], root=True)

    def _write_text_file(self, remote: str, text: str, *, mode: str, reference: str) -> None:
        ensure_writable_dir(str(self.staging_dir))
        fd, raw = tempfile.mkstemp(dir=str(self.staging_dir), prefix="prefs-", suffix=".xml")
        os.close(fd)
        local = Path(raw)
        try:
            local.write_text(text, encoding="utf-8", newline="\n")
            self._install_file(local, remote, mode=mode, reference=reference)
        finally:
            local.unlink(missing_ok=True)

    # -------------------------------------------------------------- retention
    def _prune_staging(self) -> None:
        try:
            entries = list(self.staging_dir.parent.iterdir())
        except OSError:
            return
        cutoff = time.time() - STAGING_KEEP_SECONDS
        for path in entries:
            if path == self.staging_dir or not path.is_dir():
                continue
            try:
                if path.stat().st_mtime < cutoff:
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                log.debug("could not prune staging directory %s", path, exc_info=True)

    def _prune_backups(self) -> None:
        try:
            entries = [(path.stat().st_mtime, path) for path in self.backup_dir.iterdir() if path.is_dir()]
        except OSError:
            return
        entries.sort(reverse=True)
        for _mtime, path in entries[BACKUP_KEEP:]:
            shutil.rmtree(path, ignore_errors=True)

    def _prune_device_backups(self) -> None:
        try:
            self._root(
                "find /data/local/tmp -name 'gxr-homes-backup-*' -mtime +2 -delete",
                timeout=10,
                check=False,
            )
        except Exception:
            log.debug("could not prune device backup copies", exc_info=True)

    def _prune_thumbnail_cache(self) -> None:
        if not self.thumb_cache_dir.exists():
            return
        entries: list[tuple[float, int, Path]] = []
        total = 0
        for path in list(self.thumb_cache_dir.glob("*.png")) + list(self.thumb_cache_dir.glob("*.part")):
            try:
                stat = path.stat()
            except OSError:
                continue
            entries.append((stat.st_mtime, stat.st_size, path))
            total += stat.st_size
        entries.sort()
        keep_count = len(entries)
        for _mtime, size, path in entries:
            if keep_count <= THUMB_CACHE_MAX_FILES and total <= THUMB_CACHE_MAX_BYTES:
                break
            try:
                path.unlink()
            except OSError:
                continue
            total -= size
            keep_count -= 1

    # --------------------------------------------------------------- backups
    def _backup_prefs(self, label: str) -> dict:
        backup = self.backup_dir / f"{label}-{_now_stamp()}"
        ensure_writable_dir(str(backup))
        self._prune_device_backups()
        payload: dict = {"dir": str(backup), "files": {}, "device_copies": {}, "missing": []}
        for name in (HOME_ENVIRONMENT_PREFS, HOME_PICK_PREFS):
            remote = f"{HOME_PREFS_DIR}/{name}"
            if not self._remote_file_exists(remote, strict=True):
                payload["missing"].append(name)
                continue
            text = self._read_text(remote)
            (backup / name).write_text(text, encoding="utf-8", newline="\n")
            payload["files"][name] = text
            device_copy = f"/data/local/tmp/gxr-homes-backup-{_now_stamp()}-{name}"
            self._root(f"cp {shlex.quote(remote)} {shlex.quote(device_copy)}", timeout=10)
            payload["device_copies"][name] = device_copy
        self._prune_backups()
        return payload

    def _restore_prefs(self, backup: dict) -> None:
        for name, text in (backup.get("files") or {}).items():
            self._write_text_file(f"{HOME_PREFS_DIR}/{name}", text, mode="660", reference=HOME_PREFS_DIR)
        for name in backup.get("missing") or []:
            self._root(f"rm -f {shlex.quote(f'{HOME_PREFS_DIR}/{name}')}", timeout=10)

    def _backup_remote_paths(self, backup_dir: Path, items: list[tuple[str, str, str, str]]) -> list[dict]:
        saved: list[dict] = []
        for index, (remote, mode, reference, label) in enumerate(items):
            if not self._remote_file_exists(remote, strict=True):
                continue
            data = self._read_bytes(remote)
            local = backup_dir / f"restore-{index}-{label}"
            local.write_bytes(data)
            saved.append(
                {
                    "remote": remote,
                    "local": str(local),
                    "mode": mode,
                    "reference": reference,
                }
            )
        return saved

    def _restore_remote_paths(self, saved: list[dict]) -> None:
        for item in saved:
            local = Path(str(item.get("local") or ""))
            remote = str(item.get("remote") or "")
            if not remote or not local.exists():
                continue
            self._install_file(
                local,
                remote,
                mode=str(item.get("mode") or "600"),
                reference=str(item.get("reference") or HOME_DATA_DIR),
            )

    # ---------------------------------------------------------------- prefs
    def _read_environment(self, *, strict: bool = False) -> dict:
        remote = f"{HOME_PREFS_DIR}/{HOME_ENVIRONMENT_PREFS}"
        try:
            if strict and not self._remote_file_exists(remote, strict=True):
                return {}
            root = _parse_xml(self._read_text(remote))
            node = _find_pref(root, "string", "current_environment")
            if node is None or not (node.text or "").strip():
                return {}
            value = json.loads(node.text or "{}")
            return value if isinstance(value, dict) else {}
        except Exception as exc:
            if strict:
                raise HomeUnavailable(f"could not read Home's current environment: {exc}") from exc
            return {}

    def _read_pick_state(self, *, strict: bool = False) -> dict:
        remote = f"{HOME_PREFS_DIR}/{HOME_PICK_PREFS}"
        if not self._remote_file_exists(remote, strict=strict):
            return {"entries": [], "last_update_time": 0, "root": ET.Element("map")}
        try:
            root = _parse_xml(self._read_text(remote))
        except Exception as exc:
            if strict:
                raise HomeUnavailable(f"could not parse Home's environment preferences: {exc}") from exc
            return {"entries": [], "last_update_time": 0, "root": None}
        entries: list[dict] = []
        node = _find_pref(root, "string", "server_data")
        if node is not None and (node.text or "").strip():
            try:
                parsed = json.loads(node.text or "[]")
            except json.JSONDecodeError as exc:
                if strict:
                    raise HomeUnavailable(f"could not parse Home's server_data: {exc}") from exc
                parsed = None
            if isinstance(parsed, list):
                entries = [item for item in parsed if isinstance(item, dict)]
            elif parsed is not None and strict:
                raise HomeUnavailable("Home's server_data is not a JSON list")
        time_node = _find_pref(root, "long", "last_update_time")
        try:
            last_update = int(time_node.get("value") or 0) if time_node is not None else 0
        except ValueError:
            last_update = 0
        return {"entries": entries, "last_update_time": last_update, "root": root}

    def _write_pick_state(self, root: ET.Element, entries: list[dict], last_update: int) -> None:
        data_node = _find_pref(root, "string", "server_data")
        if data_node is None:
            data_node = ET.SubElement(root, "string", {"name": "server_data"})
        data_node.text = _json_text(entries)
        time_node = _find_pref(root, "long", "last_update_time")
        if time_node is None:
            time_node = ET.SubElement(root, "long", {"name": "last_update_time"})
        time_node.set("value", str(int(last_update)))
        self._write_text_file(
            f"{HOME_PREFS_DIR}/{HOME_PICK_PREFS}", _xml_text(root).decode("utf-8"), mode="660", reference=HOME_PREFS_DIR
        )

    def _write_signature_pref(self, package: str, signature: str) -> None:
        text = (
            "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n"
            "<map>\n"
            f'    <string name="download_apk_signature">{signature}</string>\n'
            "</map>\n"
        )
        self._write_text_file(f"{HOME_PREFS_DIR}/{package}.xml", text, mode="660", reference=HOME_PREFS_DIR)

    # ---------------------------------------------------------------- process
    def _home_pids(self) -> list[int]:
        out = self._shell(f"pidof {HOME_PACKAGE}", timeout=10)
        return [int(part) for part in out.split() if part.isdigit()]

    def _home_running(self) -> bool:
        return bool(self._home_pids())

    def _process_state(self, pid: int) -> str:
        text = self._read_text(f"/proc/{pid}/stat")
        end = text.rfind(")")
        if end < 0:
            return ""
        parts = text[end + 1 :].split()
        return parts[0] if parts else ""

    def _freeze_pids(self, pids: list[int]) -> None:
        if not pids:
            return
        # Track every process we signal, so a later failure still lets
        # _start_home SIGKILL the frozen instance instead of leaving Home stuck.
        self._home_frozen_pids = sorted(set(self._home_frozen_pids) | set(pids))
        self._root("kill -STOP " + " ".join(str(pid) for pid in pids), timeout=10, check=False)
        for _ in range(10):
            states = [state for state in (self._process_state(pid) for pid in pids) if state]
            if not states or all(state.startswith(("T", "t")) for state in states):
                return
            time.sleep(0.1)
        raise HomeConflict("could not freeze Home; refusing to write preferences while it is running")

    def _stop_home(self) -> None:
        """Stop Home, or freeze it when the persistent home service restarts.

        ``am force-stop`` is not always enough for the system home package: its
        KeepAliveService can be rebound by SystemUI. Freezing the process with
        SIGSTOP prevents SharedPreferences from being written until the update
        is complete; ``_start_home`` then kills the frozen instance and starts
        a fresh one.
        """
        self._home_frozen_pids = []
        self._root(HOME_FORCE_STOP, timeout=20, check=False)
        frozen: set[int] = set()
        for _ in range(20):
            pids = self._home_pids()
            if not pids:
                self._home_frozen_pids = sorted(frozen)
                return
            self._freeze_pids(pids)
            frozen.update(pids)
            time.sleep(0.2)
            current = set(self._home_pids())
            if not current or current <= frozen:
                self._home_frozen_pids = sorted(frozen)
                return
        raise HomeConflict("Home did not stop; refusing to write preferences while it is running")

    def _start_home(self) -> None:
        if self._home_frozen_pids:
            pids = self._home_pids()
            if pids:
                self._root("kill -9 " + " ".join(str(pid) for pid in pids), timeout=10, check=False)
                for _ in range(20):
                    if not self._home_pids():
                        break
                    time.sleep(0.1)
                else:
                    raise HomeUnavailable("Home did not stop after SIGKILL; restart it from the headset")
            self._home_frozen_pids = []
        out = self._shell(HOME_START, timeout=20)
        low = out.lower()
        if "error" in low or "exception" in low:
            raise HomeUnavailable(out.strip() or "could not start Home")
        for _ in range(40):
            if self._home_running():
                return
            time.sleep(0.25)
        raise HomeUnavailable("Home did not start after the preference update")

    def _open_picker(self) -> dict:
        out = self._shell(HOME_PICKER, timeout=20)
        low = out.lower()
        if "error" in low or "exception" in low:
            out = self._root(HOME_PICKER, timeout=20)
            low = out.lower()
        if "error" in low or "exception" in low:
            raise HomeUnavailable(out.strip() or "could not open the environment picker")
        return {"ok": True, "output": out.strip()}

    # -------------------------------------------------------------- metadata
    def _home_info(self) -> dict:
        now = time.monotonic()
        if self._home_info_cache and now - self._home_info_cache[0] < HOME_INFO_TTL_S:
            return copy.deepcopy(self._home_info_cache[1])
        path_text = self._shell(f"pm path {HOME_PACKAGE}", timeout=10)
        apk_path = ""
        for line in path_text.splitlines():
            if line.strip().startswith("package:"):
                apk_path = line.strip()[8:]
                break
        if not apk_path:
            result = {"installed": False, "apk_path": "", "version_name": "", "version_code": None}
            self._home_info_cache = (time.monotonic(), result)
            return result
        dump = self._shell(f"dumpsys package {HOME_PACKAGE}", timeout=20)
        version_name = ""
        version_code = None
        for line in dump.splitlines():
            text = line.strip()
            if text.startswith("versionName="):
                version_name = text.split("=", 1)[1].strip()
            elif text.startswith("versionCode="):
                try:
                    version_code = int(text.split("=", 1)[1].split()[0])
                except (ValueError, IndexError):
                    pass
        result = {
            "installed": True,
            "apk_path": apk_path,
            "version_name": version_name,
            "version_code": version_code,
        }
        self._home_info_cache = (time.monotonic(), result)
        return result

    def _package_installed(self, package: str) -> bool:
        text = self._shell(f"pm path {shlex.quote(package)}", timeout=10)
        return any(line.strip().startswith("package:") for line in text.splitlines())

    def _remote_file_exists(self, path: str, *, strict: bool = False) -> bool:
        # ``|| true`` keeps a missing file from looking like a failed root
        # command; transport/root failures can still be tolerated by callers
        # doing a best-effort scan.
        try:
            text = self._root(f"test -f {shlex.quote(path)} && echo yes || true", timeout=10)
        except Exception:
            if strict:
                raise
            return False
        return text.strip() == "yes"

    def _package_apk_path(self, package: str) -> str:
        now = time.monotonic()
        cached = self._package_path_cache.get(package)
        if cached and now - cached[0] < APK_ASSET_TTL_S:
            return cached[1]
        text = self._shell(f"pm path {shlex.quote(package)}", timeout=10)
        result = ""
        for line in text.splitlines():
            if line.strip().startswith("package:"):
                result = line.strip()[8:]
                break
        self._package_path_cache[package] = (time.monotonic(), result)
        return result

    def _read_apk_asset(self, apk_path: str, asset: str, *, root: bool = False) -> str:
        return self._read_apk_asset_bytes(apk_path, asset, root=root, timeout=20).decode("utf-8", "replace")

    def _read_apk_asset_bytes(self, apk_path: str, asset: str, *, root: bool = False, timeout: float = 30.0) -> bytes:
        key = (apk_path, asset, root)
        now = time.monotonic()
        cached = self._apk_asset_cache.get(key)
        if cached and now - cached[0] < APK_ASSET_TTL_S:
            return cached[1]
        data = self._exec_bytes(["unzip", "-p", apk_path, asset], root=root, timeout=timeout)
        if len(self._apk_asset_cache) >= APK_ASSET_CACHE_MAX:
            self._apk_asset_cache.clear()
        self._apk_asset_cache[key] = (time.monotonic(), data)
        return data

    def _installed_env_packages(self) -> list[str]:
        now = time.monotonic()
        if self._installed_packages_cache and now - self._installed_packages_cache[0] < INSTALLED_ENV_TTL_S:
            return list(self._installed_packages_cache[1])
        text = self._shell("pm list packages -f", timeout=20)
        packages: list[str] = []
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("package:"):
                continue
            _, _, package = line.partition("=")
            package = package.strip()
            if package.startswith("com.google.environments."):
                packages.append(package)
        result = sorted(set(packages))
        self._installed_packages_cache = (time.monotonic(), result)
        return result

    def _sample_metadata(self) -> dict:
        meta_path = self.sample_dir / "blackvoid.json"
        if not meta_path.exists():
            raise HomeNotInstalled("bundled Black Void sample metadata is missing")
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HomeNotInstalled(f"bundled Black Void sample metadata is invalid: {exc}") from exc
        if not isinstance(data, dict):
            raise HomeNotInstalled("bundled Black Void sample metadata is invalid")
        package = str(data.get("package") or "")
        environment = str(data.get("environment") or "")
        if not _PACKAGE_RE.match(package):
            raise HomeNotInstalled("bundled Black Void sample package is invalid")
        try:
            validate_name(environment)
            validate_name(str(data.get("thumbnail") or "blackvoid.png"))
        except Exception as exc:
            raise HomeNotInstalled("bundled Black Void sample environment is invalid") from exc
        return data

    def _verify_sample(self, meta: dict) -> Path:
        apk = self.sample_dir / str(meta.get("apk") or "blackvoid.apk")
        if not apk.exists():
            raise HomeNotInstalled("bundled Black Void sample APK is missing")
        data = apk.read_bytes()
        if hashlib.sha256(data).hexdigest() != meta.get("sha256"):
            raise HomeNotInstalled("bundled Black Void sample APK does not match its metadata")
        parsed = read_apk_metadata(apk)
        if parsed.get("error") or parsed.get("package") != meta.get("package"):
            raise HomeNotInstalled("bundled Black Void sample package metadata is invalid")
        if parsed.get("version_code") != int(meta.get("versionCode") or 0):
            raise HomeNotInstalled("bundled Black Void sample version does not match its metadata")
        try:
            from gxr_tools.home_creator.signing import apk_signature_metadata

            sig = apk_signature_metadata(apk)
        except Exception as exc:
            raise HomeNotInstalled(f"could not verify the sample signature: {exc}") from exc
        if sig.get("signature") != meta.get("signature"):
            raise HomeNotInstalled("bundled Black Void sample signature does not match its metadata")
        return apk

    # -------------------------------------------------------------- listing
    def _thumbnail_url(self, **params: str) -> str:
        return "/api/homes/thumbnail?" + urlencode({key: value for key, value in params.items() if value})

    def _file_identity(self, path: str, *, root: bool = False) -> str:
        try:
            text = (
                self._root(f"stat -c %s-%Y -- {shlex.quote(path)}", timeout=10)
                if root
                else self._shell(f"stat -c %s-%Y -- {shlex.quote(path)}", timeout=10)
            )
            text = text.strip()
            if not text or any(marker in text.lower() for marker in _ERROR_MARKERS):
                return ""
            return text.splitlines()[0].strip()
        except Exception:
            return ""

    def thumbnail_cache_info(self) -> dict:
        if not self.thumb_cache_dir.exists():
            return {"files": 0, "bytes": 0}
        files = [path for path in self.thumb_cache_dir.glob("*.png") if path.is_file()]
        total = 0
        for path in files:
            try:
                total += path.stat().st_size
            except OSError:
                pass
        return {"files": len(files), "bytes": total}

    @_serialized
    def clear_thumbnail_cache(self) -> dict:
        self._invalidate_snapshot()
        info = self.thumbnail_cache_info()
        removed = 0
        if self.thumb_cache_dir.exists():
            for path in list(self.thumb_cache_dir.glob("*.png")) + list(self.thumb_cache_dir.glob("*.part")):
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    log.debug("could not remove thumbnail cache file %s", path, exc_info=True)
        self._thumbnail_cache.clear()
        return {"ok": True, "removed": removed, **info}

    def _environment_rows(self, home: dict, current: dict, pick: dict) -> list[dict]:
        rows: list[dict] = []
        seen: set[tuple[str, str]] = set()
        installed = set(self._installed_env_packages())
        sample_meta = None
        try:
            sample_meta = self._sample_metadata()
        except HomeOperationError:
            pass

        def add(row: dict) -> None:
            key = (row["package"], row["name"])
            if key in seen:
                return
            seen.add(key)
            same_package = current.get("packageName") == row["package"]
            if row.get("source") == "store":
                # Store entries are keyed by display product name, while Home
                # stores the internal folder name (for example "In the clouds"
                # vs "interior"). Package identity is the reliable match.
                row["applied"] = bool(same_package)
            else:
                row["applied"] = bool(same_package and current.get("envName") == row["name"])
            rows.append(row)

        if home.get("installed"):
            home_identity = self._file_identity(home["apk_path"]) or str(home.get("version_name") or "")
            try:
                catalogue = self._read_apk_asset(home["apk_path"], "assets/environment_list.xml")
                for item in _name_list(_parse_xml(catalogue)):
                    if item["package"] != HOME_PACKAGE:
                        continue
                    if not _valid_name(item["name"]) or not _valid_name(item["thumbnail"]):
                        continue
                    add(
                        {
                            "package": item["package"],
                            "name": item["name"],
                            "display_name": item["display_name"],
                            "thumbnail": item["thumbnail"],
                            "source": "builtin",
                            "source_label": "Built in",
                            "thumbnail_url": self._thumbnail_url(
                                source="builtin",
                                environment=item["name"],
                                thumbnail=item["thumbnail"],
                                v=home_identity,
                            ),
                            "variants": [],
                            "installed": True,
                            "deployed": True,
                            "removable": False,
                        }
                    )
            except Exception:
                log.debug("could not read Home environment catalogue", exc_info=True)

        for package in sorted(installed):
            if package == SAMPLE_PACKAGE:
                continue
            apk_path = self._package_apk_path(package)
            if not apk_path:
                continue
            apk_identity = self._file_identity(apk_path)
            try:
                catalogue = self._read_apk_asset(apk_path, "assets/environment_list.xml")
                items = _name_list(_parse_xml(catalogue))
            except Exception:
                continue
            for item in items:
                if not _PACKAGE_RE.fullmatch(item["package"] or package):
                    continue
                if not _valid_name(item["name"]) or not _valid_name(item["thumbnail"]):
                    continue
                variants: list[str] = []
                try:
                    descriptor = self._read_apk_asset(
                        apk_path, f"assets/resources/{item['name']}/environment_information_jxr.xml"
                    )
                    variants = _variants_from_descriptor(descriptor)
                except Exception:
                    pass
                add(
                    {
                        "package": item["package"] or package,
                        "name": item["name"],
                        "display_name": item["display_name"],
                        "thumbnail": item["thumbnail"],
                        "source": "installed",
                        "source_label": "Installed",
                        "thumbnail_url": self._thumbnail_url(
                            source="installed",
                            package=package,
                            environment=item["name"],
                            thumbnail=item["thumbnail"],
                            v=apk_identity,
                        ),
                        "variants": variants,
                        "installed": True,
                        "deployed": True,
                        "removable": False,
                    }
                )

        for entry in pick.get("entries") or []:
            package = str(entry.get("packageName") or "")
            product = str(entry.get("productName") or "")
            if not package or not product:
                continue
            if not _PACKAGE_RE.fullmatch(package) or not _valid_name(product):
                continue
            entry_thumb = str(entry.get("thumbnail") or "")
            if entry_thumb and not _valid_name(entry_thumb):
                continue
            is_custom = package.startswith(CUSTOM_PREFIXES)
            display = product
            if sample_meta and package == sample_meta.get("package"):
                display = str(sample_meta.get("displayName") or display)
            custom_meta: dict = {}
            if is_custom:
                try:
                    catalogue = self._read_apk_asset(
                        f"{HOME_APK_DIR}/{package}.apk",
                        "assets/environment_list.xml",
                        root=True,
                    )
                    for item in _name_list(_parse_xml(catalogue)):
                        if item["package"] == package:
                            custom_meta = item
                            break
                except Exception:
                    custom_meta = {}
                if custom_meta.get("display_name"):
                    display = str(custom_meta["display_name"])
                if custom_meta.get("thumbnail") and _valid_name(str(custom_meta["thumbnail"])):
                    entry_thumb = str(custom_meta["thumbnail"])
            downloaded = self._remote_file_exists(f"{HOME_APK_DIR}/{package}.apk")
            source_label = "Custom" if is_custom else ("Downloaded" if downloaded else "Store")
            if sample_meta and package == sample_meta.get("package"):
                cache_version = str(sample_meta.get("sha256") or sample_meta.get("versionCode") or "")
            elif is_custom:
                cache_version = self._file_identity(f"{HOME_APK_DIR}/{package}.apk", root=True) or str(
                    entry.get("versionCode") or ""
                )
            else:
                cache_version = str(entry.get("versionCode") or "")
            add(
                {
                    "package": package,
                    "name": product,
                    "display_name": display,
                    "thumbnail": entry_thumb,
                    "source": "custom" if is_custom else "store",
                    "source_label": source_label,
                    "thumbnail_url": self._thumbnail_url(
                        source="custom" if is_custom else "store",
                        package=package,
                        environment=product,
                        thumbnail=entry_thumb,
                        v=cache_version,
                    ),
                    "variants": [],
                    "installed": package in installed,
                    "deployed": downloaded,
                    "downloaded": downloaded,
                    "removable": package.startswith(CUSTOM_PREFIXES),
                }
            )
        return rows

    # --------------------------------------------------------------- public
    def _invalidate_snapshot(self) -> None:
        self._snapshot_cache = None
        self._home_info_cache = None
        self._installed_packages_cache = None
        self._package_path_cache.clear()
        self._apk_asset_cache.clear()

    @_serialized
    def snapshot(self) -> dict:
        now = time.monotonic()
        if self._snapshot_cache and now - self._snapshot_cache[0] < SNAPSHOT_TTL_S:
            return copy.deepcopy(self._snapshot_cache[1])
        home = self._home_info()
        root = {}
        try:
            root = root_info(self._adb(), active=True)
        except Exception:
            root = {"active": False}
        current: dict = {}
        pick: dict = {"entries": [], "last_update_time": 0}
        warnings: list[str] = []
        if home.get("installed") and root.get("active"):
            current = self._read_environment()
            pick = self._read_pick_state()
        elif not home.get("installed"):
            warnings.append("Samsung Home (com.samsung.android.app.xr.home) was not found.")
        if home.get("installed") and not root.get("active"):
            warnings.append("Root is required to list and deploy downloaded home environments.")
        if pick.get("last_update_time", 0) < FREEZE_TIMESTAMP_MS and any(
            str(item.get("packageName") or "").startswith(CUSTOM_PREFIXES) for item in pick.get("entries") or []
        ):
            warnings.append("The store-refresh freeze is off; a Home refresh may remove custom entries.")
        sample_meta = None
        try:
            sample_meta = self._sample_metadata()
        except HomeOperationError:
            pass
        sample_deployed = any(
            str(item.get("packageName") or "") == SAMPLE_PACKAGE for item in pick.get("entries") or []
        )
        if sample_deployed:
            sample_deployed = self._remote_file_exists(
                f"{HOME_APK_DIR}/{SAMPLE_PACKAGE}.apk"
            ) and self._remote_file_exists(f"{HOME_PREFS_DIR}/{SAMPLE_PACKAGE}.xml")
        compatibility = (sample_meta or {}).get("compatibility") or {}
        tested_home = str(compatibility.get("testedHomeVersion") or compatibility.get("tested_home_version") or "")
        current_home = str(home.get("version_name") or "")
        if tested_home and current_home and tested_home != current_home:
            warnings.append(
                f"Black Void was validated against Home {tested_home}; this headset reports {current_home}."
            )
        result = {
            "home": home,
            "root": root,
            "current": current,
            "freeze": bool(pick.get("last_update_time", 0) >= FREEZE_TIMESTAMP_MS),
            "last_update_time": pick.get("last_update_time", 0),
            "server_entries": pick.get("entries") or [],
            "environments": self._environment_rows(home, current, pick) if home.get("installed") else [],
            "sample": (sample_meta or {}) | {"deployed": sample_deployed},
            "thumbnail_cache": self.thumbnail_cache_info(),
            "warnings": warnings,
            "refreshed_at": datetime.now(UTC).isoformat(),
        }
        self._snapshot_cache = (time.monotonic(), result)
        return result

    @_serialized
    def deploy_sample(self, *, confirm: bool = False, freeze: bool = True, open_picker: bool = True) -> dict:
        self._require_idle()
        if not confirm:
            raise HomeConflict("deployment requires confirmation")
        if not self._require_root().get("active"):
            raise RootRequired("root is required to deploy the sample")
        home = self._home_info()
        if not home.get("installed"):
            raise HomeNotInstalled("Samsung Home is not installed")
        raw_meta = self._sample_metadata()
        apk = self._verify_sample(raw_meta)
        meta = DeployMetadata.from_dict(raw_meta)
        if not _PACKAGE_RE.match(meta.package):
            raise HomeConflict("sample package name is invalid")
        validate_name(meta.environment)
        if self._package_installed(meta.package):
            raise HomeConflict(f"{meta.package} is installed; remove it before deploying the downloadable sample")
        return self._deploy_artifact(
            apk=apk,
            meta=meta,
            freeze=freeze,
            open_picker=open_picker,
            action="deploy_sample",
            label="Black Void",
            thumbnail_local=self.sample_dir / "thumbnail.png",
        )

    @_serialized
    def deploy_built(
        self,
        *,
        apk_path: str,
        meta: dict | DeployMetadata,
        confirm: bool = False,
        freeze: bool = True,
        open_picker: bool = True,
    ) -> dict:
        """Deploy an APK built by the 360/3D creator."""
        self._require_idle()
        if not confirm:
            raise HomeConflict("deployment requires confirmation")
        if not self._require_root().get("active"):
            raise RootRequired("root is required to deploy a home")
        home = self._home_info()
        if not home.get("installed"):
            raise HomeNotInstalled("Samsung Home is not installed")
        deploy = meta if isinstance(meta, DeployMetadata) else DeployMetadata.from_dict(meta)
        thumbnail = deploy.thumbnail or f"{deploy.environment}.png"
        if not _PACKAGE_RE.fullmatch(deploy.package) or not deploy.package.startswith(CUSTOM_PREFIXES):
            raise HomeConflict("the built home has an invalid package")
        if not _valid_name(deploy.environment) or not _valid_name(thumbnail):
            raise HomeConflict("the built home has an invalid environment or thumbnail")
        if self._package_installed(deploy.package):
            raise HomeConflict(f"{deploy.package} is installed; remove it before deploying the downloadable home")
        apk = Path(apk_path)
        if not apk.is_file():
            raise HomeNotInstalled("the built home APK is missing")
        if hashlib.sha256(apk.read_bytes()).hexdigest() != deploy.sha256:
            raise HomeConflict("the built home APK does not match its metadata")
        parsed = read_apk_metadata(apk)
        if parsed.get("error") or parsed.get("package") != deploy.package:
            raise HomeConflict("the built home APK is invalid")
        try:
            from gxr_tools.home_creator.signing import apk_signature_metadata

            signature = apk_signature_metadata(apk)
        except Exception as exc:
            raise HomeConflict(f"could not verify the built home signature: {exc}") from exc
        if signature.get("signature") != deploy.signature:
            raise HomeConflict("the built home signature does not match its metadata")
        thumbnail_path = deploy.thumbnail_path
        return self._deploy_artifact(
            apk=apk,
            meta=deploy,
            freeze=freeze,
            open_picker=open_picker,
            action="deploy_home",
            label=deploy.display_name or deploy.environment,
            thumbnail_local=Path(thumbnail_path) if thumbnail_path else None,
        )

    def _deploy_artifact(
        self,
        *,
        apk: Path,
        meta: DeployMetadata,
        freeze: bool,
        open_picker: bool,
        action: str,
        label: str,
        thumbnail_local: Path | None,
    ) -> dict:
        self._invalidate_snapshot()
        package = meta.package
        environment = meta.environment
        thumbnail = meta.thumbnail or f"{environment}.png"
        current = self._read_environment(strict=True)
        if current.get("packageName") == package:
            raise HomeConflict(f"switch to another environment in the headset picker before updating {label}")
        backup: dict = {}
        created: list[str] = []
        started = False
        stop_attempted = False
        steps: list[str] = []
        try:
            backup = self._backup_prefs(f"deploy-{environment}")
            steps.append(f"backed up preferences to {backup['dir']}")
            remote_apk = f"{HOME_APK_DIR}/{package}.apk"
            signature_remote = f"{HOME_PREFS_DIR}/{package}.xml"
            remote_thumb = f"{HOME_THUMB_DIR}/{thumbnail}"
            custom_files = [
                (remote_apk, "600", HOME_DATA_DIR, "apk"),
                (signature_remote, "660", HOME_PREFS_DIR, "prefs"),
            ]
            if thumbnail_local is not None and thumbnail_local.exists():
                custom_files.append((remote_thumb, "600", HOME_DATA_DIR, "thumbnail"))
            saved_custom = self._backup_remote_paths(Path(str(backup["dir"])), custom_files)
            backup["custom_files"] = saved_custom
            saved_remotes = {str(item["remote"]) for item in saved_custom}

            def track(remote: str) -> None:
                if remote not in saved_remotes:
                    created.append(remote)

            stop_attempted = True
            self._stop_home()
            steps.append("stopped Home")
            self._ensure_apk_dir()
            track(remote_apk)
            self._install_file(apk, remote_apk, mode="600", reference=HOME_DATA_DIR)
            steps.append(f"installed {remote_apk}")
            track(signature_remote)
            self._write_signature_pref(package, meta.signature)
            steps.append("wrote signature preference")

            if thumbnail_local is not None and thumbnail_local.exists():
                track(remote_thumb)
                self._install_file(thumbnail_local, remote_thumb, mode="600", reference=HOME_DATA_DIR)
                steps.append("installed fallback thumbnail")

            pick = self._read_pick_state(strict=True)
            root = pick.get("root")
            if root is None:
                raise HomeUnavailable("could not parse Home's environment preferences")
            entries = [item for item in pick.get("entries") or [] if item.get("packageName") != package]
            entries.append(
                {
                    "packageName": package,
                    "productName": environment,
                    "thumbnail": thumbnail,
                    "versionCode": meta.version_code,
                }
            )
            last_update = FREEZE_TIMESTAMP_MS if freeze else 0
            self._write_pick_state(root, entries, last_update)
            steps.append("merged server_data and updated the freeze setting")

            self._start_home()
            started = True
            steps.append("started Home")
            if open_picker:
                self._open_picker()
                steps.append("opened the environment picker")
            self._thumbnail_cache.clear()
            result = {
                "ok": True,
                "package": package,
                "environment": environment,
                "display_name": meta.display_name or label,
                "steps": steps,
                "backup": backup["dir"],
                "picker_opened": open_picker,
            }
            _append_action_log(self.reports_dir, "home-actions.jsonl", {"ok": True, "action": action, **result})
            return result
        except Exception as exc:
            rollback_errors: list[str] = []
            if started:
                try:
                    self._stop_home()
                    started = False
                except Exception as stop_exc:
                    rollback_errors.append(f"stop Home for rollback: {stop_exc}")
            try:
                if backup:
                    self._restore_prefs(backup)
            except Exception as restore_exc:
                rollback_errors.append(f"restore prefs: {restore_exc}")
            try:
                if backup:
                    self._restore_remote_paths(backup.get("custom_files") or [])
            except Exception as restore_exc:
                rollback_errors.append(f"restore files: {restore_exc}")
            for remote in created:
                try:
                    self._root(f"rm -f {shlex.quote(remote)}", timeout=10)
                except Exception as remove_exc:
                    rollback_errors.append(f"remove {remote}: {remove_exc}")
            try:
                if stop_attempted or self._home_frozen_pids:
                    self._start_home()
            except Exception as start_exc:
                rollback_errors.append(f"start Home: {start_exc}")
            _append_action_log(
                self.reports_dir,
                "home-actions.jsonl",
                {"ok": False, "action": action, "error": str(exc), "rollback_errors": rollback_errors},
            )
            detail = str(exc)
            if rollback_errors:
                detail += "; rollback issues: " + "; ".join(rollback_errors)
            if isinstance(exc, HomeOperationError):
                raise type(exc)(detail) from exc
            raise HomeUnavailable(detail) from exc

    @_serialized
    def remove_sample(self, *, confirm: bool = False) -> dict:
        meta = self._sample_metadata()
        return self._remove_package(
            package=str(meta["package"]),
            thumbnail=str(meta.get("thumbnail") or "blackvoid.png"),
            confirm=confirm,
            action="remove_sample",
            label="Black Void",
        )

    @_serialized
    def remove_environment(self, *, package: str, confirm: bool = False) -> dict:
        package = str(package or "").strip()
        if not _PACKAGE_RE.fullmatch(package) or not package.startswith(CUSTOM_PREFIXES):
            raise HomeConflict("not a managed custom home")
        return self._remove_package(
            package=package,
            thumbnail=None,
            confirm=confirm,
            action="remove_home",
            label=package.rsplit(".", 1)[-1],
        )

    def _remove_package(
        self,
        *,
        package: str,
        thumbnail: str | None,
        confirm: bool,
        action: str,
        label: str,
    ) -> dict:
        self._invalidate_snapshot()
        self._require_idle()
        if not confirm:
            raise HomeConflict("removal requires confirmation")
        self._require_root()
        current = self._read_environment(strict=True)
        if current.get("packageName") == package:
            raise HomeConflict(f"switch to another environment in the headset picker before removing {label}")
        backup: dict = {}
        stop_attempted = False
        try:
            backup = self._backup_prefs(f"remove-{package.rsplit('.', 1)[-1]}")
            stop_attempted = True
            self._stop_home()
            pick = self._read_pick_state(strict=True)
            if thumbnail is None:
                for entry in pick.get("entries") or []:
                    if str(entry.get("packageName") or "") == package:
                        thumbnail = str(entry.get("thumbnail") or "")
                        break
            if thumbnail and not _valid_name(thumbnail):
                raise HomeConflict("the custom home has an invalid thumbnail")
            custom_files = [
                (f"{HOME_APK_DIR}/{package}.apk", "600", HOME_DATA_DIR, "apk"),
                (f"{HOME_PREFS_DIR}/{package}.xml", "660", HOME_PREFS_DIR, "prefs"),
            ]
            if thumbnail:
                custom_files.append((f"{HOME_THUMB_DIR}/{thumbnail}", "600", HOME_DATA_DIR, "thumbnail"))
            backup["custom_files"] = self._backup_remote_paths(Path(str(backup["dir"])), custom_files)
            root = pick.get("root")
            if root is None:
                raise HomeUnavailable("could not parse Home's environment preferences")
            entries = [item for item in pick.get("entries") or [] if item.get("packageName") != package]
            self._write_pick_state(root, entries, int(pick.get("last_update_time") or 0))
            self._root(_remove_shell([remote for remote, _mode, _reference, _label in custom_files]), timeout=10)
            self._start_home()
            self._thumbnail_cache.clear()
            result = {"ok": True, "package": package, "backup": backup["dir"]}
            _append_action_log(self.reports_dir, "home-actions.jsonl", {"ok": True, "action": action, **result})
            return result
        except Exception as exc:
            rollback_errors: list[str] = []
            try:
                if backup:
                    self._restore_prefs(backup)
            except Exception as restore_exc:
                rollback_errors.append(f"restore prefs: {restore_exc}")
            if backup:
                try:
                    self._restore_remote_paths(backup.get("custom_files") or [])
                except Exception as restore_exc:
                    rollback_errors.append(f"restore files: {restore_exc}")
            try:
                if stop_attempted or self._home_frozen_pids:
                    self._start_home()
            except Exception as start_exc:
                rollback_errors.append(f"start Home: {start_exc}")
            detail = str(exc)
            if rollback_errors:
                detail += "; rollback issues: " + "; ".join(rollback_errors)
            _append_action_log(
                self.reports_dir,
                "home-actions.jsonl",
                {"ok": False, "action": action, "error": detail, "rollback_errors": rollback_errors},
            )
            if isinstance(exc, HomeOperationError):
                raise type(exc)(detail) from exc
            raise HomeUnavailable(detail) from exc

    @_serialized
    def set_freeze(self, *, enabled: bool, confirm: bool = False) -> dict:
        self._invalidate_snapshot()
        self._require_idle()
        if not confirm:
            raise HomeConflict("changing the store-refresh freeze requires confirmation")
        self._require_root()
        backup: dict = {}
        stop_attempted = False
        try:
            backup = self._backup_prefs("freeze-home")
            stop_attempted = True
            self._stop_home()
            pick = self._read_pick_state(strict=True)
            root = pick.get("root")
            if root is None:
                raise HomeUnavailable("could not parse Home's environment preferences")
            last_update = FREEZE_TIMESTAMP_MS if enabled else 0
            self._write_pick_state(root, pick.get("entries") or [], last_update)
            self._start_home()
            result = {"ok": True, "enabled": enabled, "backup": backup["dir"]}
            _append_action_log(self.reports_dir, "home-actions.jsonl", {"ok": True, "action": "set_freeze", **result})
            return result
        except Exception as exc:
            rollback_errors: list[str] = []
            try:
                if backup:
                    self._restore_prefs(backup)
            except Exception as restore_exc:
                rollback_errors.append(f"restore prefs: {restore_exc}")
            try:
                if stop_attempted or self._home_frozen_pids:
                    self._start_home()
            except Exception as start_exc:
                rollback_errors.append(f"start Home: {start_exc}")
            if rollback_errors:
                log.debug("freeze rollback issues: %s", "; ".join(rollback_errors))
            detail = str(exc)
            if rollback_errors:
                detail += "; rollback issues: " + "; ".join(rollback_errors)
            _append_action_log(
                self.reports_dir,
                "home-actions.jsonl",
                {"ok": False, "action": "set_freeze", "error": detail, "rollback_errors": rollback_errors},
            )
            if isinstance(exc, HomeOperationError):
                raise type(exc)(detail) from exc
            raise HomeUnavailable(detail) from exc

    @_serialized
    def open_picker(self) -> dict:
        self._require_idle()
        return self._open_picker()

    # ------------------------------------------------------------------ plans
    def plan(
        self,
        action: str,
        *,
        freeze: bool = True,
        package: str = "",
        environment: str = "",
        thumbnail: str = "",
    ) -> dict:
        """Return the ADB/root commands a change will run.

        The preview is read-only and never touches the device. Values that are
        only known at execution time (temporary names, file owners, SELinux
        contexts and local staging paths) are rendered as placeholders.
        """
        action = str(action or "").strip()
        if action not in HOME_PLAN_ACTIONS:
            raise HomeConflict("unknown home action")
        is_sample = not (package or environment)
        if is_sample:
            meta = self._sample_metadata()
            package = str(meta["package"])
            environment = str(meta["environment"])
            thumbnail = str(meta.get("thumbnail") or "blackvoid.png")
        else:
            package = str(package or "").strip()
            environment = str(environment or "").strip()
            thumbnail = str(thumbnail or f"{environment}.png").strip()
        if not _PACKAGE_RE.fullmatch(package):
            raise HomeConflict("invalid package name")
        if not is_sample and not package.startswith(CUSTOM_PREFIXES):
            raise HomeConflict("not a managed custom home")
        if not _valid_name(environment):
            raise HomeConflict("invalid environment name")
        if not _valid_name(thumbnail):
            raise HomeConflict("invalid thumbnail name")
        local_apk = "<sample>/blackvoid.apk" if is_sample else "<build>/home.apk"
        local_thumbnail = "<sample>/thumbnail.png" if is_sample else "<build>/thumbnail.png"

        tmp = "/data/local/tmp/gxr-homes-<id>"
        owner = "<owner>:<group>"
        context = "<SELinux context>"
        apk_remote = f"{HOME_APK_DIR}/{package}.apk"
        signature_remote = f"{HOME_PREFS_DIR}/{package}.xml"
        thumbnail_remote = f"{HOME_THUMB_DIR}/{thumbnail}"
        pick_prefs = f"{HOME_PREFS_DIR}/{HOME_PICK_PREFS}"

        def shell(script: str) -> str:
            return f'adb shell su -c "{script}"'

        def root_read(path: str) -> str:
            return f'adb exec-out su -c "cat {path}"'

        def install(local: str, remote: str, mode: str) -> list[str]:
            target_tmp = f"{remote}.gxr-tmp-<id>"
            return [
                f"adb push {local} {tmp}",
                shell(_install_shell(tmp, target_tmp, remote, mode, owner, context)),
                shell(f"rm -f {tmp} {target_tmp}"),
            ]

        backup = [
            f"{root_read(f'{HOME_PREFS_DIR}/{HOME_ENVIRONMENT_PREFS}')} > <backup>/{HOME_ENVIRONMENT_PREFS}",
            f"{root_read(f'{HOME_PREFS_DIR}/{HOME_PICK_PREFS}')} > <backup>/{HOME_PICK_PREFS}",
            shell(
                f"cp {HOME_PREFS_DIR}/{HOME_ENVIRONMENT_PREFS} "
                f"/data/local/tmp/gxr-homes-backup-<stamp>-{HOME_ENVIRONMENT_PREFS}"
            ),
            shell(f"cp {HOME_PREFS_DIR}/{HOME_PICK_PREFS} /data/local/tmp/gxr-homes-backup-<stamp>-{HOME_PICK_PREFS}"),
        ]
        stop = [
            shell(HOME_FORCE_STOP),
            f"adb shell pidof {HOME_PACKAGE}",
            shell("kill -STOP <pid>"),
        ]
        start = [
            "# only when Home had to be frozen:",
            shell("kill -9 <frozen pid>"),
            f'adb shell "{HOME_START}"',
        ]
        timestamp = FREEZE_TIMESTAMP_MS if freeze else 0
        notes = [
            "Placeholders such as <id>, <stamp>, <owner>:<group>, <SELinux context>, "
            "<backup>, <staging>, <pid> and <frozen pid> are resolved when the action runs.",
            "Home is stopped with am force-stop; if its service restarts, the manager "
            "sends SIGSTOP before writing preferences.",
        ]

        steps: list[TransactionStep] = [TransactionStep("Back up Home preferences", backup)]
        managed_backup = [
            f"{root_read(apk_remote)} > <backup>/restore-0-apk",
            f"{root_read(signature_remote)} > <backup>/restore-1-prefs",
            f"{root_read(thumbnail_remote)} > <backup>/restore-2-thumbnail",
        ]
        if action == "deploy":
            steps.append(TransactionStep("Back up existing managed files", managed_backup))
        if action == "freeze":
            steps.extend(
                [
                    TransactionStep("Stop Home", stop),
                    TransactionStep(
                        f"Set last_update_time={timestamp} in mds_pick_data.xml",
                        install("<staging>/mds_pick_data.xml", pick_prefs, "660"),
                    ),
                    TransactionStep("Start Home", start),
                ]
            )
        elif action == "remove":
            steps.extend(
                [
                    TransactionStep("Back up the managed files to the PC", managed_backup),
                    TransactionStep("Stop Home", stop),
                    TransactionStep(
                        "Remove the entry from server_data",
                        install("<staging>/mds_pick_data.xml", pick_prefs, "660"),
                    ),
                    TransactionStep(
                        "Delete the managed APK, signature preference and thumbnail",
                        [shell(_remove_shell([apk_remote, signature_remote, thumbnail_remote]))],
                    ),
                    TransactionStep("Start Home", start),
                ]
            )
        else:
            steps.extend(
                [
                    TransactionStep("Stop Home", stop),
                    TransactionStep(
                        "Create Home's private APK directory",
                        [
                            shell(f"mkdir -p {HOME_APK_DIR}"),
                            shell(f"ls -ld -- {HOME_DATA_DIR}"),
                            shell(f"ls -Zd -- {HOME_DATA_DIR}"),
                            shell(
                                f"chown {owner} {HOME_APK_DIR} && chmod 700 {HOME_APK_DIR} "
                                f"&& chcon {context} {HOME_APK_DIR}"
                            ),
                        ],
                    ),
                    TransactionStep("Install the home APK", install(local_apk, apk_remote, "600")),
                    TransactionStep(
                        "Write the signature preference",
                        install(f"<staging>/{package}.xml", signature_remote, "660"),
                    ),
                    TransactionStep(
                        "Install the fallback thumbnail",
                        install(local_thumbnail, thumbnail_remote, "600"),
                    ),
                    TransactionStep(
                        f"Merge server_data and set last_update_time={timestamp}",
                        install("<staging>/mds_pick_data.xml", pick_prefs, "660"),
                    ),
                    TransactionStep("Start Home", start),
                    TransactionStep(
                        "Open the environment picker",
                        [
                            f'adb shell "{HOME_PICKER}"',
                            f'adb shell su -c "{HOME_PICKER}"  # fallback',
                        ],
                    ),
                ]
            )
        return TransactionPlan(
            action=action,
            package=package,
            environment=environment,
            steps=steps,
            notes=notes,
        ).to_dict()

    def thumbnail(
        self,
        *,
        source: str,
        package: str = "",
        environment: str = "",
        thumbnail: str = "",
        cache_version: str = "",
    ) -> bytes:
        source = str(source or "").strip()
        if source not in {"sample", "builtin", "installed", "custom", "store"}:
            raise HomeConflict("unknown thumbnail source")
        if source == "sample" or (source == "custom" and package == SAMPLE_PACKAGE):
            local = self.sample_dir / "thumbnail.png"
            if local.exists():
                return local.read_bytes()
            raise HomeNotInstalled("sample thumbnail is missing")
        if not thumbnail:
            raise HomeConflict("a thumbnail name is required")
        try:
            validate_name(thumbnail)
        except Exception as exc:
            raise HomeConflict("invalid thumbnail name") from exc
        if source in {"installed", "custom"}:
            if not _PACKAGE_RE.fullmatch(package):
                raise HomeConflict("invalid package name")
            try:
                validate_name(environment)
            except Exception as exc:
                raise HomeConflict("invalid environment name") from exc
        memory_key = "|".join((source, package, environment, thumbnail, cache_version))
        if memory_key in self._thumbnail_cache:
            return self._thumbnail_cache[memory_key]

        cache_key = hashlib.sha256(memory_key.encode("utf-8")).hexdigest()
        cache_path = self.thumb_cache_dir / f"{cache_key}.png"
        if cache_path.exists():
            try:
                cached = cache_path.read_bytes()
                if len(cached) > 8:
                    self._thumbnail_cache[memory_key] = cached
                    return cached
            except OSError:
                pass

        data = b""
        if source == "builtin":
            home = self._home_info()
            if home.get("apk_path"):
                data = self._read_apk_asset_bytes(home["apk_path"], f"assets/thumbnail/{thumbnail}")
        elif source in {"installed", "custom"}:
            if not package or not environment:
                raise HomeConflict("package and environment are required")
            if source == "installed":
                apk_path = self._package_apk_path(package)
                if not apk_path:
                    raise HomeNotInstalled(f"{package} is not installed")
                data = self._read_apk_asset_bytes(
                    apk_path,
                    f"assets/resources/{environment}/thumbnail/{thumbnail}",
                )
            else:
                if not package.startswith(CUSTOM_PREFIXES):
                    raise HomeConflict("not a managed custom home")
                apk_path = f"{HOME_APK_DIR}/{package}.apk"
                data = self._read_apk_asset_bytes(
                    apk_path,
                    f"assets/resources/{environment}/thumbnail/{thumbnail}",
                    root=True,
                )
        elif source == "store":
            data = self._read_bytes(f"{HOME_THUMB_DIR}/{thumbnail}")
        if not data:
            raise HomeNotInstalled("thumbnail was not found")

        self._thumbnail_cache[memory_key] = data
        try:
            ensure_writable_dir(str(self.thumb_cache_dir))
            fd, raw = tempfile.mkstemp(dir=str(self.thumb_cache_dir), prefix="thumb-", suffix=".part")
            os.close(fd)
            temp = Path(raw)
            try:
                temp.write_bytes(data)
                temp.replace(cache_path)
            finally:
                temp.unlink(missing_ok=True)
            self._prune_thumbnail_cache()
        except OSError:
            log.debug("could not write thumbnail cache", exc_info=True)
        return data
