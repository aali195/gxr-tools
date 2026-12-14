# Settings guide

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Profiler](PROFILER.md) | [Manager commands](MANAGER-COMMANDS.md) | [Hidden and experimental research](HIDDEN_ADB_SETTINGS.md) | [Apps and services](APPS.md) | [Diagnostics](DIAGNOSTICS.md)

**GXR Manager > Settings** contains grouped, reversible device settings. Every row shows its
status, default label, persistence and warnings. Press **Load settings** when ADB is ready. After
the first load the button becomes **Refresh**.

> Settings changes are optional writes to the headset. Recording, preview, diagnostics and report
> export remain read-only.

## Command pattern

The app runs normal Android shell commands. The examples omit the leading `adb shell` used from a
terminal.

- Read a setting with `settings --user 0 get <namespace> <key>`.
- Write it with `settings --user 0 put <namespace> <key> <value>`.
- Delete it with `settings --user 0 delete <namespace> <key>` where deleting restores the Android
  default.
- Package controls use `pm list packages`, `pm disable-user --user 0` and `pm enable --user 0`.
- Only the two root entries use `su -c`.

All changes require the local API token and are appended to
`reports/settings/setting-actions.jsonl`. Command provenance and research notes are in
[Hidden and experimental ADB settings](HIDDEN_ADB_SETTINGS.md).

## XR controls

### Aiming method (`natural_input_mode`)

```sh
settings --user 0 get system natural_input_mode
settings --user 0 get system input_pointer
settings --user 0 put system natural_input_mode <value>
settings --user 0 put system input_pointer <value>
```

| Value | Label |
|---:|---|
| `6` | Hand and eye aiming |
| `5` | Eye aiming only |
| `1` | Hand aiming only |

Hidden mode `7` is HMD fallback: head direction plus touchpad click with no hand tracking. The
firmware gesture Volume Down + Volume Up + the headset action button toggles it and sets both keys
to `7`.

On `I610UEU2AZF3`, writing only `input_pointer=7` engages fallback while `natural_input_mode`
stays at `1`. Setting both keys matches the gesture. Restoring `input_pointer` leaves
`natural_input_mode` unchanged. Settings > Input > Pointer can also switch back to a regular
aiming mode.

### Other XR controls

| Setting | Key | Values and notes |
|---|---|---|
| Android XR performance metrics | `toggle_xr_perf_metrics` | `1` on, `0` off. Turn it off when finished because the static overlay can cause OLED burn-in. |
| Hands breakthrough | `toggle_hands_breakthrough` | `1` on, `0` off. Shows hands through content and adds a small GPU cost. |
| Touch on everything | `enable_touch_on_everything` | `1` on, `0` off. Enables direct touch and poke interaction instead of a gesture. |
| Guardian safety boundary | `toggle_guardian` | `1` on, `0` off. Disabling requires confirmation. Use only in a clear, safe space. |
| Boundary size | `guardian_radius` | `0` Small, `1` Large. The mapping is inferred. The reference headset used `1`. |
| Auto-spatialization preference | `auto_spatialization_settings` | `1` on, `0` off. Saved Labs preference only. It does not force windows into 3D or bypass restrictions. The KernelSU auto-spatialization module resets it to `1` at boot. |

These keys use the `system` namespace.

## Privacy indicators

### Hide recording indicator (green dot)

Android shows a green dot when an app uses the microphone or camera. This setting hides the
indicator and keeps the change across reboots by disabling DeviceConfig syncing. It does not
change which apps can use the microphone or camera.

Status is read on **Load settings**, after each change and on **Refresh**. It is not polled
continuously.

| Status | Meaning |
|---|---|
| **On** | Indicator hidden and DeviceConfig persistence enabled |
| **Off** | Indicator shown and DeviceConfig syncing normal |
| **Needs reapply** | Only part of the setting is applied, use **Reapply** |
| **Unknown** | The headset did not return a recognized value |

Android updates, resets or future builds may restore the dot. Use **Reapply** if the status becomes
partial.

```sh
cmd device_config get privacy camera_mic_icons_enabled
cmd device_config get_sync_disabled_for_tests
cmd device_config put privacy camera_mic_icons_enabled false default
cmd device_config set_sync_disabled_for_tests persistent
cmd device_config put privacy camera_mic_icons_enabled true default
cmd device_config set_sync_disabled_for_tests none
```

`persistent` stops DeviceConfig from being overwritten and survives reboots. Returning it to
`none` may require a reboot before normal syncing resumes.

## Software updates

These controls reduce automatic update paths but also stop security updates. They do not remove an
update that is already downloaded or prepared. Check the headset's Software Update screen before
rebooting if retaining root matters. Samsung does not document how its update packages divide the
work. The package descriptions below are inferred from labels and observation.

- Update client: `com.wssyncmldm`
- Update agent: `com.sec.android.soagent`
- Automatic OTA scheduling: `global ota_disable_automatic_update`

```sh
pm list packages com.wssyncmldm
pm list packages -d com.wssyncmldm
pm disable-user --user 0 com.wssyncmldm
pm enable --user 0 com.wssyncmldm
pm list packages com.sec.android.soagent
pm list packages -d com.sec.android.soagent
pm disable-user --user 0 com.sec.android.soagent
pm enable --user 0 com.sec.android.soagent
settings get global ota_disable_automatic_update
settings put global ota_disable_automatic_update 1
settings delete global ota_disable_automatic_update
```

Package settings show **On**, **Off**, **Not installed** or **Unknown**. Deleting the OTA key
restores automatic scheduling.

## Advanced

