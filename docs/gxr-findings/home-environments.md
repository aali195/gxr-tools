# Home environments

[Documentation home](../README.md) | [GXR Manager homes guide](../HOMES.md) | [Creator guide](../HOME_CREATOR.md) | [APK format](home-environment-format.md)

**Device:** Samsung Galaxy XR (SM-I610), Android 14, Samsung Home
`com.samsung.android.app.xr.home` version `1.0.02.4`, KernelSU root.

How the stock Home app discovers environments, both installation paths, and the private
preference format. This is community reverse-engineering, not a Samsung SDK. The
[APK format page](home-environment-format.md) covers assets, descriptors, Auto theme, deployment
and rollback.

## In plain terms

Samsung Home accepts two kinds of home environment:

1. **Installed environment packages** that declare `vst.3d.environment` and use one of twelve
   fixed environment names.
2. **Downloaded environment APKs** stored inside Home's private data directory and listed in a
   Home preference. This path is used by the Galaxy Store and is not restricted to the twelve
   names.

The second path lets GXR Manager add custom homes without installing apps, touching stock
packages, or hitting the slot collision that the Black Home project worked around. An APK
container is still required because Home reads the model, skybox, thumbnail and audio through
`AssetManager`. GXR Home Creator builds that container and GXR Manager places it.

## Stock state observed

| Environment | Package | Internal name | Source |
|---|---|---|---|
| Oceanscape | `com.samsung.android.app.xr.home` | `sna` | Built into Home |
| Autumn hill | `com.samsung.android.app.xr.home` | `rn-11` | Built into Home |
| Spring Breeze | `com.samsung.android.app.xr.home` | `rn` | Built into Home |
| Nature villa | `com.samsung.android.app.xr.home` | `so-02` | Built into Home |
| Frozen Tundra | `com.google.environments.snow` | `snow` | Installed |
| Black Sands | `com.google.environments.dark` | `dark` | Installed |
| Desert Vista | `com.google.environments.deathvalley` | `deathvalley` | Installed |
| Northern Highlands | `com.google.environments.glenncoe` | `glenncoe` | Installed |
| Desert sands | `com.samsung.android.app.xr.home.wallpaper_01` | `so` | Store entry |
| In the clouds | `...wallpaper_02` | `interior` | Store entry |
| Blooming dunes | `...wallpaper_tutorial` | `tutorial` | Store entry |
| Seongsan | `...wallpaper_05` | `abstract-02` | Store entry |

At investigation time the applied environment was `com.google.environments.dark`, name `dark`,
theme `night`.

## Installed-package discovery

`EnvironmentListManager.getGGPreloadedEnvApps()` calls:

```java
PackageManager.getInstalledApplications(128) // GET_META_DATA
```

and keeps packages whose manifest contains:

```xml
<meta-data android:name="vst.3d.environment" android:value="true" />
```

For each match it reads `assets/environment_list.xml` and adds that package's `<environment>`
entries. It then filters every entry against this hard-coded list, in this order:

```text
sna, deathvalley, glenncoe, dark, rn-11, snow, rn,
so-02, so, interior, tutorial, abstract-02
```

Consequences:

- An installed package cannot invent a new environment name.
- Two installed packages that use the same name conflict. Home picks the first match in its
  installed-package order. This is why Black Home used `snow` and required uninstalling stock
  Snow for user 0.
- The four free names on this firmware are `so`, `interior`, `tutorial` and `abstract-02`.
  Installing custom packages in those slots works but can conflict with future Galaxy Store
  installs.

## Downloadable-environment discovery

`EnvironmentUtils.getEnvSetupType()` returns `TYPE_DEFAULT` for Home itself, `TYPE_PRELOADED` for
an installed package and `TYPE_DOWNLOADABLE` for a package that is not installed.

For a downloadable environment, Home looks for:

```text
/data/user/0/com.samsung.android.app.xr.home/apk/<packageName>.apk
```

and reads the descriptor from:

```text
assets/resources/<name>/environment_information_jxr.xml
```

The list of downloadable environments comes from Home's **device-protected** preference file:

```text
/data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/mds_pick_data.xml
```

with a `server_data` JSON string:

```json
[
  {
    "packageName": "com.samsung.android.app.xr.home.wallpaper_01",
    "productName": "Desert sands",
    "thumbnail": "com.samsung.android.app.xr.home.wallpaper_01.png",
    "versionCode": 251223001
  }
]
```

