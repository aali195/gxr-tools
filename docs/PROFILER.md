# GXR Profiler guide

[Documentation home](README.md) | [GXR Manager](MANAGER.md) | [CLI](CLI.md) | [Capture commands](PROFILER-COMMANDS.md) | [Data reference](PROFILER-DATA.md) | [Research and findings](gxr-findings/README.md)

**GXR Profiler** is the read-only recorder in [GXR Tools](../README.md). It records a run over
wireless ADB, then previews, compares and exports it. Use [GXR Manager](MANAGER.md) for Diagnostics,
Apps, Installer and Settings.

Reference device: **Samsung Galaxy XR (SM-I610)**, Android 14, Snapdragon XR2+ Gen 2 (`SXR2230P`)
and Adreno 740. Capture uses read-only commands. Only confirmed **GXR Manager** actions change
device state.

## Contents

- [Device support](#device-support)
- [Capture profiles and overhead](#capture-profiles-and-overhead)
- [Output and data](#output-and-data)
- [Data sources](#data-sources)
- [Safety and fair runs](#safety-and-fair-runs)
- [Research and findings](#research-and-findings)

## Device support

**Samsung Galaxy XR (SM-I610) is the only tested and supported target.** The core recorder,
storage, UI, reports and generic `/proc` metrics are portable. The measurement schema and parsers
include Galaxy XR and Samsung-specific thermal paths, fan and panel sysfs, CPU/GPU/NPU layouts, and
Meta/Samsung XR logcat tags.

A **rooted Meta Quest Pro** may start and record, but is **not supported** out of the box. Root
(`su -c`) only helps with reads such as `/proc/<pid>/io`. It does not provide Samsung thermistor
paths, `sec_fan` paths, the XR2+ sensor layout or Meta-specific XR telemetry. Expect roughly
**40 to 55%** of the intended metrics to populate, with XR frame, controller, passthrough, camera
and thermal/fan/panel charts largely empty. Do not treat Quest Pro results as validated until a
device-specific profile and sanitized Quest logs and commands are added.

## Capture profiles and overhead

The UI exposes three presets and keeps individual options and interval overrides. **Cooldown
target** is a temperature in °C. The recorder waits until the selected cooldown sensor is at or
below it before starting. The sensor is selectable, with `AP` (application processor) as the
default. **Cooldown max wait** is in the advanced intervals section. `0` waits indefinitely.

| Profile | Defaults |
|---|---|
| **Standard** | Core 1 Hz poll, logcat, all non-kernel processes every 10 s, media every 30 s, battery/Wi-Fi/thermal every 5 s, radios every 30 s. No sensors, root or I/O. |
| **Detailed** | Standard plus sensors every 10 s, processes every 5 s, media every 10 s. |
| **Everything** | All sources, kernel threads, root fan and process disk I/O. State every 1 s, radios every 5 s, processes every 5 s and media every 10 s. |

**Approximate idle overhead on SM-I610**, measured from the device's `adbd` and `sh` processes.
These are ballpark values. Workload, root prompts and Wi-Fi traffic change them.

| Measurement | adbd | sh | combined |
|---|---:|---:|---:|
| Standard profile (logcat on) | ~4.5% | ~1.3% | **~5.8%** |
| Detailed (no logcat) | ~4.8% | ~1.0% | **~5.8%** |
| Everything profile | ~7.9% | ~1.3% | **~9.1%** |
| Previous all-on `idle-processes` capture | 7.07% | 1.33% | ~8.4% |

Rough incremental estimates over the fast 1 Hz core:

| Option | Approx. extra adbd+sh CPU |
|---|---:|
| Logcat | +0.1 to 0.4% |
| Non-kernel process snapshot, 10 s | ~2 to 3% |
| Process snapshot at 5 s | +1 to 2% over the 10 s form |
| Kernel threads | +0.2 to 0.6% |
| Per-process disk I/O (root) | +0.5 to 1.5% |
| Sensors every 5 s | +0.2 to 0.8% |
| Media/audio/display every 10 s vs 30 s | +0.1 to 0.3% |
| Root fan at state cadence (1 s in Everything) | +0.2 to 0.5% |

The fast poll does only cheap sysfs and `/proc` reads. Battery, Wi-Fi, thermal, radios, media,
sensors and processes have separate cadences. Slow samplers run off the 1 Hz writer path so they
cannot drop rows. The default Standard profile is expected to use about **5 to 6%** `adbd+sh` CPU on
an idle headset, versus roughly **9%** for Everything.

## Output and data

Each run is a directory under `runs/<label>/` with `data.csv`, `events.csv`, `procs.csv` and
`meta.json`. A comparison report is written to `reports/<a>_vs_<b>.html` as a self-contained
offline viewer with data, CSS, JavaScript and ECharts inlined.

Run names may use Unicode letters and digits plus spaces, `.`, `_` and `-`, up to 100 characters.
Path separators, Windows-invalid characters, reserved device names and trailing dots or spaces are
rejected. Recording refuses to overwrite an existing run name. Runs are stored only in this layout.
Existing results are not rewritten, and deleting or renaming a run is an explicit user action.

The [profiler data reference](PROFILER-DATA.md) documents the 235-column CSV schema (schema 12),
derived fields, the per-process file, the manifest and run metadata. Exact units and sources per
column are in `meta.json -> columns_meta` (`group`, `unit`, `kind` = poll/event/derived/meta,
`source`).

## Data sources

Capture combines a **logcat stream** and a **1 Hz poll**, plus slower samplers:

- **1 Hz poll**: sysfs and `/proc` for CPU/GPU, thermal zones, memory, disk and network, plus
  `dumpsys thermalservice`, battery and Wi-Fi state.
- **Logcat**: thermal and fan events, XR frame pacing, controllers, passthrough, camera heartbeats
  and other event-derived values.
- **Slower samplers**: media/display/audio, processes, sensors and radios.
- **Root-only reads**: fan RPM/PWM, active panel, calibration, per-process I/O and app data size.

The [profiler command reference](PROFILER-COMMANDS.md) lists the exact scripts and cadences.
[Shared commands and cadence](COMMANDS.md) gives a one-table overview.

## Safety and fair runs

- Recording, preview, diagnostics and report export are read-only. They use commands such as
  `cat`, `getprop`, `dumpsys`, `cmd wifi status`, `logcat` and `ps`.
- `--root` only runs read-only `su -c` reads. These cover fan RPM/PWM, active panel, measured
  IPD and calibration mtimes, approximate first-setup mtime, `/proc/<pid>/io`, and app data/cache
  size. It may trigger a root prompt.
- There are no `push`, `setprop` or sysfs writes in the profiler, and no thermalservice
  inject/override commands. **GXR Manager > Settings** has two rooted writes: **Disable performance
  optimization policy** and **Disable fixed Home Space Mode display rate**.
- **GXR Manager > Apps**, **Installer** and **Settings** are the mutating workflows. Package,
  install and setting actions require explicit confirmation in the local UI and the local API
  token. They are logged under `reports/apps/` and `reports/settings/`. Stock packages are removed
  for user 0 only, and the system image is not edited.
- Raw device captures are not stored in the repository. Add only sanitized excerpts under
  `docs/examples/`. Never commit serials, account names or Wi-Fi identifiers.
- Exported HTML redacts Wi-Fi SSID, BSSID, IP and serial fields. Full values remain only in local
  run files. Offline reports do not include GXR Manager tools.

For fair runs, unplug AC (charging adds heat), keep the workload and duration identical, and use
`--cooldown` so both runs start from the same temperature.

## Research and findings

Measurement findings, before/after thermal-mod comparisons and crash investigations are in the
[research and findings hub](gxr-findings/README.md). It defines the hardware-state labels, indexes
every topic and summarizes the key results.

- [`gxr-findings/`](gxr-findings/README.md) contains topic pages with a plain-language summary,
  tests, findings and details.
- [`PROFILER-COMMANDS.md`](PROFILER-COMMANDS.md) lists every capture command and polling cadence.
- [`examples/`](examples/) contains curated, sanitized snippets and device quirks worth citing.
