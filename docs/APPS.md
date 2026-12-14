# Apps, installer and services guide

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Profiler](PROFILER.md) | [Manager commands](MANAGER-COMMANDS.md) | [Diagnostics](DIAGNOSTICS.md) | [Background processes and debloat](gxr-findings/debloat.md)

**Apps** lists installed packages and runs confirmed disable or remove actions. **Installer**
stages APK, OBB and XAPK files for review before installing. GXR Profiler remains read-only.

> Removals use Android's package manager. Stock and system packages are removed for user 0 only.
> The system image is untouched, and **Restore** can bring them back.

## Quick start

1. Connect the headset and open **GXR Manager > Apps**.
2. Press **Load apps**, then **Refresh** for later updates.
3. Select a package and choose an action from its detail dialog.
4. Review the confirmation and tick any data-loss acknowledgement.

To install software, open **GXR Manager > Installer**, choose or drop the files, review the plan,
and confirm. See [Installing APKs and OBB data](#installing-apks-and-obb-data).

Every action is appended to `reports/apps/app-actions.jsonl` next to the executable.

## Installing APKs and OBB data

The **GXR Manager > Installer** tab stages files locally and shows a review before anything is sent
to the headset. Nothing is installed until you review the plan and tick the confirmation box.

### Supported inputs

| Input | What happens |
|---|---|
| `.apk` | One APK is installed with `adb install`. Several APKs for the same package are installed as one split set with `adb install-multiple`. |
| `.obb` | The package is inferred from the standard `main.<version>.<package>.obb` or `patch.<version>.<package>.obb` name, or from an `Android/obb/<package>/` folder. You can edit the target package before installing. |
| `.xapk` | The archive is inspected, its `.apk` and `.obb` entries are extracted to staging, and the usual review and confirmation flow runs. `manifest.json` is used when present. APK manifests are the fallback. |
| `.apks`, `.aab`, `.apkm` | Not supported. `.apks` and `.aab` need device-specific split selection or bundletool. Encrypted `.apkm` archives are not readable. |

You can select individual files, choose a whole folder, or drop files and folders onto the
installer. Only `.apk`, `.obb` and `.xapk` files are uploaded. Unrelated files are ignored and
counted in the tab.

### Workflow

1. Open **GXR Manager > Installer**.
2. Add files with **Choose files**, **Choose folder**, or drag and drop.
3. Check the staged list. Each row shows the detected package, version, size and SHA-256. OBB
   rows show the target package and the destination path.
4. Choose the install options:
   - **Replace the existing app** (`-r`, on by default) keeps app data when updating.
   - **Allow a downgrade** (`-d`, off by default).
   - **Grant all runtime permissions** (`-g`, off by default).
5. Press **Review install**. The review shows warnings, errors and the exact commands.
6. Tick the confirmation box and press **Install**.
7. Watch the step list. Large OBB pushes can take several minutes. You can switch tabs while the
   job continues, and a toast reports the result.

### Package and split detection

- The APK's `AndroidManifest.xml` is read locally. Package name, version code and split name are
  used to group files and match OBBs.
- If several APKs share a package, they are installed as one split set. A single APK whose
  manifest says it is a split is rejected. Add the base APK.
- If an APK manifest cannot be read, it is marked **not a readable APK** and the review blocks it.
  If the manifest is readable but the package name is empty, the tool warns and lets Android try.
  Android still verifies signatures, but the critical-package guard cannot inspect an unknown
  package.
- OBB filenames use the standard `main.<versionCode>.<package>.obb` or
  `patch.<versionCode>.<package>.obb` form. A version mismatch with the APK or installed app is
  reported as a warning. Some games ignore OBB files whose version does not match.
- OBB files are pushed only after the APK install succeeds, to
  `/sdcard/Android/obb/<package>/<original-name>`. The remote size is checked after the push.
- If you select only OBB files, the target package must already be installed, or you must include
  its APK in the same batch.

The review dialog shows the exact command. Every install is verified with `pm path`, and every
OBB is verified with `stat`.

### Safety and limits

- Uploads stream to a staging folder under `apps-staging/`, are hashed with SHA-256, and are
  checked against local free space. The staging folder is ignored by Git.
- Per-file upload limit: 32 GB. Staged session limit: 64 GB and 64 files. XAPK uncompressed limit:
  64 GB.
- Staged files are deleted after a successful install, when you press **Discard staged files**, and
  at startup. A failed install keeps them so **Retry** does not require uploading again.
- Reloading the page restores the staged list and current install job from the local server. The
  job itself is in memory, so restarting the app loses its status.
- Installs are blocked while another install is in progress.
- Critical packages cannot be installed over or targeted by an OBB push.
- Archive entries with absolute paths, `..`, encryption or too many files are rejected.
- APKs are not scanned for malware. Android's signature check is the final authority. Only install
  files you trust.
- If a batch contains several packages and one fails, the job stops at the failed step. Earlier
  packages in that batch may already be installed. The step list shows each command that ran.
- Every install attempt is appended to `reports/apps/app-actions.jsonl` with filenames, sizes,
  hashes, options and ADB output.

### Install troubleshooting

| Symptom | What to try |
|---|---|
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | The installed app was signed with a different key. Uninstall the existing app first, which removes its data, then install again. |
| `INSTALL_FAILED_VERSION_DOWNGRADE` | Enable **Allow a downgrade** in the install options. |
| `INSTALL_FAILED_INSUFFICIENT_STORAGE` | Free space on the headset. The installer blocks a batch larger than the free space it can read. |
| `INSTALL_FAILED_MISSING_SPLIT` | Add the missing split APKs. Select the whole split set from the same source. |
| `INSTALL_FAILED_INVALID_APK` | The file is truncated, corrupt or not an APK. Re-download it. |
| OBB is not used by the game | Check that the filename version matches the installed app, that the package matches, and that the file is under `/sdcard/Android/obb/<package>/`. |
| `adb push` is denied | Make sure the device is unlocked and the ADB connection is authorized. The tool creates the OBB folder with `mkdir -p` first. |
| XAPK has no usable APKs | The archive may be encrypted or use an unsupported variant. Extract it and add the APK and OBB files directly. |

## What is shown

Android does not expose reliable human-readable app labels through shell, so package IDs are the
primary name. The list shows:

| Field | Meaning |
|---|---|
| Package | Android package ID, with version code, UID and process count folded in |
| Type | `User`, `System` or `System (updated)` |
| State | `Enabled`, `Disabled` or `Removed for user 0` |
| Running | Whether matching processes are currently running |
| OOM | Most important OOM class among matching processes |
| Size | Sortable active APK or install-directory size |
| CPU 5m | Sortable summed CPU percentage from `dumpsys cpuinfo` |
| RSS / GPU mem | Sortable summed process RSS and GPU memory |
| Threads | Sortable summed process thread count |
| Installer | Installing package, for example Play Store |

**Size** uses `du -sk` on the active install path. This is the `/data/app` package directory when
updated, otherwise the base APK. It excludes app data and cache, which remain in the root detail
view.

The header also shows snapshot totals for **CPU 5m**, **RSS**, **GPU mem** and **Size** across the
listed packages.

### Process usage snapshot

The usage columns come from one process snapshot taken with the list fetch. **CPU 5m** is the
~5-minute `dumpsys cpuinfo` value. **RSS** is summed `ps` RSS, not unique or shared memory.
**GPU mem** is summed per-process GPU memory from `dumpsys gpu`, not utilisation. **Threads** and
**OOM** come from `/proc/<pid>/stat` and `/proc/<pid>/oom_score_adj`. Processes match the package
ID or its `:service` names. Press **Refresh** for a new snapshot.

Selecting a package adds version name and code, min and target SDK, first install and last update
time, code path, data directory, primary ABI, package flags, requested permission count, per-user
installed state, APK paths including splits, and matching process CPU, RSS, GPU memory, threads
and OOM class from `dumpsys package`, `pm path` and the process snapshot.

### System vs user vs stock apps

- **User** packages were installed by the user or an app store. They can be disabled or fully
  uninstalled.
- **System** packages are part of the factory image. Android Settings normally does not offer
  uninstall for these. The Apps tool can disable them or remove them for user 0. The factory APK
  stays in the image, and **Restore** can reinstall it for user 0.
- **System (updated)** packages are factory packages with an update installed under `/data`. They
  are treated as system packages for safety.

Critical packages are protected by the tool itself. **Disable**, **Remove for user 0** and
**Uninstall** are not offered for them. The entry stays visible with a **Critical** badge so the
reason is clear. **Enable** and **Restore** remain available where applicable. The tool does not
bypass protection by deleting files or remounting the system partition.

## Actions

| Action | Command used | Reversible? | Notes |
|---|---|---|---|
| Disable | `pm disable-user --user 0 <pkg>` | Yes, with Enable | Stops the package's components for user 0. |
| Enable | `pm enable --user 0 <pkg>` | n/a | Re-enables a disabled package. |
| Remove for user 0 | `pm uninstall --user 0 <pkg>` | Yes, with Restore for system packages | Keeps the factory APK in the system image. User data may be deleted. |
| Restore | `cmd package install-existing --user 0 <pkg>` | n/a | Restores an existing system package for user 0. Does not restore deleted data. |
| Uninstall | `pm uninstall <pkg>` | No, reinstall from source | Only shown for user-installed packages. Removes the app and its data. |

Action buttons are only offered when the package state supports them. The backend re-validates the
package and action before running anything, and rejects destructive actions for critical packages
even if the API is called directly.

## Performance overrides (Game Mode)

For packages that support Android game modes, the detail dialog also shows **Performance
overrides**:

```sh
cmd game list-modes <package>
cmd game list-configs <package>
cmd game set --fps 90 --downscale 0.8 <package>
cmd game reset <package>
```

- **FPS cap**: 30, 45, 60, 90 or Off.
- **Render scale**: 90%, 80%, 70%, 60%, 50% or Off.
- **Apply** sets a custom Game Mode intervention.
- **Reset** removes the intervention and restores the device configuration.

This uses Android's Game Mode interventions, not a general per-app resolution control. It is only
offered when `cmd game list-modes` reports `custom` support. On this build that is limited to a few
titles, such as Beat Saber, Moonlight XR, NBA 2K and Suzerain. Most apps report `unsupported`.

Render scale is a buffer scale factor, not an exact pixel resolution. The documented FPS values do
not include 72 Hz. The app must be restarted after applying a downscale. Critical packages are
read-only for performance changes. Every change is confirmed and appended to
`reports/apps/app-actions.jsonl`.

## Confirmation and critical packages

Every action opens a dialog with the package ID, an explanation and the exact command that will
run. Data-loss actions (remove for user 0 and uninstall) require an acknowledgement checkbox.

The critical list follows the [do-not-disable guidance](gxr-findings/debloat.md#do-not-disable).
It includes SystemUI, OpenXR and XR broker components, Play services, WebView, perception and
calibration packages, the XR launcher, network stack, Wi-Fi overlays, `com.qualcomm.*` and
`vendor.*` components.

- **Disable**, **Remove for user 0** and **Uninstall** are blocked for critical packages.
- **Enable** and **Restore** remain available so a previously changed package can be recovered.

## Root details (optional)

Core actions use normal shell `pm`, and root is not required.

When **Root details** is enabled in a package detail view, GXR Manager uses read-only `su -c` to
show app data and cache size:

```sh
su -c id
su -c 'du -sk /data/user/0/<pkg> /data/user_de/0/<pkg> /data/user/0/<pkg>/cache 2>/dev/null'
```

Root is never requested automatically. Enabling root details may show a KernelSU or Magisk prompt.
Root does not unlock deletion of protected system APKs. The tool does not remount or modify the
system image.

## Safety

- Recording, live preview, diagnostics and exported reports remain read-only. See
  [device-change safety](MANAGER.md#device-change-safety).
- Actions require the local API token and confirmation. Package IDs and filenames are validated,
  uploaded bytes stay in `apps-staging/`, and actions are logged to
  `reports/apps/app-actions.jsonl` and excluded from offline reports.

## Troubleshooting

| Symptom | What to try |
|---|---|
| `could not list packages` | Reconnect ADB and press **Refresh**. Check that `pm list packages` works in `adb shell`. |
| Action says `Failure [...]` | Android rejected the change. The package may be protected, already removed, or not support the action in its current state. |
| Package disappeared after removal | Switch the filter to **Removed** and press **Restore** (system packages only). |
| A feature broke after disabling a package | Re-enable it in the **Removed** or disabled view, or **Restore** it, then reboot the headset if needed. |

For debloat context and package lists, see
[background processes and debloat](gxr-findings/debloat.md).
