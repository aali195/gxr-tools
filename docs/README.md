# GXR Tools documentation

[Back to project README](../README.md)

GXR Tools is three apps over one shared core. Start with the task you need.

## Record and compare a run

| Page | Use it for |
|---|---|
| [GXR Profiler guide](PROFILER.md) | Device support, capture profiles, overhead, safety and fair runs. |
| [Profiler data reference](PROFILER-DATA.md) | Run files, CSV columns, derived fields, per-process data and manifest. |
| [Profiler commands](PROFILER-COMMANDS.md) | Poll scripts, logcat sources, samplers, cadence and root requirements. |
| [Profiler CLI](CLI.md#gxr-profiler-cli) | Recording, reports, cooldown and device commands. |
| [Research and findings](gxr-findings/README.md) | Measurements, device quirks and before/after comparisons. |

## Inspect or change the headset

| Page | Use it for |
|---|---|
| [GXR Manager guide](MANAGER.md) | Tabs, app interaction and device-change safety. |
| [Diagnostics](DIAGNOSTICS.md) | Crash, boot, thermal and exit-info snapshots. |
| [Apps and Installer](APPS.md) | Package actions, APK/OBB/XAPK installs and Game Mode overrides. |
| [Files](FILES.md) | Browse, download, upload and edit headset files. |
| [Settings](SETTINGS.md) | Reversible XR, privacy, update, advanced and testing controls. |
| [Homes](HOMES.md) | Import, deploy and remove home environments. |
| [Hidden and experimental ADB settings](HIDDEN_ADB_SETTINGS.md) | Key provenance, observed values and unexposed candidates. |
| [Manager commands](MANAGER-COMMANDS.md) | Diagnostics, Apps and Settings commands. |
| [Background processes and debloat](gxr-findings/debloat.md) | Process CPU costs and reversible package cleanup. |
| [Manager CLI](CLI.md#gxr-manager-cli) | Open the UI or check the connection state. |

## Build and install a home

- [GXR Home Creator guide](HOME_CREATOR.md) builds signed `.gxrhome` panorama bundles.
- [GXR Manager: Homes](HOMES.md) imports, deploys and removes homes on the headset.
- [Home environment discovery](gxr-findings/home-environments.md) covers how Samsung Home finds
  environments. [APK format](gxr-findings/home-environment-format.md) covers assets, signing and
  deployment internals.

## Build or test the tools

- [Development, tests and packaging](DEVELOPMENT.md) covers source setup, architecture, tests,
  executables and CI releases.
- [Linux source checkout](LINUX.md) covers setup, browser UI, ADB and runtime folders.
- [CLI reference](CLI.md) covers all packaged and source commands.
- [Shared headset commands and cadence](COMMANDS.md) summarizes rates and root requirements.
- [Examples](examples/README.md) holds sanitized command excerpts.
- [Exported reports](gxr-findings/reports/README.md) indexes HTML comparisons and dated
  investigations.
