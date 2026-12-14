# Hidden and experimental ADB settings

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Profiler](PROFILER.md) | [Settings guide](SETTINGS.md) | [Manager commands](MANAGER-COMMANDS.md)

This page records hidden Android XR settings found on the **Samsung Galaxy XR (SM-I610)**. It
covers keys exposed in **GXR Manager > Settings** and candidates that are not exposed. It is a
research document, not a promise that every key works on every firmware. Behavior, warnings,
defaults and app commands for exposed controls are in the [Settings guide](SETTINGS.md).

> **Status:** most values here are **untested**. The original research pass was read-only:
> `settings list`, `settings get`, package queries and APK and resource inspection. The later
> `input_pointer` check under Research notes was a separate on-device write.

## Device and method

- Device: Samsung Galaxy XR, `SM-I610`
- Android 14 / SDK 34
- Build: `UML2.260301.001.I610UEU2AZF3`
- Discovered read-only with `settings list` and `settings get`, `pm list packages`, and inspection
  of the firmware Settings and XrSystemUI APKs for labels, keys and command relationships.
- No serials, Bluetooth addresses, account IDs, Wi-Fi names or other personal identifiers are
  recorded here.

## Legend

**Observed** means a value read from this build. **Inferred** means behavior or a numeric mapping
inferred from labels or code. **Untested** means no write was performed. **Persistent** means
stored in Android SettingsProvider and normally survives a reboot.

## Research behind exposed settings

### XR controls

| Setting | Key(s) | Observed | Note |
|---|---|---:|---|
| Android XR performance metrics | `toggle_xr_perf_metrics` | `0` | Google-documented overlay control. The static overlay can cause OLED burn-in. |
| Aiming method | `natural_input_mode`, `input_pointer` | `6` | `6` hand and eye, `5` eye only, `1` hand only. Hidden `7` is HMD fallback. |
| Hands breakthrough | `toggle_hands_breakthrough` | `0` | Shows hands through content and adds a small GPU cost. |
| Touch on everything | `enable_touch_on_everything` | `1` | Enables direct touch and poke instead of a gesture. |
| Guardian safety boundary | `toggle_guardian` | `0` | Disabling removes a collision warning. The app asks for confirmation. |
| Boundary size | `guardian_radius` | `1` | Inferred mapping: `0` Small, `1` Large. |
| Auto-spatialization preference | `auto_spatialization_settings` | `0` | Saved Labs preference only. It does not force windows into 3D. |

### Advanced

| Setting | Key(s) | Observed | Note |
|---|---|---:|---|
| Disable child-process restrictions | `settings_enable_monitor_phantom_procs` | unset | Global resource-limit change, not an FPS tweak. |
| Stay awake while charging | `stay_on_while_plugged_in` | `0` | Bitmask: `1` AC, `2` USB, `4` wireless. `7` covers all. |
| Disable heads-up notifications | `heads_up_notifications_enabled` | `1` | Hides pop-ups. The notification shade still works. |
| Disable always-on Wi-Fi and BLE scanning | `wifi_scan_always_enabled`, `ble_scan_always_enabled` | `0`, `0` | May affect location accuracy and nearby-device features. |

### Testing - untested

| Setting | Key(s) | Observed | Note |
|---|---|---:|---|
| Disable performance optimization policy | `enable_dynamic_policy` | `false` | Root required. SurfaceFlinger transaction `1044` plus a DeviceConfig property. |
| Disable UI animations | `window_animation_scale`, `transition_animation_scale`, `animator_duration_scale` | `0.0` | Already disabled on this headset before the research pass. |
| Reduce transparency and window blur | `accessibility_reduce_transparency`, `disable_window_blurs` | unset | Support varies. May have no visible effect. |
| Disable Samsung Game Optimizing Service | `com.samsung.android.game.gos` | enabled | Reversible, but unverified on Galaxy XR. |
| Disable fixed Home Space Mode display rate | `fixed_hsm_display_rate` | `true` | Root required. SurfaceFlinger transaction `1043` plus a DeviceConfig property. |

### Research notes

- **Disable performance optimization policy** is the string
  `disable_application_dynamic_policy_title`. The controller is
  `com.android.settings.xr.development.DisableAppDynamicPolicyPreferenceController`. It checks
  `com.android.xr.flags.enable_dynamic_policy`, calls SurfaceFlinger transaction `1044`, and writes
  the matching DeviceConfig property. Framework strings describe jank detection and an open-app
  limit ("Too many apps are open", apps "placed in the background due to poor performance"). It is
  not a CPU or GPU boost. The `shell` ADB user gets `Operation not permitted`. Rooted `su`
  succeeds.
- **Disable fixed Home Space Mode display rate** is the string
  `disable_fixed_hsm_display_rate_title`. The controller is
  `com.android.settings.xr.development.DisableFixedHSMDisplayRatePreferenceController`. It checks
  `com.android.xr.flags.fixed_hsm_display_rate`, calls SurfaceFlinger transaction `1043`, and
  writes the matching DeviceConfig property.
- **Aiming method** is also set by the firmware gesture Volume Down + Volume Up + the headset
  action button. The gesture toggles hidden mode `7` on and off and sets both keys to `7`.
- **Verified later (`I610UEU2AZF3`, 2026-12-14):** writing only
  `settings --user 0 put system input_pointer 7` engaged HMD fallback while `natural_input_mode`
  stayed at `1`. Setting both keys to `7` still works and matches the gesture. Restoring
  `input_pointer` leaves `natural_input_mode` unchanged.

## Documented but not exposed

### Passthrough window availability

```sh
settings --user 0 get system passthrough_window_available
settings --user 0 get system toggle_passthrough_window
```

Observed: `passthrough_window_available=0` and `toggle_passthrough_window` is `null`.