| Setting | Key | Values and notes |
|---|---|---|
| Disable child-process restrictions | `global settings_enable_monitor_phantom_procs` | `false` disables Android's phantom-process monitor, `delete` restores default monitoring. Helps apps with many child processes such as Termux or emulators. Not a general FPS tweak. |
| Stay awake while charging | `global stay_on_while_plugged_in` | `7` enables AC, USB and wireless charging. `0` disables it. Matches the Android XR Engine Hub "Stay awake while charging (even when doffed)" mode. Increases heat and OLED burn-in risk. |
| Disable heads-up notifications | `global heads_up_notifications_enabled` | `0` hides pop-up alerts, `1` restores them. Notifications remain in the shade. |
| Disable always-on Wi-Fi and BLE scanning | `global wifi_scan_always_enabled`, `global ble_scan_always_enabled` | `0` disables scanning, `delete` restores Android defaults. May affect location accuracy and nearby-device features. |

## Testing - untested

These controls are exposed for local testing. Some may have no effect or unverified behavior on
this build.

| Setting | Key or package | Values and notes |
|---|---|---|
| Disable UI animations | `global window_animation_scale`, `global transition_animation_scale`, `global animator_duration_scale` | `0` disables animations, `delete` restores configured defaults. May have no visible effect on this build. |
| Reduce transparency and window blur | `global accessibility_reduce_transparency`, `global disable_window_blurs` | `1` enables, `delete` reverts. May do nothing on this build. |
| Disable Samsung Game Optimizing Service | `com.samsung.android.game.gos` | Use `pm disable-user --user 0 com.samsung.android.game.gos` to disable and `pm enable --user 0 com.samsung.android.game.gos` to restore. Unverified on Galaxy XR. |

### Disable performance optimization policy

Turns off Android XR's SurfaceFlinger app dynamic policy. The policy watches for jank, limits open
apps and can background or close apps to recover performance. Disabling it removes that
intervention. It is not a guaranteed FPS boost and may let apps run past the system limit.

**Root required.** The `shell` ADB user gets `Operation not permitted`.

```sh
getprop persist.device_config.com_android_xr.com.android.xr.flags.enable_dynamic_policy
su -c 'service call SurfaceFlinger 1044 i32 0'
su -c 'setprop persist.device_config.com_android_xr.com.android.xr.flags.enable_dynamic_policy false'
su -c 'service call SurfaceFlinger 1044 i32 1'
su -c 'setprop persist.device_config.com_android_xr.com.android.xr.flags.enable_dynamic_policy true'
```

`false` means the policy is disabled and the Settings row shows **On**.

### Disable fixed Home Space Mode display rate

This is the firmware developer option of the same name. It calls SurfaceFlinger transaction `1043`
and clears the `fixed_hsm_display_rate` DeviceConfig flag.

**Root required.** Untested on this headset. It may change refresh rate, frame pacing or power use.

```sh
getprop persist.device_config.com_android_xr.com.android.xr.flags.fixed_hsm_display_rate
su -c 'service call SurfaceFlinger 1043 i32 0'
su -c 'setprop persist.device_config.com_android_xr.com.android.xr.flags.fixed_hsm_display_rate false'
su -c 'service call SurfaceFlinger 1043 i32 1'
su -c 'setprop persist.device_config.com_android_xr.com.android.xr.flags.fixed_hsm_display_rate true'
```

## Defaults

| Setting | Default |
|---|---|
| Android XR performance metrics | **Off** |
| Aiming method | **Hand and eye aiming** |
| Hands breakthrough | **Off** |
| Touch on everything | **On** |
| Guardian safety boundary | **On** |
| Boundary size | **Unknown** (observed Large) |
| Auto-spatialization preference | **Off** |
| Hide recording indicator | **Off** (indicator shown) |
| Disable Samsung update client | **Off** (package enabled) |
| Disable Samsung update agent | **Off** (package enabled) |
| Disable automatic OTA scheduling | **Off** (automatic scheduling enabled) |
| Disable performance optimization policy | **Off** (policy active, requires root) |
| Disable child-process restrictions | **Off** |
| Stay awake while charging | **Off** |
| Disable heads-up notifications | **Off** |
| Disable always-on Wi-Fi and BLE scanning | **Unknown** |
| Disable UI animations (testing) | **Off** |
| Reduce transparency and window blur (testing) | **Off** |
| Disable Samsung Game Optimizing Service (testing) | **Off** |
| Disable fixed Home Space Mode display rate (testing) | **Off** (fixed rate active, requires root) |

## Persistence labels

| Label | Meaning |
|---|---|
| **Survives reboots** | Stored by Android PackageManager, SettingsProvider or DeviceConfig and survives a normal reboot |
| **Until reboot** | Runtime-only change, reapply after a reboot or root restart |
| **Requires module or service** | Needs a KernelSU module or background daemon, not a standalone setting |

The current Settings entries are persistent. Only **Disable performance optimization policy** and
**Disable fixed Home Space Mode display rate** require root. KernelSU modules that use sysfs,
system properties, memory patches, debugfs or background daemons are not represented as Settings
toggles. They need their module or service after each rooted startup.

## Safety

- Changes require the local API token and are appended to
  `reports/settings/setting-actions.jsonl`. Settings are not available in offline HTML reports.
  See [device-change safety](MANAGER.md#device-change-safety).
- Setting IDs are validated against built-in definitions.
- `passthrough_window_available`, `theater_mode_on` and `obtain_mute_when_off_body` are documented
  but not exposed in the UI.

## Troubleshooting

| Symptom | What to try |
|---|---|
| Dot returns after a reboot or update | Open Settings, check the status and reapply. |
| Change fails with an error | Android may have blocked the write in a newer build. The Apps and Diagnostics tabs remain usable. |
| XR control does nothing | The key is undocumented. Check [Hidden and experimental ADB settings](HIDDEN_ADB_SETTINGS.md) and test one key at a time. |
