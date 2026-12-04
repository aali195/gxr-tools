# Home environments

[Documentation home](../README.md) | [GXR Manager homes guide](../HOMES.md) | [Creator specification](../HOME_CREATOR.md)

**Device:** Samsung Galaxy XR (SM-I610), Android 14, Samsung Home
`com.samsung.android.app.xr.home` version `1.0.02.4`, KernelSU root.

This page records how the stock Home app discovers environments, the two
installation paths, the private preference format, and what a custom home may
contain. It is community/reverse-engineering knowledge, not a Samsung SDK.

## In plain terms

Samsung Home accepts two kinds of home environment:

1. **Installed environment packages** that declare `vst.3d.environment` and use
   one of twelve fixed environment names.
2. **Downloaded environment APKs** stored inside Home's private data directory
   and listed in a Home preference. This path is normally used by the Galaxy
   Store and is not restricted to the twelve names.

The second path is what allows GXR Manager to add multiple custom homes without
installing apps, without touching stock packages, and without the slot
collision that the Black Home project had to work around.

An APK container is still required because Home reads the model, skybox,
thumbnail and audio through `AssetManager` from an APK. GXR Home Creator builds
that container and GXR Manager places it; the user never handles an APK.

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

At investigation time the applied environment was
`com.google.environments.dark`, name `dark`, theme `night`.

## Installed-package discovery

`EnvironmentListManager.getGGPreloadedEnvApps()` calls:

```java
PackageManager.getInstalledApplications(128) // GET_META_DATA
```

and keeps packages whose manifest contains:

```xml
<meta-data android:name="vst.3d.environment" android:value="true" />
```

For each match it reads `assets/environment_list.xml` and adds that package's
`<environment>` entries. It then filters every entry against this hard-coded
name list, in this order:

```
sna, deathvalley, glenncoe, dark, rn-11, snow, rn,
so-02, so, interior, tutorial, abstract-02
```

Consequences:

- An installed package cannot invent a new environment name.
- Two installed packages that use the same name conflict; Home picks the first
  match in its installed-package order. This is why Black Home used `snow` and
  required uninstalling stock Snow for user 0.
- The four free names on this firmware are currently `so`, `interior`,
  `tutorial` and `abstract-02`. Installing custom packages in those slots works
  but is limited and can conflict with future Galaxy Store installs.

## Downloadable-environment discovery

`EnvironmentUtils.getEnvSetupType()` decides:

| Condition | Setup type |
|---|---|
| package is Home itself | `TYPE_DEFAULT` |
| package is installed | `TYPE_PRELOADED` |
| package is not installed | `TYPE_DOWNLOADABLE` |

For a downloadable environment Home looks for:

```
/data/user/0/com.samsung.android.app.xr.home/apk/<packageName>.apk
```

and reads the descriptor from inside that APK:

```
assets/resources/<name>/environment_information_jxr.xml
```

The list of downloadable environments comes from Home's **device-protected**
preference file:

```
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

`EnvironmentListUpdateManager.mergeUpdateList()` runs **after** the twelve-name
filter, so downloaded entries bypass the whitelist. `productName` is used as the
resource folder name for the downloaded APK; the display name comes from the
APK's `android:label`.

This is the root-only path used by GXR Manager.

## Signature preference

`ApkResource.isApkResourcesAvailable()` verifies a downloaded APK against a
per-package device-protected preference:

```
/data/user_de/0/com.samsung.android.app.xr.home/shared_prefs/<packageName>.xml
```

```xml
<map>
  <string name="download_apk_signature">...</string>
</map>
```

The value is **not** a hexadecimal certificate fingerprint. The decompiled code
appends each certificate-signature byte with `StringBuilder.append(byte)`, which
uses signed decimal:

```python
"".join(str(b if b < 128 else b - 256) for b in certificate.signature)
```

If the value does not match, Home deletes the APK and resets the current
environment. GXR Tools computes the value from the APK's v2/v3 signing
certificate.

## Thumbnails and filtering

`EnvironmentData.getThumbnailDrawable()` for a downloadable environment first
tries:

```
assets/resources/<productName>/thumbnail/<thumbnail>
```

and falls back to Home's data directory:

```
/data/user/0/com.samsung.android.app.xr.home/thumbnail/<thumbnail>
```

After loading the environment list, Home removes entries whose thumbnail could
not be loaded. A missing thumbnail therefore makes a custom home silently
disappear.

The bundled sample writes both an APK thumbnail and a fallback Home thumbnail.

## Store refresh and `last_update_time`

`mds_pick_data.xml` also stores:

```xml
<long name="last_update_time" value="..." />
```

Home refreshes the Galaxy Store environment list at most once per day when the
network is available. `EnvironmentListUpdateManager.setUpdateListFromServer()`
replaces `server_data` with the server's list.

GXR Manager's freeze toggle sets `last_update_time` to a far-future value
(`4102444800000`, 2100-01-01) while custom environments are deployed. With the
freeze off, Home may remove custom entries at its next refresh; the APK files
remain and can be re-synced.

## Applying an environment

The applied environment is stored in device-protected preferences:

```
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

GXR Manager deliberately does **not** write this during normal use. It deploys
or removes an environment, then opens:

```
com.samsung.android.app.xr.home/.SettingsActivity
```

and the user selects the home in the headset picker. Home itself writes
`environment.xml` and renders the environment. This avoids duplicating Home's
save/apply logic.

A recovery-only reset may write a known-good default (`sna`) if Home is in a bad
state.

## Auto theme

