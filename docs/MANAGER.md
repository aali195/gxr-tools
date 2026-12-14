# GXR Manager guide

[Documentation home](README.md) | [GXR Profiler](PROFILER.md) | [CLI](CLI.md#gxr-manager-cli) | [Apps & installer](APPS.md) | [Settings](SETTINGS.md) | [Diagnostics](DIAGNOSTICS.md)

**GXR Manager** is the device-tools app in [GXR Tools](../README.md). It opens its own local window
and handles everything that reads or changes headset state outside a recording. **GXR Profiler** stays
focused on recording, runs, comparison and reports.

## Tabs

| Tab | Purpose | Changes the headset? |
|---|---|---|
| [Diagnostics](DIAGNOSTICS.md) | Crash, boot/rescue, Dropbox, thermal and exit-info snapshots. | No |
| [Apps](APPS.md) | List packages, inspect details, run confirmed package actions and Game Mode overrides. | Yes, after confirmation |
| [Installer](APPS.md#installing-apks-and-obb-data) | Stage and install APK, OBB and XAPK files after command review. | Yes, after confirmation |
| [Files](FILES.md) | Browse, download, upload, create, rename, move and delete files. | Yes, after confirmation; root for system paths |
| [Homes](HOMES.md) | List, import, deploy and remove home environments; install exports; freeze the store refresh; open the headset picker. | Yes, after confirmation; root required for custom and downloaded homes |
| [Settings](SETTINGS.md) | Reversible device settings, including advanced and testing-only keys. | Yes, after confirmation |

Use **GXR Profiler** instead for timed recordings, before/after comparisons and shareable reports.

## Running both apps

Keep the profiler and manager in the same folder. The profiler writes a `recording.json` heartbeat
while a run is active; the manager reads it and blocks device-changing actions in Apps, Installer and
Settings while the profiler records.

Both apps use ADB independently. The manager handles device-changing actions; the profiler only reads
telemetry, so they can run together safely. See the [CLI device-selection notes](CLI.md#device-selection)
for the Connect headset flow and CLI recording-lock setup.

## Device-change safety

- Apps, Installer and Settings only run after an explicit action in the local UI, with the local API
  token and a confirmation flag in the request.
- Every action is blocked while GXR Profiler is recording.
- Critical system packages cannot be installed over, disabled, removed for user 0 or uninstalled.
  Stock packages are removed for user 0 only; the system image is never edited.
- Package IDs and setting IDs are validated against built-in definitions. There are no free-form
  shell commands in the UI or API.
- Actions are appended to `reports/apps/app-actions.jsonl`, setting changes to
  `reports/settings/setting-actions.jsonl`, and file changes to `reports/files/file-actions.jsonl`.
  None are included in exported HTML reports, and manager tools are not available in offline
  reports.
- Diagnostics is read-only. Root extras use `su -c` reads and may prompt.
- Homes writes only inside Samsung Home's private data and device-protected
  preferences. It backs up preferences before every change, never installs or
  uninstalls packages, and never touches stock environment APKs or system
  partitions. See [Homes safety](HOMES.md#safety).

See [Apps safety](APPS.md#safety), [Settings safety](SETTINGS.md#safety),
[Homes safety](HOMES.md#safety) and [Diagnostics](DIAGNOSTICS.md) for
tool-specific notes.

See the [CLI reference](CLI.md#gxr-manager-cli) for the manager `ui`/`status` commands. Device changes
stay in the UI confirmation flow and are not exposed as terminal commands.
