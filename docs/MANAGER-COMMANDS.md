# GXR Manager commands

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Shared cadence](COMMANDS.md) | [Profiler commands](PROFILER-COMMANDS.md) | [Settings](SETTINGS.md)

These are the headset commands used by **GXR Manager**. Diagnostics is read-only. Apps, Installer
and Settings change the headset only after explicit confirmation in the local UI, with the local
API token. Actions are logged under `reports/apps/` and `reports/settings/`. See
[device-change safety](MANAGER.md#device-change-safety).

## Diagnostics snapshot

The **GXR Manager > Diagnostics** view collects a read-only snapshot of crash and boot state. It
does not create a run and does not record continuously. The snapshot is shown in the UI and saved
as JSON and Markdown under `reports/debug/` next to the executable. Nothing is written, cleared or
changed on the headset. See the [Diagnostics guide](DIAGNOSTICS.md) for the workflow and how to
read the results.

Always collected:

```sh
getprop
cat /proc/uptime
logcat -d -b crash  -v time -t N
logcat -d -b events -v time -t N
logcat -d -b system -v time -t N
logcat -d -b main   -v time -t N
dumpsys dropbox --print
dumpsys activity exit-info
```

`N` is the **Log lines per buffer** option (100 to 5000, default 1500, with `main` capped lower).
Thermal context comes from the same lightweight preview used by the Record tab: `dumpsys battery`,
`dumpsys thermalservice`, fan step, DDR and power rail. Thermal values are shown as context, not
proof that heat caused a crash.

Optional root extras use the `--root` equivalent. `su -c` may prompt:

```sh
su -c id
su -c 'ls -lt /data/tombstones | head -n 10'
su -c 'ls -lt /data/system/dropbox | head -n 10'
su -c 'ls -lt /data/anr | head -n 10'
su -c 'dmesg | tail -n 500'
su -c 'cat /proc/last_kmsg'
su -c 'ls -lt /sys/fs/pstore'
su -c 'cat /metadata/watchdog/mitigation_count.txt'
su -c 'cat /data/system/package-watchdog.xml'
```

With **Read tombstone / ANR files** enabled, the newest 20 text tombstones are read (first 30 KB
of each), plus the newest Dropbox and ANR files. Older tombstones are shown separately from the
current crash buffer. KernelSU's `u:r:ksu:s0` context may still be denied by SELinux on
`/data/tombstones` and `/data/system/dropbox`. The snapshot reports the denial instead of failing.

The tab parses native `F DEBUG` blocks, Java `FATAL EXCEPTION` and ANR records, `rescue_note` and
`boot_progress_*` events, Dropbox entries and `exit-info`. It recognizes the SystemUI HWUI
animation-race signature and explains it as a software issue while keeping thermal and power
readings separate. See [crash and soft-reboot logs](gxr-findings/crash-logs.md).

## Apps and Installer

The Apps tool first reads package state, then optionally runs one confirmed action. The list read
is read-only. Actions are explicit user changes. See the [Apps guide](APPS.md) for package
actions, Game Mode overrides and installer workflow.

List and metadata reads:

```sh
pm list packages -U --show-versioncode --user 0
pm list packages -s -u --user 0
pm list packages -3 -u --user 0
pm list packages -d --user 0
pm list packages -e --user 0
pm list packages -u --user 0
pm list packages -f -u --user 0
pm list packages -i -u --user 0
dumpsys cpuinfo
ps -A -o PID,UID,RSS,NAME
grep -H '' /proc/[0-9]*/stat 2>/dev/null
grep -H '' /proc/[0-9]*/oom_score_adj 2>/dev/null
dumpsys gpu | sed -n '/Memory snapshot for GPU/,/driverPackageName/p'
du -sk <active-install-paths>
dumpsys package <package>
pm path <package>
```

These provide the one-shot process usage shown per package: `CPU 5m`, summed RSS and GPU memory,
threads and OOM class. The list also runs `du -sk` on active install paths for the **Size** column.
App data and cache size remain a root-only detail. Values are sampled only when the list is
fetched. The Apps tool does not poll live.

If `--show-versioncode` is not supported by the device, the tool falls back to
`pm list packages -U --user 0`.

Confirmed actions:

```sh
pm disable-user --user 0 <package>
pm enable --user 0 <package>
pm uninstall --user 0 <package>          # stock/system: remove for user 0 only
cmd package install-existing --user 0 <package>
pm uninstall <package>                   # user-installed apps only
```

Every action requires the local API token and a confirmation flag. Critical packages cannot be
disabled, removed for user 0 or uninstalled. The backend rejects those actions even if the API is
called directly. Package IDs are validated and shell-quoted. Actions are appended to
`reports/apps/app-actions.jsonl`.

Per-app Game Mode performance overrides apply only to packages that report custom support:

```sh
cmd game list-modes <package>
cmd game list-configs <package>
cmd game set --fps 90 --downscale 0.8 <package>
cmd game reset <package>
```

FPS values are `30`, `45`, `60`, `90` and `disable`. Render scale is `0.5` to `0.9` or `disable`.
The app must be restarted after a downscale. Critical packages are read-only for performance
overrides.

Optional root detail is read-only, opt-in and may prompt:

```sh
su -c id
su -c 'du -sk /data/user/0/<package> /data/user_de/0/<package> /data/user/0/<package>/cache 2>/dev/null'
```

Root is not required for the actions and does not unlock protected system-APK deletion. The system
image is never edited.

## Settings

Behavior, warnings, defaults and exact per-setting commands are in the [Settings guide](SETTINGS.md).
Hidden-key provenance and unexposed keys are in
[Hidden and experimental ADB settings](HIDDEN_ADB_SETTINGS.md).

Only **Disable performance optimization policy** and **Disable fixed Home Space Mode display rate**
use `su` for a SurfaceFlinger transaction and a persistent property. Every other setting is a
normal `settings`, `pm` or `cmd device_config` write. Changes require the local API token and are
appended to `reports/settings/setting-actions.jsonl`.
