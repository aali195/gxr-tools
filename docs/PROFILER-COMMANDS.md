# GXR Profiler commands and sources

[Documentation home](README.md) | [Profiler guide](PROFILER.md) | [Shared cadence](COMMANDS.md) | [Data reference](PROFILER-DATA.md) | [Manager commands](MANAGER-COMMANDS.md)

Recording uses read-only commands. Privileged reads use `su -c` for root-only files. The
[profiler guide](PROFILER.md) covers safety and fair runs. The
[shared command summary](COMMANDS.md) gives a cadence overview and root requirement table.

Device: **Samsung Galaxy XR (SM-I610)**, Android 14, Snapdragon XR2+ Gen 2 (`SXR2230P`),
Adreno 740.

## Contents

- [1 Hz poll](#1-hz-poll)
- [Continuous logcat stream](#continuous-logcat-stream)
- [Recording cadence](#recording-cadence)
- [Media, display and audio](#media-display-and-audio)
- [Per-process snapshot](#per-process-snapshot)
- [Android sensor-service summary](#android-sensor-service-summary)
- [Start and end session state](#start-and-end-session-state)
- [One-time device and build snapshot](#one-time-device-and-build-snapshot)

## 1 Hz poll

Started with `--interval`, default 1 s. The exact poll script is built in
[`gxr_tools/core/poller.py`](../gxr_tools/core/poller.py):

```sh
echo '###FREQ'
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq 2>/dev/null
echo '###PMAX'
cat /sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq 2>/dev/null
cat /sys/devices/system/cpu/cpufreq/policy2/scaling_max_freq 2>/dev/null
echo '###GCLK'
cat /sys/class/kgsl/kgsl-3d0/clock_mhz 2>/dev/null
echo '###GBUSY'
cat /sys/class/kgsl/kgsl-3d0/gpu_busy_percentage 2>/dev/null
echo '###GBUSYN'
cat /sys/class/kgsl/kgsl-3d0/gpubusy 2>/dev/null
echo '###GTMP'
cat /sys/class/kgsl/kgsl-3d0/temp 2>/dev/null
echo '###GTHR'
cat /sys/class/kgsl/kgsl-3d0/throttling 2>/dev/null
echo '###SEC'
cat /sys/class/sec/sec-ap-thermistor/temperature 2>/dev/null
cat /sys/class/sec/sec-lp-thermistor/temperature 2>/dev/null
cat /sys/class/sec/sec-wf-thermistor/temperature 2>/dev/null
echo '###DDR'
if [ "$(cat /sys/class/thermal/thermal_zone15/type 2>/dev/null)" = ddr ]; then
  cat /sys/class/thermal/thermal_zone15/temp 2>/dev/null
else
  p=$(grep -l "^ddr$" /sys/class/thermal/thermal_zone*/type 2>/dev/null | head -n1)
  [ -n "$p" ] && cat "${p%type}temp" 2>/dev/null
fi
echo '###ZONES'
for z in /sys/class/thermal/thermal_zone*; do
  t=
  read -r t < "$z/type" 2>/dev/null
  [ -n "$t" ] || continue
  case "$t" in
    video|camera-0|camera-1|aoss-0|aoss-1|cpuss-0|cpuss-1|cpu-0-*|cpu-1-*)
      v=
      read -r v < "$z/temp" 2>/dev/null
      echo "$t $v"
      ;;
  esac
done
echo '###MAX'
printf 'ch1 '; cat /sys/class/sec/max34427/all_ch1 2>/dev/null
echo '###LOAD'
cat /proc/loadavg 2>/dev/null
echo '###MEM'
grep -E '^(MemTotal|MemFree|MemAvailable|Cached|SwapTotal|SwapFree):' /proc/meminfo 2>/dev/null
echo '###STAT'
grep -E '^cpu|^procs_running' /proc/stat 2>/dev/null
echo '###PRESSURE_MEM'
cat /proc/pressure/memory 2>/dev/null
echo '###ZRAM'
cat /sys/block/zram0/mm_stat 2>/dev/null
echo '###DF'
df -k /data 2>/dev/null | tail -n 1
echo '###BATT'
dumpsys battery 2>/dev/null
echo '###WIFI'
cmd wifi status 2>/dev/null
echo '###NETDEV'
cat /proc/net/dev 2>/dev/null
echo '###BT'
settings get global bluetooth_on 2>/dev/null
dumpsys bluetooth_manager 2>/dev/null | grep -m2 -E '^  enabled:|^  state:'
echo '###LOC'
settings get secure location_mode 2>/dev/null
settings get secure location_providers_allowed 2>/dev/null
cmd location is-location-enabled 2>/dev/null
echo '###DISK'
cat /proc/diskstats 2>/dev/null
cat /proc/pressure/io 2>/dev/null
echo '###THERM'
dumpsys thermalservice 2>/dev/null
echo '###END'
```

With `--root`, this fan block is inserted before `###END`:

```sh
echo '###FAN'
su -c 'cat /sys/class/sec_fan/fan/curr_rpm; cat /sys/class/sec_fan/fan/curr_rpm2; cat /sys/class/sec_fan/fan/get_status' 2>/dev/null
```

### Poll section to data

| Section | Data produced |
|---|---|
| `FREQ` | `f_cpu0..5` (kHz) |
| `PMAX` | `cpu_max0`, `cpu_max2` (kHz) |
| `GCLK` | `g_clock` (MHz) |
| `GBUSY`, `GBUSYN` | `g_busy` (%), `g_busy_num` and `g_busy_den` |
| `GTMP`, `GTHR` | `g_temp` (°C), `g_throttling` |
| `SEC` | `sec_ap`, `sec_lp`, `sec_wf` (°C) |
| `DDR` | `ddr_temp` (°C, kernel `ddr` thermal zone) |
| `ZONES` | `video_temp`, `camera0/1_temp`, `aoss0/1_temp`, `cpuss0/1_temp`, `rawcpu_*_temp` (°C) |
| `MAX` | `max_ch1_voltage` (V), `max_ch1_current` (A), `max_ch1_power` (W), derived `max_ch1_energy_wh` |
| `LOAD` | `load1/5/15`, `procs_running`, `procs_total` |
| `MEM` | `mem_total`, `mem_used`, `mem_cached`, `mem_available`, `mem_free`, `mem_used_pct`, `swap_total`, `swap_used`, `swap_free`, `swap_used_pct` |
| `STAT` | `cpu_util0..5` (delta), `procs_running` |
| `PRESSURE_MEM` | `mem_pressure_some`, `mem_pressure_full` (PSI avg10) |
| `ZRAM` | `zram_used_mb` |
| `DF` | `disk_total_gb`, `disk_free_gb`, `disk_used_pct` |
| `BATT` | `batt_level`, `batt_temp`, `batt_status`, `batt_ac`, `batt_usb`, derived `batt_drain_pct_h` |
| `WIFI` | `wifi_tx`, `wifi_rx` (link speeds), `wifi_rssi`, `wifi_freq`, `wifi_std`, `wifi_max_tx/rx`, cumulative counters, and per-second `wifi_tx_pps`, `wifi_rx_pps`, `wifi_retry_pps`, `wifi_retry_pct`, `wifi_lost_pps` |
| `NETDEV` | `wifi_rx_mbps`, `wifi_tx_mbps` (wlan0 byte deltas), and cumulative `wifi_rx/tx_drops`, `wifi_rx/tx_errors` |
| `BT` | `bt_on`, `bt_state` |
| `LOC` | `loc_enabled`, `loc_mode`, `loc_mode_name`, `loc_providers` |
| `DISK` | `disk_read_mbps`, `disk_write_mbps`, `disk_read_iops`, `disk_write_iops`, `disk_busy_pct`, `disk_io_latency_ms`, `disk_io_pressure_some/full` |
| `THERM` | `t_*` temperatures, `thermal_status`, `thermal_max_sev` |
| `FAN` (`--root`) | `fan_rpm`, `fan_rpm2`, `fan_pwm` |

Poll notes:

- `/proc/stat` and `/proc/diskstats` counters are cumulative. GXR Profiler records deltas between
  polls for utilisation, throughput, IOPS, busy and latency.
- `dumpsys thermalservice` is the primary named-temperature source. The raw `ZONES` scan adds
  video, camera, AOSS/CPUSS and CPU zones missing from the HAL set. DDR is read from the kernel
  `ddr` zone, with a fallback lookup by zone type.
- `MAX` reads the unlabeled MAX34427 rail as **Power rail 1**, not battery or SoC power.
  `max_ch1_energy_wh` is integrated from those samples. Rail 2 and the rolling `acc` registers are
  not recorded.
- Poll timeout is 8 s. A normal poll completes well under 1 s.
- `wifi_rx_mbps` and `wifi_tx_mbps` are actual wlan0 interface throughput, not negotiated link
  speed.
- Android exposes no direct RTT. `cmd wifi status` retry and lost-packet rates are the available
  loss and latency proxies.

## Continuous logcat stream

Started with `logcat -v time -T 1` unless `--no-logcat` is passed:

```sh
logcat -v time -T 1
```

GXR Profiler filters in Python because `logcat -s` misses colon tags such as
`SSRM:Temperature` and `-e` matches messages rather than tags.

| Source tag or message | Data |
|---|---|
| `DynamicPolicyManager` JSON | `thermal_status`, `xr_fps`, `xr_target`, `xr_drops`, `xr_cpu`, `xr_gpu`, `xr_ram`, `disp_hz`, `psm` |
| `thermal_changed` | Temperature and severity (`t_*`, `sev_*`) on threshold crossings |
| `SSRM:Temperature` / `SSRM:S` | Supplementary temperatures |
| `SSRM:w` | `fan_step` |
| `ThermalManagerService` | Dcvsh CPU caps (`dcvsh_0/2_limit`, `dcvsh_0/2_max`) |
| `XrHeartbeat` messages | `cam_eye_fps`, `cam_head_fps`, `cam_hand_fps` |
| `[CIB]` messages | Raw camera stream rates (`cib_*_{fps,hz}`) |
| `IRLedController` tag | `irled_fps`, `irled_lux`, `irled_brightness`, `irled_state` |
| `QVRIRLedWriter` tag | `irled_on` |
| `SXRC_TSVC` | Controller connection, battery, firmware, triggers, grip and sticks |
| `SXRC_POSE` | Per-controller pose status and quality to tracking |
| `CpmInput` | Controller start and stop tracking |
| `PassthroughStateManager` | Passthrough requested mode to `passthrough`, `passthrough_mode` |

### IR illuminator and ambient light

- `IRLedController` logs a status line every 5 s with `fps`, `lastIrLedBrightness`, and
  `flickerSensorLux` from the STK6D2X rear ALS.
- `/vendor/etc/sxr/irled_control_config.json` sets `lux < 2` to brightness 60 and `lux < 7` to 50.
  The bands exit at `>= 6` and `>= 8` for 200 ms. No matching band means brightness 0.
- `QVRIRLedWriter::start/stop` shows whether the emitters are emitting. A worn headset in a bright
  room can have the controller running with the writer stopped.
- `IRLedController` suspends about 8 to 10 s after an off-body screen-off.
- The ALS sysfs path (`/sys/class/sensors/als_rear/lux`) is root-only under SELinux and invalid
  while asleep (`als_enable=0`). Logcat is the non-root source.

Logcat is **event-driven**, not a fixed poll. Thermal and fan events are also written to
`<run>.events.csv`. Other values are folded into the next 1 Hz row.

## Recording cadence

The recorder uses a **fast 1 Hz** shell containing only cheap sysfs and `/proc` reads. Slow
sections run separately and are merged into every 1 Hz row:

- **State**: battery, Wi-Fi status, thermal service and fan with `--root`. Standard 5 s.
- **Radio**: Bluetooth, location and disk-free. Standard 30 s.
- **Media/audio/display**: 30 s Standard, 10 s Detailed and Everything.
- **Sensors**: off in Standard, 10 s in Detailed, 5 s in Everything.
- **Processes**: 10 s Standard, 5 s Detailed and Everything. Non-kernel by default.
- **Everything**: state 1 s, radios 5 s, root fan, kernel threads and process I/O.

The combined command above is also used for start/end state and cooldown sampling. Older runs keep
their original cadence.

## Media, display and audio

Always on. Sampled every 30 s in Standard, and every 10 s in Detailed and Everything:

```sh
echo '###MEDIA'
dumpsys media.metrics 2>/dev/null | grep -E 'android.media.mediacodec.mode=(video|audio)' | tail -20

echo '###DISPLAY'
dumpsys display 2>/dev/null | grep -E 'Display Brightness=|Display SdrBrightness=|mBrightnessState='

echo '###SFHDR'
dumpsys SurfaceFlinger 2>/dev/null | grep -oE 'dataspace=[A-Za-z0-9_]+|format: *[A-Z0-9_]+|Current color mode:.*' | sort -u

echo '###AUDIO'
dumpsys audio 2>/dev/null

echo '###FLINGER'
dumpsys media.audio_flinger 2>/dev/null | grep -E '^(Output|Input) thread|^[[:space:]]+(Standby:|Sample rate:|HAL format:|Channel count:|Output devices:|Input device:|Audio source:|Master volume:|Master mute:|Normal mixer raw underrun counters:|Threadloop write latency stats:|Process time ms stats:|Timestamp stats:|[0-9]+ Tracks of which)'
```

| Section | Data |
|---|---|
| `MEDIA` | `media_codec`, `media_codecs`, `media_app`, `media_mime`, resolution, profile, bit depth, HDR format, hardware/software, audio codec name/MIME/app/rate/channels/age |
| `DISPLAY` | `disp_brightness`, `disp_sdr_brightness` |
| `SFHDR` | `hdr_active`, `disp_bit_depth`, `disp_color_mode` |
| `AUDIO` | Audio app, active players, volume, mute, mic mute |
| `FLINGER` | Active output/input thread, device, format, bits, channels, rate, underruns, write latency |

Timeout: 25 s. No root.

## Per-process snapshot

Enabled by `--processes`, default every 10 s. Base script:

```sh
echo '###CPUINFO'; dumpsys cpuinfo
echo '###PS'; ps -A -o PID,UID,RSS,NAME
echo '###STAT'; grep -H '' /proc/[0-9]*/stat 2>/dev/null
echo '###OOM'; grep -H '' /proc/[0-9]*/oom_score_adj 2>/dev/null
echo '###GPUMEM'; dumpsys gpu | sed -n '/Memory snapshot for GPU/,/driverPackageName/p'
echo '###NET'; dumpsys netstats
```

Package map, loaded once per recording:

```sh
echo '###PKGS'; pm list packages -U
echo '###SYSPKGS'; pm list packages -s
```

Root-only per-process I/O at the same interval, only with `--root --process-io`:

```sh
su -c 'echo "###IO"; grep -H -E "^(read_bytes|write_bytes):" /proc/[0-9]*/io 2>/dev/null'
```

| Source | Data |
|---|---|
| `dumpsys cpuinfo` | `cpu_pct`, process name (~5 min sliding window) |
| `ps` | `uid`, `rss_kb`, process name |
| `/proc/<pid>/stat` | `cpu_now_pct` (interval delta), `cpu_time_s`, `ppid`, `state`, `threads` |
| `/proc/<pid>/oom_score_adj` | `oom_adj`, `oom_class` |
| `pm list packages -U` / `-s` | `package`, `pkg_system`, process `kind` |
| `dumpsys gpu` | `gpu_mem_kb` per PID |
| `dumpsys netstats` | `net_rx_bytes`, `net_tx_bytes` per UID (cumulative), plus `net_*_bps` deltas |
| `/proc/<pid>/io` (`--root --process-io`) | `io_read_bytes`, `io_write_bytes`, `io_read_bps`, `io_write_bps` |

By default the capture includes all **non-kernel** processes. `--processes-kernel` adds kernel
threads. `--processes-top N` caps the captured list, and `0` captures all. Timeout is 14 s for the
base snapshot and 10 s for root I/O. Network remains per UID, so processes sharing a UID show the
same value.

## Android sensor-service summary

Enabled by `--sensors`, every 10 s in Detailed and every 5 s in Everything:

```sh
dumpsys sensorservice
```

Writes `sensors_total`, `sensors_running`, `sensors_disabled_clients`, `sensors_active`,
`sensor_conns`, `sensor_rate_min_ms`, `sensor_rate_max_ms` and `sensor_max_hz`. XR IMUs bypass
Android SensorService, so this usually reflects only Android sensor clients such as offbody.

## Start and end session state

Runs twice per run. Commands are in
[`gxr_tools/profiler/capture/session.py`](../gxr_tools/profiler/capture/session.py):

```sh
settings get global low_power
dumpsys com.google.xr.frameworks.perception.IPerceptionLifecycleManager/default
logcat -d -s SXRC_TSVC CpmInput SXRC_POSE 2>/dev/null | grep -E 'updateDeviceState|tracking for hand_controller|Contr\['
logcat -d -s PassthroughStateManager 2>/dev/null | tail -n 1
```

Fallback for passthrough if there is no logcat state:

```sh
dumpsys cpm 2>/dev/null | grep -A6 'XrPassthroughController:'
```

The recorder also runs one normal poll and seeds `psm`, `disp_hz`, `batt_ac`, `batt_level`,
`batt_temp` and `thermal_status`. The resulting start and end state includes `low_power`,
`hand_tracking_active`, controller connection, battery and tracking, `passthrough` and
`passthrough_mode`.

Device-clock baseline, once before logcat:

```sh
date +'%m-%d %H:%M:%S'
```

## One-time device and build snapshot

Properties:

```sh
getprop
```

Main snapshot script:

```sh
echo '###UNAME'; uname -a
echo '###MEM'; grep MemTotal /proc/meminfo
echo '###DF'; df -h /data
echo '###GPU'; cat /sys/class/kgsl/kgsl-3d0/gpu_model; echo
cat /sys/class/kgsl/kgsl-3d0/max_gpuclk; echo
cat /sys/class/kgsl/kgsl-3d0/gpu_available_frequencies; echo
echo '###DISPLAY'; dumpsys display 2>/dev/null | grep -m2 -E 'DisplayDeviceInfo|mActiveSfDisplayMode'
echo '###BATTERY'; dumpsys battery
echo '###WIFI'; cmd wifi status 2>/dev/null | head -6
echo '###IP'; ip -4 addr show wlan0 2>/dev/null
echo '###SELINUX'; getenforce
echo '###THERMAL'; dumpsys thermalservice 2>/dev/null | grep -m1 -iE 'ThermalHAL'
```

Additional one-time snapshot commands:

```sh
ls /vendor/etc/display
dumpsys media.audio_policy
getprop ril.manufacturedate
getprop mdc.country_code
getprop mdc.countryiso_code
getprop ro.csc.sales_code
getprop persist.sys.locale
dumpsys cpm 2>/dev/null | grep -A1 'IPD Data'
settings get system eye_tracking_calibration_needed
settings get system user_eye_calibration_status
settings get system user_face_calibration_in_progress
echo '@@SECURE'; settings list secure | grep '^guardian_'
echo '@@SYSTEM'; settings list system | grep -E '^guardian_|^toggle_guardian'
```

`getprop` already includes the manufacture and region properties. `ril.manufacturedate` is
`YYYYMMDD`. Region uses `mdc.country_code` and `mdc.countryiso_code`, CSC uses
`ro.csc.sales_code`, and locale uses `persist.sys.locale`. Most `guardian_*` keys are secure,
while `guardian_radius` and `toggle_guardian` are system settings.

Root-only calibration and first-setup timestamps (`--root`, read-only):

```sh
su -c 'echo @@IPD; cat /data/vendor/openpx/calibration/records/ipd.textproto 2>/dev/null; \
echo @@EYE_MTIME; stat -c %Y /data/vendor/openpx/eye_tracking/eye_tracking_calibration.bin 2>/dev/null; \
echo @@FACE_MTIME; stat -c %Y /data/vendor/openpx/face_tracking/face_tracking_calibration.pb 2>/dev/null; \
echo @@IPD_MTIME; stat -c %Y /data/vendor/openpx/calibration/records/ipd.textproto 2>/dev/null'
su -c 'stat -c %Y /data/system/users/0/settings_ssaid.xml /data/system/users/0/settings_secure.xml 2>/dev/null'
```

The smallest user-settings mtime is reported as **First setup (approx.)**, with a derived day
count. It is not an authoritative reset timestamp.

Root-only active panel identification (`--root`):

```sh
su -c 'echo @@TYPE; cat /sys/class/lcd/panel/lcd_type 2>/dev/null; \
echo @@CMD; grep -o dsi_display0=[^:]* /proc/cmdline 2>/dev/null; \
echo @@EDID; strings /sys/class/drm/card0-DSI-1/edid 2>/dev/null | grep XR2'
```

Root detection:

```sh
command -v su; command -v ksud; command -v magisk
# only with --root:
su -c id
```

This fills `device_info` with device and build properties, panel and display capabilities, audio
and Wi-Fi state, root manager, calibration metadata, guardian and boundary state, and the
approximate first-setup date.
