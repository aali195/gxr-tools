# CLI reference

[Documentation home](README.md) | [Profiler guide](PROFILER.md) | [Manager guide](MANAGER.md) | [Commands](COMMANDS.md)

The packaged terminal builds are `gxr-profiler-cli.exe`, `gxr-manager-cli.exe` and
`gxr-home-creator-cli.exe`. They are distributed together in the optional
`gxr-tools-cli-<version>.zip`; the main release downloads are the three GUI executables. After
`pip install -e .` the commands are `gxr-profiler`, `gxr-manager` and `gxr-home-creator`.

Extract the CLI ZIP into the same folder as the GUI executables to share the profiler recording lock
with GXR Manager. If the CLI files live elsewhere, set `GXR_STATE_DIR` to the folder containing
`recording.json`.

## GXR Profiler CLI

### Commands

```powershell
# packaged app: double-click gxr-profiler.exe, or:
gxr-profiler-cli.exe ui

# installed command / source checkout
gxr-profiler ui
gxr-profiler ui --browser

# print the URL without opening a browser
gxr-profiler ui --browser --no-open

# record runs
gxr-profiler record --name before --duration 900 --cooldown 37
gxr-profiler record --name after  --duration 900 --cooldown 37

# compare runs -> reports/before_vs_after.html in the runtime folder
gxr-profiler report before after

gxr-profiler runs
gxr-profiler devices
```

### `record` flags

| Flag | Meaning |
|---|---|
| `--interval` | Core poll interval in seconds (default `1`) |
| `--cooldown <C>` | Wait until the selected sensor is at or below this temperature before starting |
| `--sensor <id>` | Cooldown sensor: `AP`, `CPU0..5`, `GPU0..7`, `nsp0..2`, `skin`, `WIFI`, `LRP`, `BAT`, `CHG`, `USB`, `DDR` (default `AP`) |
| `--cooldown-max-wait <s>` | Maximum cooldown wait; `0` waits indefinitely |
| `--notes <text>` | Attach notes to the run |
| `--root` | Read fan RPM/PWM, active panel and calibration metadata via read-only `su -c` |
| `--process-io` | Per-process disk I/O; requires `--root` and process sampling |
| `--sensors` / `--sensors-interval` | Enable the SensorService summary and set its cadence |
| `--processes` / `--no-processes` | Capture all non-kernel processes (default on) |
| `--processes-interval` | Process snapshot cadence |
| `--processes-top <N>` | Cap the process list; `0` captures all |
| `--processes-kernel` | Include kernel threads |
| `--media-interval` | Media/audio/display cadence |
| `--state-interval` | Battery/Wi-Fi/thermal state cadence |
| `--radio-interval` | Bluetooth/location/storage-capacity cadence |
| `--no-logcat` | Disable the logcat event stream |

Ctrl-C stops a recording cleanly. Media/audio/display is sampled every 30 s by default. Run
`gxr-profiler <command> --help` for the complete current flag list.

## GXR Manager CLI

The manager has a small CLI for opening the UI and checking the connection state:

```bash
gxr-manager-cli.exe ui        # open the manager UI
gxr-manager-cli.exe status    # devices + whether the profiler is recording
gxr-manager ui                # installed/source command
```

From a source checkout: `python -m gxr_tools.manager.cli.app ui` or
`python -m gxr_tools.manager.cli.app status`.

Manager device changes are not exposed as terminal actions; they require the local UI confirmation
flow. See [device-change safety](MANAGER.md#device-change-safety).

## Device selection

**No `--serial` is needed** once the headset is paired. Both apps auto-select a single device,
collapsing duplicate TCP and mDNS transports of the same headset. Pass `--serial <id>` or set
`ANDROID_SERIAL` only if multiple devices are connected. The adb executable is taken from `ADB`, then
`adb`/`adb.exe` in the runtime folder, then `platform-tools/` under it, then `PATH`.

Both GUI apps show a **Connect headset** banner when no device is ready. The dialog accepts the
Wireless debugging IP and connection port, plus optional pairing port and pairing code; it runs
`adb pair` first when those fields are filled, then `adb connect`. The IP and connection port are
remembered in `settings.json` next to the executable and pre-filled next time. **Retry** re-checks
the current ADB status, and **Close** hides the banner while leaving a compact **Connect headset**
button. No polling is performed: the banner is checked at startup, when you press **Connect** or
**Retry**, and when the window regains focus.

Initial ADB-backed loads (`record`, preview, Apps, Files, Diagnostics, Settings and Homes) reuse the
same retry window. After a wireless ADB reconnect, they wait up to 30 seconds for the headset to
return to the `device` state (5-second polling).
