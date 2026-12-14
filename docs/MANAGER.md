# GXR Manager guide

[Documentation home](README.md) | [GXR Profiler](PROFILER.md) | [CLI](CLI.md#gxr-manager-cli) | [Apps and installer](APPS.md) | [Settings](SETTINGS.md) | [Diagnostics](DIAGNOSTICS.md) | [Manager commands](MANAGER-COMMANDS.md)

**GXR Manager** is the device-tools app in [GXR Tools](../README.md). It opens its own local window
and handles everything that reads or changes headset state outside a recording. **GXR Profiler**
stays focused on recording, runs, comparison and reports.

## Tabs

| Tab | Purpose | Changes the headset? |
|---|---|---|
| [Diagnostics](DIAGNOSTICS.md) | Crash, boot, rescue, Dropbox, thermal and exit-info snapshots. | No |
| [Apps](APPS.md) | List packages, inspect details, run confirmed package actions and Game Mode overrides. | Yes, after confirmation |
| [Installer](APPS.md#installing-apks-and-obb-data) | Stage and install APK, OBB and XAPK files after command review. | Yes, after confirmation |
| [Files](FILES.md) | Browse, download, upload, create, rename, move and delete files. | Yes, after confirmation, with root for system paths |
| [Homes](HOMES.md) | List, import, deploy and remove home environments, install exports, freeze the store refresh and open the headset picker. | Yes, after confirmation, with root for custom and downloaded homes |
| [Settings](SETTINGS.md) | Reversible device settings, including advanced and testing-only keys. | Yes, after confirmation |

Use **GXR Profiler** instead for timed recordings, before/after comparisons and shareable reports.

## Running both apps

Both apps use ADB independently. The manager handles device-changing actions. The profiler only
reads telemetry, so they can run together. See the [CLI device-selection notes](CLI.md#device-selection)
for the Connect headset flow.

## Device-change safety

- Apps, Installer and Settings only run after an explicit action in the local UI, with the local
  API token and a confirmation flag in the request.
- Stop GXR Profiler before changing the device if you need a comparable run.
- Critical system packages cannot be installed over, disabled, removed for user 0 or uninstalled.
  Stock packages are removed for user 0 only. The system image is never edited.
- Package IDs and setting IDs are validated against built-in definitions. The UI and API expose
  no free-form shell commands.
- Actions are appended to `reports/apps/app-actions.jsonl`, setting changes to
  `reports/settings/setting-actions.jsonl`, and file changes to
  `reports/files/file-actions.jsonl`. None are included in exported HTML reports, and manager
  tools are not available in offline reports.
- Diagnostics is read-only. Root extras use `su -c` reads and may prompt.
- Homes writes only inside Samsung Home's private data and device-protected preferences. It backs
  up preferences before every change, never installs or uninstalls packages, and never touches
  stock environment APKs or system partitions. See [Homes safety](HOMES.md#safety).

See [Apps safety](APPS.md#safety), [Settings safety](SETTINGS.md#safety),
[Homes safety](HOMES.md#safety) and [Diagnostics](DIAGNOSTICS.md) for tool-specific notes.

See the [CLI reference](CLI.md#gxr-manager-cli) for the manager `ui` and `status` commands. Device
changes stay in the UI confirmation flow and are not exposed as terminal commands.
