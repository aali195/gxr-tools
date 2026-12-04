# GXR Manager: Homes

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Findings](gxr-findings/home-environments.md) | [Creator guide](HOME_CREATOR.md)

The **Homes** tab lists Galaxy XR home environments, imports `.gxrhome` bundles,
deploys and removes custom homes, freezes Home's Galaxy Store refresh, and opens
the headset's environment picker.

> **Experimental.** This uses Samsung Home's undocumented downloadable-
> environment format. A future Home update may change it. Stock environments are
> not modified.

## Requirements and root

- Galaxy XR (SM-I610) with Samsung Home `com.samsung.android.app.xr.home`
- Root (KernelSU on the tested unit)
- Headset connected over ADB
- A writable folder next to `gxr-manager.exe` for backups and staging

Custom homes use Home's private `apk/` directory and device-protected
preferences, so importing, deploying, removing and freezing require root.
Without root the tab can list built-in and installed environments and open the
picker, but it cannot read or change custom, store or downloaded entries.

There is no supported non-root way to add arbitrary homes. Android can install a
package declaring `vst.3d.environment` without root, but Home accepts only twelve
fixed environment names and conflicts with names already in use. The manager
does not implement that path.

## Multiple homes and the applied home

With root, homes are added alongside each other. Each bundle gets its own APK and
`server_data` entry, so a new home does not replace an existing one.

The manager refuses to update or remove the home that is currently applied,
because Home deletes an APK that is replaced while in use. The UI hides **Remove**
for the applied custom home and for an applied Black Void sample; switch to
another environment in the headset picker first. The picker button remains
available in both places.

## Sample: Black Void

Black Void is a generated, data-only black-cube environment containing no stock
Samsung assets. Deploying it:

1. Backs up `environment.xml` and `mds_pick_data.xml`.
2. Stops Home briefly.
3. Places the sample APK in Home's private `apk/` directory.
4. Writes the per-package signature preference.
5. Adds one `server_data` entry.
6. Optionally freezes the Galaxy Store refresh.
7. Starts Home and opens the environment picker.

The headset may flicker while Home restarts. Select **Black Void** in the picker;
the manager does not apply it for you.

## Freeze store refresh

Home normally refreshes its Galaxy Store list once a day, which can replace
`server_data` and remove custom entries. **Freeze store refresh** sets
`last_update_time` far into the future while custom homes are deployed; it is
recommended. Unfreezing restores normal refresh behavior. APK files stay on the
device, but entries may disappear until you import or deploy them again.

## Removing a home

Removal deletes the environment APK, its `download_apk_signature` preference,
the `server_data` entry and the fallback thumbnail. It does not touch installed
packages, stock environments or system partitions. Switch away from a home in
the headset picker before removing it.

## Import a home bundle

The manager does not build assets. Use
[`gxr-home-creator`](HOME_CREATOR.md) (or its CLI) to create a `.gxrhome`, then
choose **Import .gxrhome**. A bundle contains `home.apk`, `home.json`,
`thumbnail.png`, `project.json`, `previews/` and `README.txt`.

The review dialog shows the package, environment, variants, thumbnail, warnings
and the exact ADB commands. The manager validates the manifest, APK hash, package
and signature. Auto-theme bundles note that Home switches day/night at
05:00/18:00; ambient variants show whether audio was converted to 4-channel
first-order ambisonics.

Deployed bundles are also copied to `homes/library/<package>/` as a local record.
To deploy one again, import its original `.gxrhome`.

## Exports on this PC

The manager lists `.gxrhome` files found in `homes/exports` under **Exports on
this PC**. Each card shows the package, version and variants, plus one of:

- **Not installed** - offers **Install**
- **Update available** - offers **Update**
- **Installed** - no action

Install/Update stages the export into the same review dialog used by manual
imports, including the ADB command preview and confirmation. Without root the
status is unknown and the button is disabled. An applied home cannot be updated
until you switch to another environment in the headset picker.

## Safety

- Every action is confirmed in the local UI and blocked while GXR Profiler is
  recording.
- Confirmation dialogs list the exact `adb`/`su` commands. Runtime values such as
  `<id>`, `<stamp>`, `<owner>:<group>`, `<SELinux context>`, `<backup>`,
  `<staging>` and `<pid>` are placeholders; the list updates when the freeze
  option changes.
- Actions are logged to `reports/homes/home-actions.jsonl`; preferences are
  backed up under `homes/backups/` before each change.
- The manager never runs `pm install`, `pm uninstall`, `pm disable`, `pm clear`,
  and never edits `/system`, `/product` or `/vendor`.
- The manager restarts Home to reload preferences but does not replace the picker
  or force an environment selection.

## Recovery

If Home misbehaves after a deployment:

```sh
adb shell su -c "am force-stop com.samsung.android.app.xr.home"
# remove the custom APK and per-package preference, then restore
# mds_pick_data.xml from homes/backups/ or delete only the custom entry
adb shell am start -a android.intent.action.MAIN -c android.intent.category.HOME
```

The sample package is `dev.gxr.samples.blackvoid`. If the picker cannot open,
adb and root still work independently of Home; see the
[findings page](gxr-findings/home-environments.md#recovery-commands) for paths.

## Loading and thumbnails

The tab reads nothing until **Load home environments** is pressed, which avoids
blocking while wireless ADB reconnects. Later refreshes use **Refresh** and the
same 30-second reconnect wait as the other manager tools.

Thumbnails are extracted on demand by `/api/homes/thumbnail` and cached on the PC
under `homes/thumbs/`, keyed by source identity. **Clear thumbnail cache** removes
them. No thumbnail files are written to the headset. The Black Void thumbnail is
bundled because its sample ships with the manager.

## Environment sources

- **Built in** - Home's own catalogue
- **Installed** - environment packages installed on the headset
- **Store** - Galaxy Store entries Home knows but has not downloaded
- **Downloaded** - Galaxy Store APKs already in Home's private `apk/` directory
- **Custom** - manager-managed APKs in Home's private `apk/` directory

The **Applied** badge comes from Home's `environment.xml`, not from a manager
assumption. Applying a home is always done in the headset picker.

## Validation

Validated on a Galaxy XR with Home `1.0.02.4`: the sample and panorama homes
appeared in the picker, applied correctly, survived a reboot and were removed
without touching stock environments.

The installed-environment scan covers the Google environment packages, Home's
built-in catalogue and Home's downloaded/store entries. Arbitrary third-party
packages declaring `vst.3d.environment` are not scanned or imported.
