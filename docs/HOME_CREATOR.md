# GXR Home Creator

[Documentation home](README.md) | [Homes guide](HOMES.md) | [Home findings](gxr-findings/home-environments.md) | [APK format](gxr-findings/home-environment-format.md)

`gxr-home-creator` builds signed, data-only Galaxy XR home environments. It is a standalone
program and Python package and never talks to ADB. GXR Manager imports the `.gxrhome` output and
uploads it to the headset.

The windowed `gxr-home-creator.exe` opens the editor. `gxr-home-creator-cli.exe` is the scriptable
build. From source, run `gxr-home-creator ui`, or use `--browser` on Linux. See the
[Linux guide](LINUX.md).

## Commands

```powershell
gxr-home-creator-cli.exe pano day.jpg --name "My Home" --package dev.gxr.homes.myhome `
    --environment myhome --yaw 0 --size 8k -o homes/exports/myhome.gxrhome
gxr-home-creator-cli.exe build home.project.json -o homes/exports/myhome.gxrhome
gxr-home-creator-cli.exe validate home.project.json
gxr-home-creator-cli.exe preview home.project.json -o preview/
gxr-home-creator-cli.exe inspect homes/exports/myhome.gxrhome
gxr-home-creator-cli.exe unpack homes/exports/myhome.gxrhome -o work/myhome
gxr-home-creator-cli.exe bundle work/myhome -o homes/exports/myhome.gxrhome
gxr-home-creator-cli.exe keygen
```

Keys, projects and exports live in the runtime folder:

```text
homes/
  keys/
    home-key.pem
    home-cert.pem
  projects/
    myhome/
      project.json
      assets/
        day/
          panorama.jpg
          thumbnail.png
          ambient.ogg       # or ambient.opus
  exports/
    myhome.gxrhome
```

## Panorama mode

- Input is a 2:1 equirectangular image in JPG, PNG or WebP, at least 1024 px wide and up to 200 MB.
- Output is 4K (4096) or 8K (8192), single-pass Lanczos, JPEG quality 98, 4:4:4.
- 8192 is Home's maximum texture width. Wider textures fail with `Failed to create Texture`.
  Higher resolution needs split textures or KTX2.
- The visible environment is an inside-out unlit sphere GLB with the chosen yaw at the front.
  Home still requires a `<skybox>` resource, so the creator writes a tiny black placeholder IBL
  ZIP. Omitting it crashes Home with
  `FileNotFoundException resources/<environment>/<variant>/`.
- The creator generates perspective thumbnails for the picker and each variant.
- Custom GLB or model and IBL inputs are not accepted. Those fields are build internals.
  Reintroducing user meshes or custom lighting would need a new schema, lit-mesh design and
  headset validation.

## Variants and Auto

Every variant is a panorama variant. `auto: true` requires variants named `day` and `night`. Home
resolves Auto by local clock time:

- `05:00` to `17:59` uses `day`
- `18:00` to `04:59` uses `night`

The creator writes `resources/<environment>/auto/auto.png` as a day/night split thumbnail, prepends
the matching `<environment>` entry to the descriptor and records `"auto": true` in the manifest.

```json
{
  "schema": 1,
  "package": "dev.gxr.homes.myhome",
  "environment": "myhome",
  "name": "My Home",
  "versionCode": 1,
  "versionName": "1.0",
  "size": "8k",
  "quality": 98,
  "auto": true,
  "variants": {
    "day": {
      "panorama": "day.jpg",
      "thumbnail": "day.png",
      "ambientSound": "day.ogg",
      "yaw": 0
    },
    "night": {
      "panorama": "night.jpg",
      "thumbnail": "night.png",
      "ambientSound": "night.ogg",
      "yaw": 180
    }
  }
}
```

- Variant names become resource folders and descriptor theme names.
- `size` and `quality` can be global or per variant.
- Effects such as the built-in water material are rejected for now.

## Audio

- OGG Vorbis and OGG Opus are accepted. The codec is detected from the first OGG packet. Files
  may use `.ogg` or `.opus`.
- Home attaches `SoundFieldAttributes(FIRST_ORDER)` to its ambient player and requires four
  channels. Mono and stereo sources are converted during build to 4-channel Ogg Vorbis
  first-order ambisonics (W/Y horizontal soundfield). Four-channel sources are stored unchanged.
- Each sound is stored as `<variant>.ogg` inside the APK. Limit is 25 MB per source variant.

## `.gxrhome` bundle

```text
home.apk       signed data-only Home environment APK
home.json      package, variants, hashes, signature and sizes
thumbnail.png  picker thumbnail
project.json   source project with relative asset paths
previews/      generated previews and asset metadata
README.txt     explanation of the contents
```

Open it in GXR Manager with **Homes > Import .gxrhome**, or rename it to `.zip` to inspect it. The
manager validates the manifest, APK hash, package and signature.

## Signing

APKs use Signature Scheme v2 and v3. The local key is generated on first use under `homes/keys/`
and should be backed up with the home library. If it is lost, deployed packages must be re-signed
and their signature preferences updated.

The vendored signing implementation is public-domain code from
[`sign-apk-py`](https://github.com/adityatelange/sign-apk-py). The license is in
`gxr_tools/home_creator/vendor/sign_apk/LICENSE`.

## Editor

![Creator editor](screenshots/creator/editor.png)

The editor has three areas:

- **Projects/settings**: recent projects, package and environment, version, Auto day/night,
  texture size and JPEG quality.
- **Variants/assets**: panorama, thumbnail and ambient audio per variant. **Build .gxrhome** is
  enabled only when the project is valid.
- **Preview**: three.js panorama, audio waveform and player, and picker card. The yaw slider sets
  the forward view.

The creator remembers the last open project. Deleting a project removes `homes/projects/<name>`
and its `homes/library` copy. Exported `.gxrhome` bundles are kept.

The `preview` CLI command emits panorama and thumbnail previews plus `report.json`.

## Dependencies

Dependencies are declared in `pyproject.toml`. The editor vendors three.js r160 for the WebGL
preview. The license is in `gxr_tools/home_creator/server/web/vendor/three/LICENSE`.

## Non-goals

- Installing or modifying stock Samsung environments
- Writing Home preferences
- Custom shaders or particle systems
- Redistributing stock Samsung assets
- User-supplied GLB models or custom IBL/HDR lighting (future investigation)
