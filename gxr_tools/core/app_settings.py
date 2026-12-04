"""Shared, exe-adjacent application settings.

Preferences that must survive restarts live in ``settings.json`` next to the
executable (the same runtime folder as ``runs/`` and ``reports/``). The file is
a plain JSON object grouped into sections so unrelated features can add their
own keys later.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

from .fs import atomic_write_json
from .paths import runtime_dir

log = logging.getLogger(__name__)

SETTINGS_FILENAME = "settings.json"


def settings_path() -> Path:
    """Return the shared settings file next to the executable."""
    return runtime_dir() / SETTINGS_FILENAME


class AppSettings:
    """Small read/write store backed by one shared JSON file.

    Reads tolerate a missing, unreadable or malformed file. Writes are atomic
    and re-read the file first so the profiler and manager can each save their
    own keys without dropping the other's.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self.path = Path(path) if path is not None else settings_path()
        self._lock = threading.Lock()

    def read(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.warning("could not read settings %s: %s", self.path, exc)
            return {}
        return data if isinstance(data, dict) else {}

    def section(self, name: str) -> dict:
        value = self.read().get(name)
        return value if isinstance(value, dict) else {}

    def get(self, section: str, key: str, default=None):
        return self.section(section).get(key, default)

    def set(self, section: str, key: str, value) -> None:
        self.update(section, {key: value})

    def update(self, section: str, values: dict) -> None:
        with self._lock:
            data = self.read()
            current = data.get(section)
            if not isinstance(current, dict):
                current = {}
            current.update(values)
            data[section] = current
            atomic_write_json(self.path, data)
