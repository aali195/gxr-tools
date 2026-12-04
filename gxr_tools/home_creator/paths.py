"""Runtime layout for the creator, all under ``<runtime>/homes``.

Keys, project workspaces and exports share the manager's ``homes`` folder so
the executables do not grow one top-level directory per feature.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from gxr_tools.core.paths import runtime_dir


def homes_root() -> Path:
    return runtime_dir() / "homes"


def keys_dir() -> Path:
    return homes_root() / "keys"


def projects_dir() -> Path:
    return homes_root() / "projects"


def exports_dir() -> Path:
    return homes_root() / "exports"


def ensure_layout() -> Path:
    root = homes_root()
    for path in (keys_dir(), projects_dir(), exports_dir()):
        path.mkdir(parents=True, exist_ok=True)
    migrate_legacy()
    return root


def _merge_into(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    if source.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            shutil.move(str(source), str(destination))
        return
    destination.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        target = destination / child.name
        if not target.exists():
            shutil.move(str(child), str(target))
    try:
        source.rmdir()
    except OSError:
        pass


def migrate_legacy() -> None:
    """Move pre-``homes`` creator folders into the shared layout."""
    base = runtime_dir()
    _merge_into(base / "keys", keys_dir())
    _merge_into(base / "projects", projects_dir())
    _merge_into(base / "exports", exports_dir())
