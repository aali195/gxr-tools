# GXR Profiler data reference

[Documentation home](README.md) | [Profiler guide](PROFILER.md) | [Capture commands](PROFILER-COMMANDS.md) | [Research and findings](gxr-findings/README.md)

This page documents the files a run writes, the CSV schema, derived fields, the per-process file
and the manifest. The [profiler guide](PROFILER.md) covers capture profiles, overhead and safety.

## Run directory

Each new run is a directory:

```text
runs/<label>/data.csv       wide 1 Hz rows (one column per metric)
runs/<label>/events.csv     parsed logcat events (audit trail)
runs/<label>/procs.csv      per-process snapshots, only with --processes
runs/<label>/meta.json      manifest: schema/tool version, features, start/end state, column metadata
reports/<a>_vs_<b>.html     self-contained offline viewer (data + CSS/JS + ECharts inlined)
```

Run names may use Unicode letters and digits plus spaces, `.`, `_` and `-`, up to 100 characters.
Path separators, Windows-invalid characters, reserved device names and trailing dots or spaces are
rejected. Recording refuses to overwrite an existing run name.

**Why wide CSV.** One row per second loads easily in pandas and plots directly. Event-derived
values are forward-filled into the row with the last known value. Raw parsed events stay in
`events.csv`.

## Wide CSV schema

The CSV has 235 columns in schema 12. Groups:

- `meta`: `ts_host` (epoch), `ts_dev`, `elapsed_s`, `poll_ok` (0/1 for poll success).
- `thermal`: `t_*` temperatures (C), `thermal_status`, `thermal_max_sev`, `sec_*` (C),
  `ddr_temp` (C), `video_temp`, `camera0/1_temp`, plus `aoss*`, `cpuss*` and `rawcpu_*` extras.
- `power`: `max_ch1_voltage` (V), `max_ch1_current` (A), `max_ch1_power` (W). Extra for energy:
  `max_ch1_energy_wh`.
- `battery`: `batt_temp` (C), `batt_level` (%), `batt_drain_pct_h` (%/h), `batt_status`,
  `batt_ac`, `batt_usb`.
- `cpu`: `f_cpu0..5`, `cpu_util0..5` (%), `cpu_max0/2` (kHz), `dcvsh_*` (kHz).
- `gpu`: `g_clock` (MHz), `g_busy` (%), `g_busy_num/den`, `g_temp` (C), `g_throttling`.
- `fan`: `fan_step`, `fan_rpm`, `fan_rpm2` (rpm), `fan_pwm` (`--root`).
- `xr` and `display`: `xr_fps`, `xr_target` (Hz), `xr_drops`, `xr_cpu/gpu/ram` (fractions),
  `disp_hz`, `psm`, `disp_brightness`, `disp_sdr_brightness` (0-1), `hdr_active` (0/1),
  `disp_bit_depth` (8/10), `disp_color_mode` (NATIVE/SRGB/DISPLAY_P3), `passthrough` (0/1),
  `passthrough_mode` (Home / Window / SpatialApi / Disabled / ...).
- `media` (always on): `media_active` (current video-decoder allocation), `media_poll_ok` (fresh
  media/audio/display sample), `media_codec` / `media_codecs` (for example
  `c2.qti.av1.decoder`), `media_app`, `media_mime`, `media_w/h` (px), `media_profile`,
  `media_bit_depth` (8/10), `media_hdr_format`, `media_hw_dec`, `media_sw_dec` (0/1). Active
  decoder name and resolution come from `media.resource_manager`. `media.metrics` is only the last
  completed or flushed session. Encoders are excluded. HDR output comes from visible SurfaceFlinger
  layers. Stream HDR format remains separate.
- `audio` (always on): `audio_out_*` (device, format, bits, channels, rate, volume, mute,
  underruns, write latency, active), `audio_in_*` (device, format, bits, channels, rate, source,
  active), `audio_mic_mute`, `audio_players`, `audio_app`, and `audio_codec*` (component, MIME,
  app, rate, channels, age).
- `camera`: `cam_*_fps`, `irled_fps`, `cib_*_{fps,hz}`.
- `radio` (state/radio cadence: 30 s Standard, 5 s Everything): `bt_on`, `bt_state`,
  `loc_enabled`, `loc_mode` / `loc_mode_name`, `loc_providers`.
- `controller`: `ctrl_left/right_connected`, `ctrl_left/right_track`,
  `ctrl_left/right_battery` (%), `ctrl_active`.
- `storage` (I/O at 1 Hz, `df` usage at radio cadence): `disk_read_mbps`, `disk_write_mbps`,
  `disk_read_iops`, `disk_write_iops`, `disk_busy_pct`, `disk_io_latency_ms`,
  `disk_io_pressure_some` / `_full`, `disk_total_gb`, `disk_free_gb`, `disk_used_pct`.
