# GXR Tools

Three local PC side ADB based applications for the **Samsung Galaxy XR (SM-I610)** 
to improve its functionality.

| App | Executable | Use it to | Headset access |
|---|---|---|---|
| **GXR Profiler** | `gxr-profiler.exe` | Record runs, preview telemetry, compare runs and export HTML reports. | Read-only |
| **GXR Manager** | `gxr-manager.exe` | Diagnostics, apps, installer, files, settings and home environments. | Only after confirmation |
| **GXR Home Creator** | `gxr-home-creator.exe` | Build and preview signed AndroidXR home panorama bundles. | None |

The optional terminal builds (`gxr-profiler-cli.exe`, `gxr-manager-cli.exe` and
`gxr-home-creator-cli.exe`) are distributed together in `gxr-tools-cli-<version>.zip`.

On Linux the same apps run from a source checkout with `--browser`. See the
[Linux guide](docs/LINUX.md).

## Requirements

**Windows (packaged executables):**

- Windows 10 or 11
- `adb` on PATH, set via `ADB`, or placed next to the profiler or manager executable
- Headset paired over wireless ADB
- Microsoft Edge WebView2 runtime for the native windows
- No Python installation for the packaged executables

**Linux (source checkout):**

- Python 3.11+, a desktop browser and `adb`

## Quick start

1. Download the Windows executables from GitHub releases.
2. Pair and connect the headset:

   ```bash
   adb pair <headset-ip:pair-port> <pairing-code>
   adb connect <headset-ip:connect-port>
   adb devices
   ```

   Both apps show a **Connect headset** banner when no device is ready. Enter the IP and wireless
   debugging port, and optionally the pairing port and code if this PC has not been paired. Use
   **Retry** to re-check the connection or **Close** to dismiss the banner.

### Record a run

1. Open **GXR Profiler**.
2. On **Record**, set the duration and options, then press **Start recording**. **Preview headset**
   reads a snapshot without saving a run.
3. Open **Run** for results, or select runs in **Compare** to overlay them.
4. Use **Export HTML** for a self-contained report.

### Inspect or change the headset

1. Open **GXR Manager**.
2. Use **Diagnostics** after a crash or unexpected restart.
3. Use **Apps**, **Installer**, **Files** and **Settings** for their tasks.
4. Use **Homes** to import `.gxrhome` bundles, deploy or remove homes and open the picker.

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

**Homes**

![Homes](docs/screenshots/manager/homes.png)

**Settings**

![Settings](docs/screenshots/manager/settings.png)

</details>

### GXR Home Creator

![Home creator editor](docs/screenshots/creator/editor.png)

Screenshots maybe outdated.

## Supported device

**Samsung Galaxy XR (SM-I610) is the only tested and supported target.** Other Android XR devices
may start, but Samsung-specific telemetry and Home integration will mostly be missing. See
[device support](docs/PROFILER.md#device-support).

## Safety

| App | Device access |
|---|---|
| **GXR Profiler** | Read-only. `--root` adds read-only `su -c` reads and may prompt. |
| **GXR Manager** | Changes the headset only after explicit confirmation and with the local API token. |
| **GXR Home Creator** | No device access. Builds files on the PC only. |

The Homes tab writes only inside Samsung Home's private data and preferences. It never installs,
uninstalls or modifies packages. Stop the profiler before changing the device if you need a
comparable run. See [profiler safety](docs/PROFILER.md#safety-and-fair-runs) and
[manager safety](docs/MANAGER.md#device-change-safety).

## Documentation

The [documentation index](docs/README.md) lists guides by task.

## Development and local data

Windows releases contain three GUI executables and `gxr-tools-cli-<version>.zip` with the terminal
builds. See [development, tests and packaging](docs/DEVELOPMENT.md) for builds and the
[CLI reference](docs/CLI.md) for CLI setup.

Packaged Windows builds keep `runs/`, `reports/`, `homes/`, staging and `settings.json` next to the
executable. Source runs use the current working directory. Keep these folders writable. Exported
HTML reports redact common network and device identifiers. Check raw runs before sharing them.

The UIs use local ports **8765** (profiler), **8766** (manager) and **8768** (creator), moving to the
next free port if taken. The browser UI prints the address it serves. The apps can run at once.

## Acknowledgements

The Home environments feature builds on community reverse-engineering and testing:

- [Adding custom home environments](https://www.reddit.com/r/Galaxy_XR/comments/1w90k6v/adding_custom_home_environments/)
  documented Home's environment discovery and the installed-package slot format.
- [galaxyxr-custom-home](https://github.com/booinspace/galaxyxr-custom-home) demonstrated the
  custom-home deployment and recovery path.

GXR Tools generates its own assets and does not redistribute stock Samsung content.

---

This project grew beyond its original scope and was written with LLM assistance.
