# Home environment APK format

[Documentation home](../README.md) | [GXR Manager homes guide](../HOMES.md) | [Creator guide](../HOME_CREATOR.md) | [Home discovery](home-environments.md)

**Device:** Samsung Galaxy XR (SM-I610), Android 14, Samsung Home
`com.samsung.android.app.xr.home` version `1.0.02.4`, KernelSU root.

How a data-only home environment APK is laid out and deployed. This is community
reverse-engineering, not a Samsung SDK. The [Home discovery page](home-environments.md) covers how
Home finds, verifies and applies environments.

## Environment asset format

A data-only environment APK contains:

```text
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

- `<ambientSound>`: OGG audio
- `<animationName>`: glTF animation clip
- `<effect>` and `<effectParameter>`: currently the built-in water effect

## Auto theme

All four stock environment APKs (`snow`, `dark`, `deathvalley`, `glenncoe`) include a third picker
environment named `auto` before `day` and `night`:

```xml
<environment>
  <name>auto</name>
  <path>resources/<name>/auto</path>
  <thumbnail><name>_auto.png</thumbnail>
</environment>
```

The `auto` folder contains only that thumbnail. It has no model or skybox. When the saved theme is
`auto`, Home compares `appliedTheme` with `EnvironmentUtils.getThemeByTime()` and re-applies
through `TimeTickEventManager` when they differ. The rule uses the local clock, not sunrise,
sunset or location:

```java
hour = Integer.parseInt(new SimpleDateFormat("HH", Locale.US).format(new Date()));
return (hour < 5 || hour >= 18) ? "night" : "day";
```

Auto is day from 05:00 through 17:59 and night from 18:00 through 04:59. The manager does not
synthesize this entry. The creator can add it when the project has `day` and `night` variants of
the same source type and `auto: true`.

## 3D assets

Home loads the visible geometry and skybox texture from the GLB through `GltfModel.create()`.
Stock environments are multi-mesh GLBs up to roughly 27 MB. A custom GLB may contain multiple
meshes and nodes, embedded JPEG, PNG or KTX2 textures, PBR or unlit materials, alpha, emissive
and other standard material features, glTF node and morph animations, and a large background or
sky mesh.

Android XR guidance:

- keep the GLB around 80 MB or less
- keep geometry within a roughly 200 m view distance
- keep each geometry patch around 10k vertices or less
- prefer KTX2 textures with mipmaps

The IBL ZIP is separate from the visible texture. Home uses it for image-based lighting and calls
`ExrImage.createFromZip()` on it. A missing or invalid ZIP can fail the environment. The stock ZIP
contains a `black_skybox/` cubemap with `m0` to `m3` mip levels and `sh.txt`.

## Shader effects

Home does **not** load arbitrary GLSL or custom shaders.

`EffectManager` uses Android XR's built-in `androidx.xr.scenecore.WaterMaterial`. It parses a
`WaterEffectInfo` XML with:

- `name` (`water`)
- `mesh_name` (`SM_Water` in the stock Oceanscape)
- `reflection_texture` (cubemap ZIP)
- `normal_map_texture`
- optional `alpha_map_texture`
- `normal_tilting`, `normal_speed`
- `alpha_step_multiplier`, `normal_z`, `normal_boundary`

Animation is available through glTF clips. Particle systems, custom post-processing and custom
shader graphs are not supported by this format.

## Deployment and rollback

GXR Manager backs up `environment.xml` and `mds_pick_data.xml` locally and to `/data/local/tmp`,
then stops Home and verifies it stopped. It copies the APK to Home's `apk/` directory, writes the
per-package signature preference, merges one `server_data` entry while preserving store entries,
optionally sets the freeze timestamp, and copies a fallback thumbnail.

It then starts Home and opens the picker. On failure, it stops Home if needed, restores the prefs
backup, removes created files and restarts Home. Nothing outside Home's private data is modified.
No package manager state, stock APK, system partition, SELinux mode or kernel state changes.

The [Home discovery page](home-environments.md) credits the community guides that documented the
slot format, deployment and recovery path.