- `sensors` (`--sensors`): `sensors_*`, `sensor_rate_*`, `sensor_max_hz`.
- `system` and `network`: `load*`, `procs_*`, `mem_*` (kB), `swap_*`, `mem_pressure_*`,
  `zram_used_mb`, `wifi_*` (link speeds, actual Rx/Tx Mbps, packet/retry/loss rates, drops/errors).

## Derived and device fields

**Calibration metadata.** With `--root`, a read-only `su -c` command reads the OpenXR calibration
files under `/data/vendor/openpx`: measured IPD plus eye and face calibration file timestamps. It
also uses the earliest user-settings file timestamp as an approximate first-setup date. Without
root, the current rendering IPD and calibration status are still read where available.
Guardian/boundary state comes read-only from Android secure and system settings. The manufacture
date comes from `ril.manufacturedate`.

**Media and display (always on).** `dumpsys media.metrics` supplies the most recent video codec
session: component, MIME, resolution, profile and HDR format. `c2.qti.*` and `OMX.qcom.*` count as
hardware. `c2.android.*` and `OMX.google.*` count as software. Brightness comes from
`dumpsys display`. `hdr_active` is set when a visible SurfaceFlinger layer reports an HDR
dataspace. It is independent of `media_hdr_format`, which describes the last completed stream.
`disp_bit_depth` and `disp_color_mode` come from visible SurfaceFlinger layer formats and the
current color mode. `media_bit_depth` is inferred from the codec profile, for example HEVC Main10,
AV1 Main10, VP9 Profile 2 or 3, and AVC High10. Sampled every 30 s by default, or 10 s in Detailed
and Everything.

**Audio (always on).** `dumpsys audio` gives the focus app, active player count, music volume,
mute state and mic mute. `dumpsys media.audio_flinger` gives the active output and input thread:
device, PCM format, sample rate, channels, underruns and write latency. `dumpsys media.audio_policy`
supplies the one-time device capabilities: speaker formats and rates, built-in and rear mics.
`media.metrics` audio codec records add the source codec, with `audio_codec_age_s` so the UI only
shows a codec seen in the last 5 minutes. Audio and media fields that are idle or whose poll failed
are shown as last-seen and visually muted.

**Radios (30 s Standard, 5 s Everything).** Bluetooth comes from
`settings get global bluetooth_on` plus `dumpsys bluetooth_manager` (`enabled` and the adapter
`state`), because `cmd bluetooth_manager get-state` is not implemented on this build. Location
comes from `settings secure location_mode` (0=off, 1=device only, 2=battery saving, 3=high
accuracy), `settings secure location_providers_allowed`, and `cmd location is-location-enabled`.
Bluetooth and location are shown in **Modes & input** and kept in the CSV, but are intentionally
not plotted. Slow, near-binary or usually-zero extras live under **Extra** (Cameras (raw), Media
and display, Audio, Controllers, Passthrough, Raw thermal) so the main performance graphs stay
focused.

**Controllers (event-derived).** Samsung XR emits connection and battery state in `SXRC_TSVC`,
pose status in `SXRC_POSE`, and `CpmInput` start and stop tracking events. GXR Profiler records
per-side connection, tracking and battery, plus `ctrl_active`. It adds a **controllers** or
**no-controllers** run badge (shown only when active) and a **Modes & input** row alongside hands.

**Passthrough.** `PassthroughStateManager` reports the current requested mode (`Home`, `Window`,
`SpatialApi`, `Disabled`, `Lockscreen`, and others). `dumpsys cpm` exposes `passthroughRunning`.
GXR Profiler records `passthrough` and `passthrough_mode`, seeds them at run start, follows mode
changes from logcat, and adds a **passthrough** badge when passthrough is active.

**Storage I/O (1 Hz counters, `df` at radio cadence).** `/proc/diskstats` is aggregated over whole
block devices (`sd*`, `mmcblk*`, `nvme*n*`, `vd*`, `xvd*`). Partitions, `dm-*`, `loop*` and
`zram*` are excluded. Sectors are converted at 512 B. Throughput, IOPS, busy and latency are
deltas between polls. `/proc/pressure/io` adds PSI `some` and `full` avg10 when the kernel exposes
it. `df -k /data` adds total, free and used percentage.

**Memory and CPU (1 Hz).** `/proc/meminfo` supplies total, used (`total - available`), cached,
available and swap totals with percentages. `/proc/pressure/memory` adds PSI `some` and `full`.
`/sys/block/zram0/mm_stat` adds the zram memory footprint. `/proc/stat` provides per-core CPU
utilisation from idle and total deltas, plus the runnable-task count. DDR temperature comes from
the kernel `ddr` thermal zone (`/sys/class/thermal/thermal_zone15/temp`, with a fallback lookup
by zone type). It is shell-readable and not part of the thermal HAL named set.

