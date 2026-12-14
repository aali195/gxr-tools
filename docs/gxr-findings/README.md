# Research & findings

[Documentation home](../README.md) | [Profiler guide](../PROFILER.md) | [Commands](../COMMANDS.md) | [Exported reports](reports/README.md)

Measurement findings for the **Samsung Galaxy XR (SM-I610)**, collected with the read-only
recorder. Each topic page has a plain-language summary, tests and results, findings, then details.

## Hardware state

The label at the top of each page uses one of four values. Read it before comparing numbers.

| Label | Meaning |
|---|---|
| **STOCK** | Unmodified headset, runs before 2026-11-01. |
| **MODDED** | SoC thermal-modded headset (phase-change pads + copper shims), 2026-11-01 onward. |
| **MIXED** | Both: stock before 2026-11-01, modded after (including the in-between and after runs). |
| **REFERENCE** | Describes coverage, format or method, not one hardware state. |

Thermal status 4 was only observed on the stock unit. See
[thermal mod before/after](thermal-mod.md) for the paired stock-vs-modded tests.

## Findings index

| Topic | Covers |
|---|---|
| [Device identity & boundary](device.md) | build, region/CSC, manufacture, first setup, IPD/calibration, guardian |
| [Thermal, throttling & fan](thermal.md) | temperature sources, CPU caps, GPU clock, fan, throttle ladder |
| [Thermal mod before/after](thermal-mod.md) | phase-change pads + copper shims on the SoC: 7 paired tests, status-4 removal, performance gains and limits |
| [Thermal caps & fan steps](thermal-caps-fan.md) | AP/LRP/CPU/GPU roles, status thresholds, CPU/camera caps, fan curve, where limits were hit |
| [Power rails & battery drain](power.md) | rail voltage/current/power/energy, battery rate |
| [Cameras, perception & controllers](tracking.md) | CIB streams, service rates, hand tracking, controller state |
| [Display, media & passthrough](display-media.md) | decoders, HDR/color/bit depth, panel, passthrough |
| [Audio](audio.md) | speaker/mic paths, latency, spatializer, codecs |
| [Bluetooth & location](radios.md) | BLE-on quirk, A2DP, location modes |
| [Wi-Fi & standby](wifi.md) | throughput, link rate, RSSI and retries after standby |
| [Storage I/O](storage.md) | diskstats, pressure, per-process I/O |
| [CPU & memory](cpu-memory.md) | meminfo, zram/swap, per-core utilisation |
| [Power modes & battery](modes.md) | Battery Saver, hand tracking, battery/AC A/B |
| [Standby & wake](standby.md) | rest/standby recovery, short vs long gap, status-3 re-entry |
| [Root](root.md) | KernelSU reads, fan, calibration, limits |
| [Crash & soft-reboot logs](crash-logs.md) | crash/events/system buffers, dropbox, tombstones, exit-info, rescue/boot props, root/SELinux limits |
| [Measurement coverage](coverage.md) | captured, opt-in, available, unavailable |
| [Cross-run analysis](cross-run.md) | 35-run correlations: thermal stages, fan curve, HDR, Wi-Fi, passthrough, process load |
| [Process offenders](processes.md) | idle/active CPU, camera/perception cost, WiFi test client, YouTube/Chronolink, profiler overhead |
| [Background processes & debloat](debloat.md) | controller HAL, hand tracking, profiler overhead, package cleanup |
| [Home environments](home-environments.md) | Home discovery paths, twelve-name whitelist, downloadable APK/prefs format, signature check and preferences |
| [Home environment APK format](home-environment-format.md) | APK assets, descriptors, auto theme, 3D/IBL and effect support, deployment and rollback |
| [Foreground apps & activity events](foreground-apps.md) | event log tags, `dumpsys` foreground package, pause and exit behavior |

## Key findings

- **GPU clock is workload and display-state dependent, not fixed at 421 MHz.** Normal 72 Hz
  workloads cluster at 421 MHz, 90 Hz 8K HDR used 492-640 MHz, and post-HDR idle stayed at
  545 MHz. 8K HDR at 90 Hz is GPU-bound at 92-99% busy and about 70 fps against 90
  ([cross-run](cross-run.md)).
- **Thermal status 3 halves head and hand camera rates** from 60 to 30 fps after a 3-18 s lag,
  while display rate stays unchanged. The stage tracks LRP (status 4 at LRP >= 65 C), and the fan
  is a separate seven-step AP/GPU ladder ([cross-run](cross-run.md),
  [thermal caps and fan steps](thermal-caps-fan.md)).
- **The SoC thermal mod removed status 4 and cut loaded CPU mean by 7.8-14.9 C and GPU mean by
  5.3-10.1 C.** 8K HDR still reaches status 3 and fan 7, and the untouched WIFI and DDR hotspots
  remain hot ([thermal mod before/after](thermal-mod.md)).
- **No Wi-Fi thermal throttle is exposed at status 4.** WIFI has no HAL hot-throttling thresholds,
  and the only status-4 network run held ~498 Mbps with zero drops/errors. Throughput stayed near
  1.27 Gbps after standby and reached ~2.17 Gbps at best ([thermal mod before/after](thermal-mod.md#status-4-and-wi-fi),
  [Wi-Fi and standby](wifi.md)).
- **Process load is broader than the foreground app.** SystemUI and SurfaceFlinger are the active
  XR baseline, camera provider and perceptionhost dominate passthrough, and the controller HAL is
  the biggest reducible CPU cost at ~27-35% when controllers are active and 0% when idle
  ([processes](processes.md), [debloat](debloat.md)).
- **Power saving changes display and camera rates, not CPU caps.** Low or critical battery added no
  battery-specific throttle, and disabling hand tracking is a suspend rather than a teardown
  ([Power modes and battery](modes.md)).
- **An immediate standby wake starts cold.** After about 18 min on a desk the headset started at
  status 0 and AP 45 C, then reached status 3 only after 277 s ([standby and wake](standby.md)).
- **The power-rail monitor is a shell-readable 15 V rail, not battery power.** Rail 2 reads zero,
  and battery voltage, current and power remain `0` ([power rails](power.md)).
- **The 2026-11-17 Beat Saber soft reboots were SystemUI HWUI animation races**, not thermal or
  hardware faults. The headset was hot at status 3 but did not reach status 4
  ([crash logs](crash-logs.md),
  [report](reports/soft-reboots/2026-11-17-systemui-hwui-beatsaber.md)).
- **Home has a root-only downloadable-environment path that bypasses the twelve-name whitelist.**
  A data-only APK in Home's private `apk/` directory plus a `server_data` entry allows custom
  homes without installing packages ([home environments](home-environments.md)).

## Exported reports

Dated, sanitized HTML comparisons and investigation notes are indexed in
[reports/](reports/README.md).
