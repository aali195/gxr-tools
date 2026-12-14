# Headset commands and cadence

[Documentation home](README.md) | [Profiler guide](PROFILER.md) | [Profiler commands](PROFILER-COMMANDS.md) | [Manager commands](MANAGER-COMMANDS.md) | [Data reference](PROFILER-DATA.md) | [Findings](gxr-findings/README.md)

Recording, preview, diagnostics and report export use **read-only** commands. Privileged reads
use `su -c` only for root-only files. **GXR Manager > Apps**, **Installer** and **Settings** are
the only write workflows, and only after explicit confirmation. See
[profiler safety](PROFILER.md#safety-and-fair-runs) and
[device-change safety](MANAGER.md#device-change-safety).

Device: **Samsung Galaxy XR (SM-I610)**, Android 14, Snapdragon XR2+ Gen 2 (`SXR2230P`),
Adreno 740.

## Cadence at a glance

| When | What | Default rate | Root |
|---|---|---|---|
| Once per run | Device/build/panel/audio/KernelSU snapshot | Once | Only panel and `su -c id` |
| Once per run | Device clock baseline | Once | No |
| Start and end of run | Modes, hand tracking, controllers, passthrough, initial poll | Twice | Follows poll/fan setting |
| Continuous | `logcat -v time -T 1` event stream | Event-driven | No |
| Poll | Fast 1 Hz sysfs and `/proc` reads, with state and radios on slower cadences | `--interval` = 1 s | Fan section only with `--root` |
| Media | Decoder, display/HDR, audio and audio policy state | 30 s Standard, 10 s Detailed | No |
| Processes | CPU, RSS, GPU memory and UID network | 10 s Standard, 5 s Detailed | I/O with `--root --process-io` |
| Sensors | Android SensorService summary | `--sensors`: 10 s Detailed, 5 s Everything | No |

Rates derived from cumulative counters (disk and CPU) use deltas between polls. The first poll
seeds the baseline, so the first row has no rate. When `--cooldown` is set, GXR Profiler polls the
thermal HAL once per second until the selected cooldown sensor is at or below the target. Cooldown
polls are not written to the run. The sensor defaults to `AP` and is selectable in the UI or with
`--sensor`. `--cooldown-max-wait` or the UI advanced field stops waiting after N seconds. `0` means
no limit.

## Where the commands live

| Reference | Contents |
|---|---|
| [Profiler commands](PROFILER-COMMANDS.md) | 1 Hz poll script, logcat tags, recording cadence, media/display/audio, processes, sensors, start/end state, device snapshot and calibration reads. |
| [Manager commands](MANAGER-COMMANDS.md) | Diagnostics snapshot, Apps list and actions, Game Mode overrides, Settings command summary and root detail reads. |
| [Profiler data reference](PROFILER-DATA.md) | CSV columns, derived fields, per-process layout and manifest. |
| [Settings guide](SETTINGS.md) | Exact per-setting commands, defaults and warnings. |
| [Hidden ADB settings](HIDDEN_ADB_SETTINGS.md) | Research notes and unexposed keys. |

## Root requirement summary

| Data | Root needed? |
|---|---|
| All normal 1 Hz telemetry, logcat, media, process CPU/RSS/GPU/network, sensors | No |
| Fan RPM and PWM (`fan_*`) | Yes, `--root` |
| Per-process disk I/O (`io_*`) | Yes, `--root` plus `--process-io` |
| Active panel, LCD type and EDID | Yes, `--root` |
| Measured IPD and eye/face calibration file dates | Yes, `--root` |
| Approximate first setup date from user-settings mtimes | Yes, `--root` |
| App data and cache size (GXR Manager > Apps detail) | Yes, opt-in per package |
| `su -c id` manager confirmation | Yes, `--root` |
| Manufacture date, region, CSC, locale, boundary, current IPD and calibration status | No |
| All other device, build and panel variants | No |

`su -c` reads may trigger a KernelSU or Magisk prompt once. Recording, preview, diagnostics and
export do not change device state. GXR Manager > Apps, Installer and Settings are the exceptions.
They require explicit confirmation in the local UI and use the local API token.