The Settings app has a "Passthrough window" screen. `passthrough_window_available` looks like a
state or capability flag, not a simple switch. The companion `toggle_passthrough_window` key
exists but was unset. Neither is exposed because the write semantics are not understood.

### Theater mode

```sh
settings --user 0 get global theater_mode_on
settings --user 0 put global theater_mode_on 1
settings --user 0 put global theater_mode_on 0
```

AOSP defines `Settings.Global.THEATER_MODE_ON` as "Whether Theater Mode is on". On Wear OS it can
put the display to sleep and limit or mute notifications. XR behavior is not documented here and
is not exposed. Changing it may make the headset difficult to wake or dismiss.

### Mute when off body

```sh
settings --user 0 get global obtain_mute_when_off_body
settings --user 0 put global obtain_mute_when_off_body 1
settings --user 0 put global obtain_mute_when_off_body 0
```

AOSP defines `MUTE_WHEN_OFF_BODY_ENABLED` as "If the device should be muted when off body".
Observed value: `1`. It may require a reboot to take effect and is not exposed.

## Additional candidates not exposed

The per-app Game Mode entry is partially exposed through **GXR Manager > Apps**. The rest are
documented for future work.

### Private DNS

```sh
settings --user 0 get global private_dns_mode
settings --user 0 get global private_dns_specifier

settings --user 0 put global private_dns_mode hostname
settings --user 0 put global private_dns_specifier one.one.one.one

settings --user 0 delete global private_dns_specifier
settings --user 0 delete global private_dns_mode
```

Persistent, no root. A bad hostname can break all DNS and network access, so this needs validated
presets rather than a simple switch.

### Captive-portal detection

```sh
settings --user 0 get global captive_portal_mode
settings --user 0 put global captive_portal_mode 0
settings --user 0 delete global captive_portal_mode
```

Useful for clean LAN and PCVR networks. Public Wi-Fi sign-in pages may stop opening automatically.

### Show touch points and pointer location

```sh
settings --user 0 put system show_touches 1
settings --user 0 put system show_touches 0
settings --user 0 put system pointer_location 1
settings --user 0 put system pointer_location 0
```

Useful for demos and debugging. Visual clutter only.

### Per-app Game Mode interventions

Partially exposed in **GXR Manager > Apps**:

```sh
device_config get game_overlay <PACKAGE_NAME>
cmd game list-modes <PACKAGE_NAME>
cmd game mode [standard|performance|battery|custom] <PACKAGE_NAME>
cmd game set --fps [30|45|60|90|disable] --downscale [0.5..0.9|disable] <PACKAGE_NAME>
cmd game reset <PACKAGE_NAME>
```

Google documents these as the Game Mode intervention test commands. On this build, Beat Saber,
Moonlight XR, NBA 2K and Suzerain report `standard` or `custom` support. Most other XR apps report
no game modes. The app exposes **FPS cap** and **render scale** for packages that report `custom`
support. The underlying config also contains `useAngle` and `loadingBoost` fields, but
`cmd game set` has no flags for them.

### Display mode and refresh presets

```sh
cmd display get-user-preferred-display-mode
cmd display set-user-preferred-display-mode 3552 1920 90
cmd display clear-user-preferred-display-mode
```

`dumpsys display` reports twelve modes: `7104x3840`, `4736x2560`, `3552x1920` and `2368x1280`,
each at 60, 72 and 90 Hz. The current mode is the native `7104x3840` at 72 Hz. The app briefly
exposed native 72 and 90 Hz presets, but removed them. The display manager accepted a 90 Hz
preference and the fixed-HSM flag was disabled, yet Home Space kept rendering at 72 Hz. A
`dumpsys SurfaceFlinger` frequency log showed only a short 90 Hz period before returning to
72 Hz. The 90 Hz mode is available to apps that request it, but these commands do not force Home
Space to use it. Lower resolutions remain unexposed because they may break XR composition or
reduce clarity.

### Disable App Standby

```sh
settings get global app_standby_enabled
settings put global app_standby_enabled 0
settings put global app_standby_enabled 1
```

Observed value: `1`. App Standby throttles background apps based on usage. Disabling it may keep
companion or streaming apps responsive but increases background battery use and heat. It is not
exposed.

### Fixed-performance mode

```sh
cmd power set-fixed-performance-mode-enabled true
cmd power set-fixed-performance-mode-enabled false
```

Runtime-only. Google documents this as a lower, sustainable operating point, not maximum
performance. Useful for repeatable benchmark runs. No obvious documented read command.

### Dropbox crash and ANR retention

Observed secure values:

```text
dropbox:data_app_anr=disabled
dropbox:data_app_crash=disabled
dropbox:data_app_wtf=disabled
```

The correct way to re-enable them is untested. Do not change them without verifying the expected
value and effect.

### Other observed keys

```text
sleep_timeout=-1
theater_mode_on=0
obtain_mute_when_off_body=1
hmd_don_sound=/product/media/audio/ui/HmdDon.ogg
hmd_doff_sound=/product/media/audio/ui/HmdDoff.ogg
one_handed_mode_enabled=0
```

These are not exposed. `sleep_timeout`, the HMD sounds and one-handed mode need more validation
before they are safe or useful toggles.

## Do not use

Avoid these unless you are testing recovery:

- `cmd thermalservice override-status ...`
- `settings put secure game_auto_temperature_control 0`
- `settings put global debug.sys.thermal.protection 0`
- disabling package or ADB verifiers
- changing `adb_enabled` or `development_settings_enabled`
- `debug.hwui.*` or `debug.sf.*` props
- guardian or boundary changes outside a safe play area

These can hide thermal problems, weaken security, break ADB or make rendering unstable.
