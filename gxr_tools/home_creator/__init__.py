"""Build data-only Galaxy XR home-environment APKs.

This package is deliberately independent of ADB and the manager: it takes
assets in, validates them, and produces a signed APK plus deployment metadata.
The manager consumes that metadata and handles device deployment separately.
"""

from __future__ import annotations

from .apkbuild import BuildResult, build_home_apk

__all__ = ["BuildResult", "build_home_apk"]
