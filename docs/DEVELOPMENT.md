# Development, testing & packaging

[Documentation home](README.md) | [Profiler guide](PROFILER.md) | [Manager guide](MANAGER.md) | [CLI](CLI.md) | [Commands](COMMANDS.md) | [Linux](LINUX.md)

Quick use of the packaged apps is covered in the root [README](../README.md). This page is for
running the **GXR Tools** suite from source, understanding the layout, testing changes and building
the six local executable artifacts that feed the released GUI and CLI packages.

## Source setup

Requirements:

- Windows or Linux + Python 3.11+
- `adb` on PATH, set via `ADB`, or placed next to the executable (a `platform-tools` subfolder also works)
- Headset paired over wireless ADB

```bash
python -m pip install -e ".[dev]"
gxr-profiler ui
gxr-manager ui
gxr-home-creator ui
```

On Linux, use `--browser` for the UI; see the [Linux guide](LINUX.md). Without installing, run
`python -m gxr_tools.profiler ...`, `python -m gxr_tools.manager.cli.app ...` or
`python -m gxr_tools.home_creator.cli.app ...`.

## Architecture

```text
gxr_tools/
  __init__.py    suite version and identity
  core/          shared ADB, device/parsers, paths/fs/schema, recording state, server/web primitives
  profiler/
    cli/         Typer commands (record, runs, report, ui, devices)
    __main__.py  python -m gxr_tools.profiler
    core/        run models
    capture/     Recorder lifecycle, logcat stream, media/process samplers, meta/writer
    runs/        RunStore: list/load/rename/delete runs
    report/      chart spec, series shaping, self-contained offline app export
    server/      profiler app factory, recording manager, export service, routers/, ECharts SPA modules
  manager/
    cli/         manager UI/status commands
    core/        package/APK/settings/diagnostics/home helpers, file path/entry/stream rules
    server/      manager app factory, apps/installer/settings/diagnostics/files/homes services,
                 routers, SPA modules
    samples/     bundled signed sample homes and metadata
  home_creator/  panorama/APK/signing builder (panorama-only; no ADB)
    vendor/      vendored public-domain APK signing code
packaging/       PyInstaller specs + entry points for all three apps
tools/           maintainer scripts (for example, rebuild the Black Void sample)
tests/           pytest suite with FakeAdb
```

## Tests and linting

```powershell
python -m ruff format --check .
python -m ruff check .
python -m pytest -q
```

The tests use a fake ADB device and do not require a connected headset. `pytest` covers parsers,
recording/storage, the web route surfaces, export behaviour, package parsing/actions and UI asset
checks. The Apps/Installer/Settings/Home tests use fake `pm`/`dumpsys`/`device_config` output and never
touch a real device. The home-creator tests build and verify a real signed APK locally, but do not
deploy it.

## Building the executables

```powershell
pip install -e ".[packaging]"
python -m PyInstaller packaging/gxr-profiler.spec --noconfirm
python -m PyInstaller packaging/gxr-manager.spec --noconfirm
python -m PyInstaller packaging/gxr-home-creator.spec --noconfirm
```

This produces:

```text
dist/gxr-profiler.exe        profiler windowed UI
dist/gxr-profiler-cli.exe    profiler terminal/CLI
dist/gxr-manager.exe         manager windowed UI
dist/gxr-manager-cli.exe     manager terminal/CLI
dist/gxr-home-creator.exe    home creator windowed editor
dist/gxr-home-creator-cli.exe home creator terminal/CLI
```

For a release package, the three GUI executables stay as individual downloads and
`tools/package_release.py` groups the three CLI executables into
`dist/gxr-tools-cli-<tag>.zip`. The ZIP includes `CLI-README.txt` and
`CLI-SHA256SUMS.txt`; the top-level `SHA256SUMS.txt` covers the GUI executables
and the CLI ZIP.

The manager bundles cryptography for APK signature checks and imports homes from
`.gxrhome` bundles, plus its `gxr_tools/manager/samples/` data. The home creator
bundles Pillow, numpy, cryptography, its CLI and the FastAPI/webview editor with
the vendored three.js previews. Its onefile builds bundle Python, FastAPI,
pywebview and their web assets; the profiler also bundles pandas/ECharts. The
creator never uses ADB. The profiler and manager need `adb` on PATH and the
WebView2 runtime for the native window (`--browser` is a fallback). Keep the
profiler and manager in the same folder so they share `recording.json` and the
manager can block device changes while the profiler records. The profiler also
marks CLI recordings, so `gxr-profiler-cli.exe record` blocks manager actions the
same way.

When invoked from a terminal with arguments, the windowed exes attach to the parent console.
`runs/` and `reports/` are created next to the profiler exe; manager staging/logs are next to the
manager exe. Shared preferences such as the last ADB address live in `settings.json` in the same
folder. The exe folder must be writable, or pass `--runs-dir` / `--out`.

Source runs use the current directory for runtime folders (`homes/`, `reports/`,
`files-staging/`, `runs/`, `settings.json`). Set `GXR_RUNTIME_DIR` to an isolated folder when
running from the repository; the test suite sets it automatically so tests do not write into the
project root.

## CI and releases

`.github/workflows/build.yml` runs on:

- pushes to `main`
- pull requests targeting `main`
- manual dispatch
- `v*` tag pushes

The `build-test` job runs Ruff formatting/linting, JavaScript syntax checks and pytest on Windows
(Python 3.11 and 3.13) and Ubuntu (Python 3.13). The Linux job exercises the source-checkout path but
does not build executables.

The `release` job runs only for `v*` tags after tests pass. It:

1. Builds both profiler executables, both manager executables and both home creator executables.
2. Verifies all six files and runs the three CLI help commands as a smoke test.
3. Runs `python tools/package_release.py --dist dist --tag <tag>` to create the CLI ZIP and checksums.
4. Extracts the CLI ZIP and smoke-tests the packaged CLI executables.
5. Uploads a `gxr-tools-windows` workflow artifact containing the three GUI executables, the CLI ZIP
   and `SHA256SUMS.txt`.
6. Creates or updates the **GXR Tools** GitHub release using the tag name.

Create a release by pushing a tag such as `v2.1.0`.
