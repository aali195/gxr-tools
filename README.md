# GXR Tools

Three local apps for a **Samsung Galaxy XR (SM-I610)**, shipped as Windows executables and
runnable from a source checkout on Linux with the browser UI:

| App | Executable | Use it to | Headset access |
|---|---|---|---|
| **GXR Profiler** | `gxr-profiler.exe` | Record runs, preview telemetry, compare runs and export HTML reports. | Read-only |
| **GXR Manager** | `gxr-manager.exe` | Diagnostics, apps, installer, files, settings and home environments. | Only after confirmation |
| **GXR Home Creator** | `gxr-home-creator.exe` | Build and preview signed `.gxrhome` panorama bundles. | None |

The optional terminal builds (`gxr-profiler-cli.exe`, `gxr-manager-cli.exe` and
`gxr-home-creator-cli.exe`) are distributed together in `gxr-tools-cli-<version>.zip`.

On Linux the same apps run from a source checkout with `--browser`; see the
[Linux guide](docs/LINUX.md).

## Requirements

**Windows (packaged executables):**

- Windows 10/11
- `adb` on PATH, set via `ADB`, or placed next to the profiler/manager executable
- Headset paired over wireless ADB
- Microsoft Edge WebView2 runtime for the native windows
- **No Python installation is needed for the packaged executables**

**Linux (source checkout):**

- Python 3.11+, a desktop browser and `adb`; see the [Linux guide](docs/LINUX.md) for setup

## Quick start

1. On Windows, download the executables from the GitHub releases. On Linux, run from a source
   checkout as described in the [Linux guide](docs/LINUX.md).
2. Pair and connect the headset:

   ```bash
   adb pair <headset-ip:pair-port> <pairing-code>
   adb connect <headset-ip:connect-port>
   adb devices
   ```

   Both apps also show a **Connect headset** banner when no device is ready. Enter the IP and
   Wireless debugging port there, and optionally the pairing port/code if this PC has not been
   paired yet. Use **Retry** to re-check the connection or **Close** to dismiss the banner.

3. On Windows, put the profiler and manager in the same writable folder so they share the recording
   lock. On Linux, run both from the checkout root. The creator can sit anywhere; it never uses ADB.

### Record a run

1. Open **GXR Profiler**.
2. On **Record**, set the duration and options, then press **Start recording**. **Preview headset**
   reads a snapshot without saving a run.
3. Open **Run** for results, or select runs in **Compare** to overlay them.
4. Use **Export HTML** for a self-contained report.

### Inspect or change the headset

1. Open **GXR Manager**.
2. Use **Diagnostics** after a crash or unexpected restart.
3. Use **Apps**, **Installer**, **Files** and **Settings** for their respective tasks.
4. Use **Homes** to import `.gxrhome` bundles, deploy/remove homes and open the picker.

### Build a home

1. Open **GXR Home Creator** and add a 2:1 panorama.
2. Set the forward view, optional thumbnail and ambient audio.
3. Build the `.gxrhome`, then import it in **GXR Manager > Homes**.

## Features

### GXR Profiler

- Read-only 1 Hz recording with thermal, CPU/GPU/NPU, fan, XR, display, battery, power, memory,
  storage, network, media/audio and controller telemetry.
- Lightweight headset preview without saving a run.
- Run and compare views with tables, overlaid graphs, process timelines and section sub-tabs.
- Pinned metrics/processes and lowest/highest-average highlighting.
- Self-contained HTML export with common Wi-Fi/device identifiers redacted.
- Optional root extras for fan RPM/PWM, panel, calibration, per-process disk I/O and app data size.

### GXR Manager

- **Diagnostics** - crash, boot/rescue, Dropbox, exit-info and thermal snapshots.
- **Apps** - inspect packages, run confirmed actions and apply Game Mode overrides.
- **Installer** - stage and install APK, OBB and XAPK files after command review.
- **Files** - browse, download, upload, rename, move and delete; optional root for system paths.
- **Settings** - grouped, reversible device settings with persistence and safety notes.
- **Homes** - list, import, deploy and remove custom homes; install or update exports from `homes/exports`; freeze the store refresh; open the picker.
  Custom homes require root and are added alongside each other.

### GXR Home Creator

