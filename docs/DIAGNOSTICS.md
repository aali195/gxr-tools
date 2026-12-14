# Diagnostics guide

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Profiler](PROFILER.md) | [Manager commands](MANAGER-COMMANDS.md) | [Crash and soft-reboot logs](gxr-findings/crash-logs.md)

**GXR Manager > Diagnostics** takes a one-click, read-only health snapshot. Use it after an
unexpected restart, crash, hang or unusual headset behavior when you want to know what Android
recorded.

It does not record continuously and does not create a run. Every snapshot is saved locally as JSON
and Markdown under `reports/debug/` next to the executable.

## When to use it

Use it after a soft reboot, crash, hang, rescue or boot loop, or before reporting a problem.
Collect soon. Logcat buffers rotate quickly. Dropbox and tombstones survive longer but are not
guaranteed.

## Quick start

1. Connect the headset and open **GXR Manager > Diagnostics**.
2. Choose **Root extras**, **Read tombstone / ANR files**, **Kernel log / pstore**, or a different
   log line count as needed. Root options may prompt.
3. Press **Collect snapshot** and wait for `done`.
4. Read **Findings** first. Expand **Raw sections** only for the original log lines.

## What the cards mean

### Findings

Plain-language issues ordered by severity:

| Severity | Meaning |
|---|---|
| **Critical** | Strong evidence of a crash, rescue escalation or a known serious signature. Act on it first. |
| **Warning** | A crash, ANR or suspicious condition that needs investigation. |
| **Info** | Useful context or a historical record. It may not be related to the current problem. |
| **OK** | No recognized crash signature was found in the collected data. |

The analyzer reports the crash location and evidence, not the cause. Unknown crash reasons still
show their process, signal, abort message and stack.

### Crashes

Crash blocks found in the current logcat crash buffer or Dropbox. Each item shows the process,
native or Java/ANR type, signal, abort or cause, and the top frames. Expand it for the full
captured excerpt.

### Tombstones (history)

Recent files from `/data/tombstones` when root or tombstone reading is enabled. This is the best
source for crashes that have already rotated out of logcat. The current build reads the newest 20
text tombstones and the first part of each file. That covers the process, signal, abort message
and backtrace.

Historical entries may be days or weeks old. Always check the timestamp and tombstone file name
before treating one as the cause of the current problem.

Known signatures get a dedicated title, explanation and next step in the expanded entry. Current
examples include the SystemUI HWUI animation race, the perception head-tracking initialization
failure, and the Immersive View XR Vulkan and foveation crash. Unknown native crashes still show
their process, signal, abort or cause, and top frames.

### Process exits (history)

The latest 20 ActivityManager exit records. This is useful for **silent** failures that do not leave
a normal crash block, especially:

- `APP CRASH(NATIVE)` or `APP CRASH(JAVA)`
- `ANR`
- `LOW_MEMORY`

The latest records are shown first.

### Boot and rescue

Shows the current boot reason, previous reason, RescueParty boot count, mitigation state, and
recent `rescue_note` events. A rescue or warm-boot state can come from a crash loop, or from the
DFroot or KernelSU soft reboot used to initialize root. Check the timestamp and crash entries to
tell them apart.

### Thermal context

Current thermal status, AP, WIFI and LRP temperatures, fan step, battery, DDR and GPU values.
Treat these as context, not proof of cause.

### Root evidence

Shows whether root was available and whether tombstone, Dropbox, ANR, dmesg and watchdog paths were
readable. KernelSU does not guarantee access. Its SELinux context may be denied on some paths. The
snapshot reports the denial instead of failing the whole collection.

### Raw sections

The untrimmed captured text for crash, events, system, main, Dropbox, exit-info, dmesg, pstore and
other root sections. Use this when a finding needs the exact surrounding lines.

## What is picked up automatically

The snapshot looks for:

- Native crashes in `logcat -b crash` (`F DEBUG`, `Fatal signal`, abort message, backtrace).
- Java crashes and ANRs in the main and system logs and events (`am_crash`, `am_anr`).
- Dropbox crash, tombstone, system_server and app crash or ANR tags.
- Tombstone files and ANR files when root reading is enabled.
- ActivityManager exit records, including silent low-memory app kills.
- RescueParty and boot-loop state and recent rescue notes.
- High-signal system, watchdog and low-memory lines in the system and main buffers.
- Kernel panic, GPU, OOM and watchdog lines when **Kernel log / pstore** is enabled.
- Known signatures with a richer explanation:
  - SystemUI HWUI animation race.
  - Perception head-tracking initialization failure (`android.hardware.perceptionhost`,
    `MotionTrackingAdapter`).
  - Immersive View XR Vulkan and foveation crash (`com.google.android.apps.immersiveviewxr`,
    `libVkLayer_android_foveation`).
- Thermal and power context.

A **new** native crash process is shown as a generic native crash with its stack. It will not be
misclassified as the known SystemUI issue just because it is also a native crash.

## What it cannot pick up

- **Kernel faults without root**: `dmesg` and pstore are root-only. Without root, a silent kernel
  issue may leave no evidence in the normal logcat buffers.
- **Anything that left no record**: if an app or service crashes without a tombstone, Dropbox
  entry, exit record or log line, the snapshot has nothing to show.
- **Very old logcat**: the buffers rotate. Use tombstone history, Dropbox or `adb bugreport` for
  older events.
- **Full tombstones**: the snapshot keeps the first 30 KB of each recent tombstone. Use
  `adb bugreport` or read the file directly for the complete tombstone.
- **Root-denied paths**: if SELinux denies `/data/tombstones` or `/data/system/dropbox`, the UI
  reports the denial. Try `adb bugreport` or a root file manager with a suitable context.
- **Hardware health**: this is a log snapshot, not a hardware diagnostic. It cannot prove the
  battery, power rails, memory or SoC are healthy.

## Saved reports and privacy

Each collection writes:

```text
reports/debug/diagnostics-<timestamp>.json
reports/debug/diagnostics-<timestamp>.md
```

The JSON contains parsed findings, crashes, history and raw sections. The Markdown is a short
human-readable summary. **Download JSON** uses the in-memory snapshot.

These files are local and are not redacted like the shareable HTML run reports. Check raw log
sections for account names, package names, device identifiers or other personal data before
sharing. Prefer the Markdown summary plus the relevant finding excerpts for a bug report.

## Troubleshooting

| Symptom | What to try |
|---|---|
| `no adb device` | Reconnect wireless ADB. See [device selection](CLI.md#device-selection). |
| `su` prompt or root unavailable | Re-enable DFroot or KernelSU, then collect again. |
| Tombstones say `Permission denied` | Use **Root extras**, or collect `adb bugreport` and inspect its tombstone section. |
| Rescue count keeps rising | Avoid repeated reproduction. The rescue path can escalate to settings resets. |
| Snapshot takes a long time | Root, tombstone and dmesg reads are slower. Reduce log lines or disable root extras. |

## For deeper analysis

- [Crash and soft-reboot log reference](gxr-findings/crash-logs.md) covers exact buffers, fields,
  commands and known signatures.
- [2026-11-17 SystemUI HWUI investigation](gxr-findings/reports/soft-reboots/2026-11-17-systemui-hwui-beatsaber.md)
  is a worked example involving Beat Saber.
- [Manager commands](MANAGER-COMMANDS.md) lists the Diagnostics commands.