**Extra raw thermals (1 Hz).** The poll also reads selected raw thermal zones by `type`: `video`,
`camera-0/1`, `aoss-0/1`, `cpuss-0/1`, and the 12 `cpu-*` cluster and core zones. The raw CPU and
AOSS/CPUSS zones are shown under **Extra -> Raw thermal**.

**Power rail (1 Hz).** `/sys/class/sec/max34427/all_ch1` exposes current, power and voltage for an
unlabeled rail. The UI calls it **Power rail 1**. GXR Profiler records those values under `power`.
This is not battery or SoC power. The rail label is not exposed in sysfs. The profiler also
integrates rail power into cumulative `max_ch1_energy_wh` under **Power & battery**. Rail 2 was
always zero on this unit and is not stored. The MAX34427 accumulator registers are not recorded
because they reset or roll and are not reliable cumulative counters.

**Battery (state cadence).** `dumpsys battery` supplies level, temperature, AC/USB state and
status. `batt_drain_pct_h` is a rolling 5 min level slope, with positive values meaning
discharging. The battery and rail charts and state table are under **Power & battery**.

**Display units.** The CSV keeps base units for analysis (kHz, kB, fractions, 0-1). The web UI and
static report convert for readability: CPU frequencies in **MHz**, memory in **GB**, utilisation
and brightness in **%**, audio sample rates in **kHz**, temperatures in **°C**, frame rates in
**fps**, and latency in **ms**. Units are shown in table headers and chart axes.

Exact unit and source per column is in `meta.json -> columns_meta` (`group`, `unit`, `kind` =
poll/event/derived/meta, `source`).

## Per-process file

With `--processes`, `procs.csv` is long format, sampled every `--processes-interval`:

```text
ts_host, ts_dev, elapsed_s, pid, ppid, uid, name, kind, package, pkg_system,
cpu_pct, cpu_now_pct, cpu_time_s, rss_kb, gpu_mem_kb,
io_read_bytes, io_write_bytes, io_read_bps, io_write_bps,
net_rx_bytes, net_tx_bytes, net_rx_bps, net_tx_bps,
state, threads, oom_adj, oom_class
```

- By default all **non-kernel processes** are captured. Use `--processes-kernel` to include kernel
  threads. `--processes-top N` caps the list for a smaller file, and `0` captures all processes.
- `cpu_pct` is the ~5-minute `dumpsys cpuinfo` value for top entries only. `cpu_now_pct` is the
  interval delta from `/proc/<pid>/stat` on a per-core scale, where 100 equals one core, so every
  process gets a current CPU value. `cpu_time_s` is cumulative CPU time. `rss_kb` comes from `ps`.
  `gpu_mem_kb` is GPU memory per PID, not utilisation.
- `kind` is `kernel`, `system`, `app`, `isolated` or `unknown`. `package` and `pkg_system` map the
  process to an installed package when possible (`pm list packages -U/-s`), so system apps can be
  separated from normal apps. `oom_adj` and `oom_class` (`system`, `foreground`, `visible`,
  `perceptible`, `background`, `cached`) come from `/proc/<pid>/oom_score_adj`.
- `state` (`R/S/D/Z/T/I`), `threads` and `ppid` come from `/proc/<pid>/stat`.
- `io_*_bytes` are cumulative `/proc/<pid>/io` counters. `io_*_bps` are deltas between snapshots.
  Both are only populated with `--root --processes`, because the kernel restricts
  `/proc/<pid>/io`.
- `net_rx/tx_bytes` are **per-UID cumulative** values from `dumpsys netstats`, and
  `net_rx/tx_bps` are deltas. Rows sharing a UID repeat the same network value. Network is not
  available per PID.
- Process rows are stored per PID, so two processes with the same name remain distinct. Across
  snapshots the viewer aggregates by PID. Old top-N runs naturally contain fewer rows.
- The Processes tab loads the full list, supports client-side sorting and filtering, and includes
  the selected-process timeline. Exported HTML embeds those series and works offline.

## Manifest

`meta.json` uses this layout:

```text
schema_version, tool_version, label, started, recording_started, ended,
duration_s, duration_actual_s, rows, columns,
features {logcat, root_fan, sensors, sensors_interval_s,
          processes, processes_interval_s, processes_top, processes_kernel, process_io,
          media_interval_s, state_interval_s, radio_interval_s, profile},
start_state / end_state {low_power, hand_tracking_active, batt_ac, batt_level,
                          batt_temp, ddr_temp, thermal_status, psm/disp_hz when available},
device_model, android, platform, wifi_ssid, cooldown_sensor, cooldown_below, cooldown_max_wait,
notes, columns_meta,
device_info   # one-time device/build/region/manufacture/setup/panel/display/audio/Wi-Fi/root/calibration/boundary snapshot
```

**Run format.** Runs are stored only in the `runs/<label>/` directory layout. Existing results are
not rewritten. Deleting or renaming a run is an explicit user action.
