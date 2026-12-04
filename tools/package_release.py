"""Package GXR Tools release artifacts.

The PyInstaller specs build six executables. Normal releases expose the three
GUI executables directly and group the terminal builds into one versioned ZIP.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI_README = ROOT / "packaging" / "CLI-README.txt"
GUI_EXECUTABLES = (
    "gxr-profiler.exe",
    "gxr-manager.exe",
    "gxr-home-creator.exe",
)
CLI_EXECUTABLES = (
    "gxr-profiler-cli.exe",
    "gxr-manager-cli.exe",
    "gxr-home-creator-cli.exe",
)
_TAG_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _checksum_text(paths: list[Path]) -> str:
    lines = [f"{_sha256(path)}  {path.name}" for path in paths]
    return "\n".join(lines) + "\n"


def _require_files(dist: Path, names: tuple[str, ...]) -> list[Path]:
    missing = [name for name in names if not (dist / name).is_file()]
    if missing:
        raise FileNotFoundError("missing build output: " + ", ".join(missing))
    return [dist / name for name in names]


def package_release(dist_dir: str | Path, tag: str, readme_path: str | Path | None = None) -> dict[str, Path]:
    """Create the CLI ZIP and release checksums under *dist_dir*."""
    dist = Path(dist_dir)
    release_tag = tag.strip()
    if not release_tag or not _TAG_RE.fullmatch(release_tag):
        raise ValueError("tag must contain only letters, digits, dots, underscores and hyphens")

    gui_paths = _require_files(dist, GUI_EXECUTABLES)
    cli_paths = _require_files(dist, CLI_EXECUTABLES)
    readme = Path(readme_path) if readme_path is not None else CLI_README
    if not readme.is_file():
        raise FileNotFoundError(f"missing CLI readme: {readme}")

    zip_path = dist / f"gxr-tools-cli-{release_tag}.zip"
    cli_checksums = _checksum_text(cli_paths)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in cli_paths:
            archive.write(path, arcname=path.name)
        archive.write(readme, arcname="CLI-README.txt")
        archive.writestr("CLI-SHA256SUMS.txt", cli_checksums)

    checksums_path = dist / "SHA256SUMS.txt"
    checksums_path.write_text(_checksum_text([*gui_paths, zip_path]), encoding="ascii")
    return {"zip": zip_path, "checksums": checksums_path}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", default="dist", help="folder containing the built executables")
    parser.add_argument("--tag", required=True, help="release tag used in the CLI ZIP filename")
    parser.add_argument("--readme", default=None, help="optional CLI README path for the ZIP")
    args = parser.parse_args(argv)
    try:
        result = package_release(args.dist, args.tag, args.readme)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"created {result['zip']}")
    print(f"created {result['checksums']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