- Windowed editor plus standalone CLI for signed, data-only home APKs.
- Panorama-first: 2:1 images, yaw, thumbnails and ambient OGG/Opus converted to 4-channel ambisonics.
- 4K or 8K equirectangular output (Home's texture limit is 8192 wide).
- Day/night variants and the Auto day/night picker theme.
- Live three.js preview, audio waveform and picker card.
- Produces a `.gxrhome` that GXR Manager imports; no ADB or stock assets.

## Screenshots

### GXR Profiler

![Record page](docs/screenshots/run-page.png)

<details>
<summary>More GXR Profiler screenshots</summary>

**Full table**

![Full table](docs/screenshots/full-table-tab.png)

**Compare: graphs**

![Compare graphs](docs/screenshots/compare-graphs-tab.png)

**Compare: processes**

![Compare processes](docs/screenshots/compare-processes-tab.png)

**Offline HTML export**

![Offline HTML export](docs/screenshot.png)

</details>

### GXR Manager

![Diagnostics](docs/screenshots/manager/diagnostics.png)

<details>
<summary>More GXR Manager screenshots</summary>

**Apps**

![Apps](docs/screenshots/manager/apps.png)

**Installer**

![Installer](docs/screenshots/manager/installer.png)

**Files**

![Files](docs/screenshots/manager/files.png)

**Settings**

![Settings](docs/screenshots/manager/settings.png)

</details>

### GXR Home Creator

![Home creator editor](docs/screenshots/creator/editor.png)

## Supported device

**Samsung Galaxy XR (SM-I610) is the only tested and supported target.** Other Android XR devices
may start, but Samsung-specific telemetry and Home integration will largely be missing. Details:
[device support](docs/PROFILER.md#device-support).

## Safety

| App | Device access |
|---|---|
| **GXR Profiler** | Read-only. `--root` adds read-only `su -c` reads and may prompt. |
| **GXR Manager** | Changes the headset only after explicit confirmation and with the local API token. Actions are blocked while the profiler records. |
| **GXR Home Creator** | No device access. Builds files on the PC only. |

The Homes tab only writes inside Samsung Home's private data and preferences; it never installs,
uninstalls or modifies packages. Details:
[profiler safety](docs/PROFILER.md#safety--fair-runs) and
[manager safety](docs/MANAGER.md#device-change-safety).

## Documentation

### GXR Profiler

- [Profiler guide](docs/PROFILER.md)
- [CLI reference](docs/CLI.md#gxr-profiler-cli)
- [Capture commands](docs/COMMANDS.md)
- [Research & findings](docs/gxr-findings/README.md)

### GXR Manager

- [Manager guide](docs/MANAGER.md)
- [Diagnostics](docs/DIAGNOSTICS.md)
- [Apps, installer & services](docs/APPS.md)
- [Files](docs/FILES.md)
- [Settings](docs/SETTINGS.md)
- [Homes](docs/HOMES.md)
- [Hidden and experimental ADB settings](docs/HIDDEN_ADB_SETTINGS.md)

### GXR Home Creator

- [Home creator guide](docs/HOME_CREATOR.md)

### Shared

- [Documentation home](docs/README.md)
- [Linux source checkout](docs/LINUX.md)

## Development and local data

GXR Tools Windows releases contain three GUI executables plus one optional CLI ZIP:

- `gxr-profiler.exe`
- `gxr-manager.exe`
- `gxr-home-creator.exe`
- `gxr-tools-cli-<version>.zip` with the three `*-cli.exe` terminal builds

Extract the CLI ZIP into the same folder as the GUI executables if you want the profiler CLI
recording lock to be shared with GXR Manager. If you extract it elsewhere, set `GXR_STATE_DIR` to the
folder containing `recording.json`. The CLI ZIP also includes `CLI-README.txt` and
`CLI-SHA256SUMS.txt`.

Building from source requires Python 3.11+; see
[development, tests and packaging](docs/DEVELOPMENT.md). For Linux, see the
[Linux source checkout guide](docs/LINUX.md).

In packaged Windows builds, `runs/` and `reports/` are created next to the profiler executable.
Manager staging, backups and logs live next to the manager executable. The home creator uses
`homes/` for keys, projects and exports. Source runs use the current working directory; run from the
checkout root so the profiler and manager share the same runtime folder. Keep these folders writable,
and do not share raw runs without checking them; exported HTML redacts common network/device
identifiers.

The UIs use local ports **8765** (profiler), **8766** (manager) and **8768** (creator), moving to the
next free port if taken. The browser UI prints the address it is serving. They can run at once; the
manager blocks device changes while the profiler records.

## Acknowledgements

The Home environments feature builds on community reverse-engineering and testing:

- [Adding custom home environments](https://www.reddit.com/r/Galaxy_XR/comments/1w90k6v/adding_custom_home_environments/) — documented Home's environment discovery and the installed-package slot format.
- [galaxyxr-custom-home](https://github.com/booinspace/galaxyxr-custom-home) — demonstrated the custom-home deployment and recovery path.

Thanks to both authors. GXR Tools generates its own assets and does not redistribute stock Samsung content.

---

Note: written with heavy LLM assistance; the project grew well beyond its original scope.
