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

- Python 3.11+, a desktop browser and `adb`

## Quick start

1. Download the Windows executables from the GitHub releases.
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

See the [documentation index](docs/README.md) for all guides.

## Development and local data

Windows releases contain three GUI executables plus `gxr-tools-cli-<version>.zip` with the terminal
builds. See [development, tests and packaging](docs/DEVELOPMENT.md) for builds and the
[CLI reference](docs/CLI.md) for the CLI ZIP and recording-lock setup.

Packaged Windows builds keep `runs/`, `reports/`, `homes/`, staging and `settings.json` next to the
executable. Source runs use the current working directory. Keep these folders writable, and do not
share raw runs without checking them; exported HTML redacts common network/device identifiers.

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
