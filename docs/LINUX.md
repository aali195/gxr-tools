# Linux (source checkout)

[Documentation home](README.md) | [Development](DEVELOPMENT.md) | [CLI reference](CLI.md)

Linux uses a source checkout and the browser UI.

## Requirements

- Python 3.11+ with `pip`
- `adb` for the profiler and manager (the home creator does not use ADB)
- A desktop browser
- Wireless ADB enabled on the headset

## Install

```bash
git clone https://github.com/aali195/gxr-tools.git
cd gxr-tools
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

If Python 3.11+ is already set up, you can skip the virtual environment. If `pip` reports an
externally managed environment, use one (on Ubuntu/Debian install `python3-venv` first).

`-e` links the console scripts to the checkout, so `git pull` updates the code. Re-run the install
command after dependency changes.

## Run

From the checkout root:

```bash
gxr-profiler ui --browser
gxr-manager ui --browser
gxr-home-creator ui --browser
```

The profiler and manager share `recording.json` when launched from the same folder. The default
ports are 8765, 8766 and 8768; if one is taken the app uses the next free port and prints the actual
URL. Use `--port` to choose a starting port, or `--no-open` to print the URL without launching a
browser.

`--browser` is the supported Linux UI. Without it the app tries pywebview first; pywebview is not
installed on Linux by default, so it falls back to the browser. A native window would require
pywebview plus GTK/WebKit or QtWebEngine and is not guaranteed to work from a virtual environment.

## Command line

The terminal commands also work:

```bash
gxr-profiler devices
gxr-profiler record --name before --duration 900 --cooldown 37
gxr-profiler runs
gxr-profiler report before after
gxr-manager status
```

## Data and runtime folders

Source runs use the current directory, for example:

```text
gxr-tools/
  runs/
  reports/
  homes/
  settings.json
  recording.json
```

These are ignored by git. To use another folder, set `GXR_RUNTIME_DIR` for both the profiler and
manager. The profiler also accepts `--runs-dir` and `--out`; `GXR_STATE_DIR` can relocate only the
recording marker.

## ADB

The app looks for `adb` via `ADB`, then in the runtime folder, then in `platform-tools/` under it,
then on `PATH`.

Wireless pairing (`adb pair`) needs platform-tools 30 or newer. Ubuntu 24.04 and recent Fedora are
fine; Ubuntu 22.04 ships an older ADB. If `adb pair` is unknown, download current platform-tools and
extract the zip into the runtime folder; the app finds `platform-tools/adb` automatically. Setting
`ADB` to that binary also works. After switching, restart the server with `adb kill-server`.

Pair and connect from the terminal, or use the **Connect headset** banner:

```bash
adb pair <headset-ip:pair-port> <pairing-code>
adb connect <headset-ip:connect-port>
adb devices
```

Wireless ADB does not need udev rules; USB debugging may need the distribution's Android udev
package.

## Notes

- If the home creator cannot read audio, install the distribution's `libsndfile` package.