All four stock environment APKs (`snow`, `dark`, `deathvalley`, `glenncoe`)
include a third picker environment named `auto` before `day` and `night`:

```xml
<environment>
  <name>auto</name>
  <path>resources/<name>/auto</path>
  <thumbnail><name>_auto.png</thumbnail>
</environment>
```

The `auto` folder contains only that thumbnail; it has no model or skybox. When
the saved theme is `auto`, Home compares `appliedTheme` with
`EnvironmentUtils.getThemeByTime()` and re-applies through
`TimeTickEventManager` when they differ. The decompiled rule is fixed to the
local clock, not sunrise/sunset or location:

```java
hour = Integer.parseInt(new SimpleDateFormat("HH", Locale.US).format(new Date()));
return (hour < 5 || hour >= 18) ? "night" : "day";
```

So Auto is day from 05:00 through 17:59 and night from 18:00 through 04:59.
The manager does not synthesize this entry; the creator can, when the project
has `day` and `night` variants of the same source type and `auto: true`.

## Environment asset format

A data-only environment APK contains:

```
AndroidManifest.xml
resources.arsc                         # 40-byte empty table is sufficient
assets/environment_list.xml
assets/resources/<name>/environment_information_jxr.xml
assets/resources/<name>/day/<model>.glb
assets/resources/<name>/day/<ibl>.zip
assets/resources/<name>/day/<thumbnail>.png
assets/resources/<name>/thumbnail/<thumbnail>.png
```

The JXR descriptor used by this firmware:

```xml
<information>
  <themeSupport>true</themeSupport>
  <environment>
    <name>day</name>
    <path>resources/blackvoid/day</path>
    <thumbnail>blackvoid.png</thumbnail>
    <skybox>lighting.zip</skybox>
    <model>black.glb</model>
  </environment>
</information>
```

Supported optional fields observed in stock descriptors:

- `<ambientSound>` — OGG audio
- `<animationName>` — glTF animation clip
- `<effect>` + `<effectParameter>` — currently the built-in water effect

## 3D assets

Home loads the visible geometry and skybox texture from the GLB through
`GltfModel.create()`. Stock environments are multi-mesh GLBs up to roughly
27 MB. A custom GLB may contain:

- multiple meshes/nodes
- embedded JPEG, PNG or KTX2 textures
- PBR/unlit materials, alpha, emissive, etc.
- glTF node/morph animations
- a large background/sky mesh

Android XR guidance:

- keep the GLB around 80 MB or less
- keep geometry within a roughly 200 m view distance
- keep each geometry patch around 10k vertices or less
- prefer KTX2 textures with mipmaps

The IBL ZIP is separate from the visible texture. It is used for image-based
lighting, and Home calls `ExrImage.createFromZip()` on it. A missing or invalid
ZIP can fail the environment. The stock ZIP contains a `black_skybox/` cubemap
with `m0`–`m3` mip levels and `sh.txt`.

## Shader effects

Home does **not** load arbitrary GLSL or custom shaders.

`EffectManager` uses Android XR's built-in `androidx.xr.scenecore.WaterMaterial`.
It parses a `WaterEffectInfo` XML with:

- `name` (`water`)
- `mesh_name` (`SM_Water` in the stock Oceanscape)
- `reflection_texture` (cubemap ZIP)
- `normal_map_texture`
- optional `alpha_map_texture`
- `normal_tilting`, `normal_speed`
- `alpha_step_multiplier`, `normal_z`, `normal_boundary`

Animation is available through glTF clips. Particle systems, custom
post-processing and custom shader graphs are not supported by this format.

## Deployment and rollback contract

GXR Manager's deployment path (sample and imported homes):

1. Backs up `environment.xml` and `mds_pick_data.xml` locally and to
   `/data/local/tmp`.
2. Stops Home and verifies it stopped.
3. Copies the APK to Home's `apk/` directory.
4. Writes the per-package signature preference.
5. Merges one `server_data` entry, preserving store entries.
6. Optionally sets the freeze timestamp.
7. Copies a fallback thumbnail.
8. Starts Home and opens the picker.
9. On failure, stops Home if needed, restores the prefs backup, removes created
   files, and restarts Home.

Nothing outside Home's private data is modified. No package manager state,
stock APK, system partition, SELinux mode or kernel state changes.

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

Restore prefs from the manager's backup if needed, then start Home. The manager
performs the same steps with ownership and SELinux context handling.

## Open risks

- The format is undocumented and may change with a Home update.
- A malformed preference file or descriptor can make Home fail or fall back.
- Wrong owner/mode/SELinux context prevents Home from reading the files.
- The store refresh can overwrite `server_data` unless frozen.
- JPEG/PNG textures in an environment GLB need an on-device render test; stock
  uses KTX2.
- Large assets can affect thermals and performance; use GXR Profiler to compare
  before/after runs.

## Decompiled references

- `com.samsung.android.app.xr.home.environment.list.EnvironmentListManager`
- `EnvironmentListUpdateManager`
- `EnvironmentData`
- `EnvironmentUtils`
- `ResourceManager`
- `ApkResource`
- `EffectManager`
- `WaterEffectInfo`
- `EnvManager`
- `SettingsActivity`

## Credits

The community guide that first documented the installed-package slot format is
u/nazga's [“Adding custom home environments”](https://www.reddit.com/r/Galaxy_XR/comments/1w90k6v/adding_custom_home_environments/).
The [Black Home / galaxyxr-custom-home](https://github.com/booinspace/galaxyxr-custom-home)
project demonstrated the installed-package path and recovery steps. GXR Tools
generates its own sample assets and does not redistribute stock Samsung assets.