`EnvironmentListUpdateManager.mergeUpdateList()` runs **after** the twelve-name filter, so
downloaded entries bypass the whitelist. `productName` is used as the resource folder name for the
downloaded APK. The display name comes from the APK's `android:label`. This is the root-only path
used by GXR Manager.

## Signature preference

`ApkResource.isApkResourcesAvailable()` verifies a downloaded APK against a per-package
device-protected preference:

```text
/data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/<packageName>.xml
```

```xml
<map>
  <string name="download_apk_signature">...</string>
</map>
```

The value is **not** a hexadecimal certificate fingerprint. The decompiled code appends each
certificate-signature byte with `StringBuilder.append(byte)`, which uses signed decimal:

```python
"".join(str(b if b < 128 else b - 256) for b in certificate.signature)
```

If the value does not match, Home deletes the APK and resets the current environment. GXR Tools
computes the value from the APK's v2 and v3 signing certificate.

## Thumbnails and filtering

For a downloadable environment, `EnvironmentData.getThumbnailDrawable()` tries
`assets/resources/<productName>/thumbnail/<thumbnail>` first, then
`/data/user/0/com.samsung.android.app.xr.home/thumbnail/<thumbnail>`.

Home removes entries whose thumbnail could not be loaded, so a missing thumbnail makes a custom
home silently disappear. The bundled sample writes both an APK thumbnail and a fallback Home
thumbnail.

## Store refresh and `last_update_time`

`mds_pick_data.xml` also stores:

```xml
<long name="last_update_time" value="..." />
```

Home refreshes the Galaxy Store list at most once per day when the network is available.
`EnvironmentListUpdateManager.setUpdateListFromServer()` replaces `server_data` with the server's
list.

GXR Manager's freeze toggle sets `last_update_time` to `4102444800000` (2100-01-01) while custom
environments are deployed. With the freeze off, Home may remove custom entries at its next
refresh. The APK files remain and can be re-synced.

## Applying an environment

The applied environment is stored in device-protected preferences:

```text
/data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/environment.xml
```

```json
{
  "appliedTheme": "night",
  "envName": "dark",
  "envType": "TYPE_UNKNOWN",
  "isAmbientSoundEnabled": false,
  "packageName": "com.google.environments.dark",
  "theme": "night"
}
```

GXR Manager does **not** write this during normal use. It deploys or removes an environment,
then opens `com.samsung.android.app.xr.home/.SettingsActivity` and the user selects the home in
the headset picker. Home writes `environment.xml` and renders the environment. A recovery-only
reset may write a known-good default (`sna`) if Home is in a bad state.

## Recovery commands

Read-only inspection:

```sh
adb shell su -c "cat /data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/environment.xml"
adb shell su -c "cat /data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/mds_pick_data.xml"
adb shell su -c "ls -la /data/user/0/com.samsung.android.app.xr.home/apk"
```

Remove one managed sample:

```sh
adb shell su -c "am force-stop com.samsung.android.app.xr.home"
adb shell su -c "rm -f /data/user/0/com.samsung.android.app.xr.home/apk/dev.gxr.samples.blackvoid.apk"
adb shell su -c "rm -f /data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/dev.gxr.samples.blackvoid.xml"
adb shell am start -a android.intent.action.MAIN -c android.intent.category.HOME
```

Restore prefs from the manager's backup if needed, then start Home. The manager performs the same
steps with ownership and SELinux context handling.

## Open risks

- The format is undocumented and may change with a Home update.
- A malformed preference file or descriptor can make Home fail or fall back.
- Wrong owner, mode or SELinux context prevents Home from reading the files.
- The store refresh can overwrite `server_data` unless frozen.
- JPEG and PNG textures in an environment GLB need an on-device render test. Stock uses KTX2.
- Large assets can affect thermals and performance. Use GXR Profiler to compare before and after
  runs.

The manager backs up preferences, verifies Home has stopped, and rolls back created files on
failure. See [deployment and rollback](home-environment-format.md#deployment-and-rollback).

## Credits

The community guide that first documented the installed-package slot format is u/nazga's
[Adding custom home environments](https://www.reddit.com/r/Galaxy_XR/comments/1w90k6v/adding_custom_home_environments/).
The [Black Home / galaxyxr-custom-home](https://github.com/booinspace/galaxyxr-custom-home)
project demonstrated the installed-package path and recovery steps. GXR Tools generates its own
sample assets and does not redistribute stock Samsung assets.
