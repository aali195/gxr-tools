# GXR Tools documentation

[Back to project README](../README.md)

GXR Tools is three apps over one shared core. Start with the app you need.

| | **GXR Profiler** | **GXR Manager** | **GXR Home Creator** |
|---|---|---|---|
| Purpose | Record, preview, compare and export runs. | Diagnose, install and change device settings. | Build and preview panorama home bundles. |
| Device access | Read-only. | Changes the headset only after confirmation. | None. |
| GUI | `gxr-profiler.exe` | `gxr-manager.exe` | `gxr-home-creator.exe` |
| CLI | `gxr-profiler-cli.exe` | `gxr-manager-cli.exe` | `gxr-home-creator-cli.exe` |
| Guide | [Profiler guide](PROFILER.md) | [Manager guide](MANAGER.md) | [Creator guide](HOME_CREATOR.md) |

The CLI executables are distributed together in `gxr-tools-cli-<version>.zip`; the main downloads are
the three GUI executables. Extract the CLI ZIP into the same folder as the GUI apps to share the
profiler recording lock, or set `GXR_STATE_DIR` to the folder containing `recording.json`.

The table shows the Windows packaged names. On Linux the apps run from a source checkout as
`gxr-profiler`, `gxr-manager` and `gxr-home-creator` with the browser UI; see the
[Linux guide](LINUX.md).

## GXR Profiler

- [Profiler guide](PROFILER.md) - capture profiles, output/schema, data sources, safety and fair runs.
- [CLI: profiler](CLI.md#gxr-profiler-cli) - `ui`, `record`, `report`, `runs`, `devices`.
- [Capture commands and polling cadence](COMMANDS.md)
- [Research & findings](gxr-findings/README.md) - measurements, thermal-mod comparisons and crash investigations.

## GXR Manager

- [Manager guide](MANAGER.md) - tabs, recording lock and device-change safety.
- [Diagnostics](DIAGNOSTICS.md) - crash, soft-reboot, boot/rescue and thermal snapshots.
- [Apps, installer & services](APPS.md) - package actions, Game Mode overrides, APK/OBB/XAPK installs.
- [Files](FILES.md) - browse, download, upload, rename, move and delete; optional root access.
- [Homes](HOMES.md) - list, import, deploy and remove home environments; install exports; freeze the store refresh; open the picker.
- [Home creator](HOME_CREATOR.md) - panorama editor and standalone bundle builder; mesh/IBL is future work.
- [Settings](SETTINGS.md) - reversible device settings exposed in the app.
- [Hidden and experimental ADB settings](HIDDEN_ADB_SETTINGS.md) - research notes and unexposed keys.
- [CLI: manager](CLI.md#gxr-manager-cli) - `ui` and `status`.

## Shared reference

- [Development, tests and packaging](DEVELOPMENT.md)
- [Linux source checkout](LINUX.md) - install, browser UI, runtime folders and ADB setup.
- [CLI reference](CLI.md) - profiler, manager and home creator CLIs, plus device selection.
- [Examples](examples/README.md) - sanitized snippets and device quirks.
- [Exported reports](gxr-findings/reports/README.md) - thermal-mod and soft-reboot investigations.

## Safety at a glance

- **GXR Profiler** is read-only: recording, preview and export use `cat`, `getprop`, `dumpsys`,
  `logcat` and `ps`. `--root` adds read-only `su -c` reads. See
  [profiler safety](PROFILER.md#safety--fair-runs).
- **GXR Manager** only changes the headset after an explicit confirmation in the local UI and with the
  local API token. Actions, including file operations, are blocked while the profiler records. See
  [device-change safety](MANAGER.md#device-change-safety).
