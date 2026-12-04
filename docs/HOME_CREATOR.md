# GXR Home Creator

[Documentation home](README.md) | [Homes guide](HOMES.md) | [Findings](gxr-findings/home-environments.md)

`gxr-home-creator` builds signed, data-only Galaxy XR home environments. It is a
standalone program and Python package; it never talks to ADB. GXR Manager imports
its `.gxrhome` output and uploads it to the headset.

The windowed `gxr-home-creator.exe` opens the editor; `gxr-home-creator-cli.exe`
is the scriptable build. The Python console command is `gxr-home-creator`.

## Commands

```powershell
gxr-home-creator ui --port 8768       # open the editor (source install)
gxr-home-creator ui --browser         # default browser instead of WebView2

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

Double-click `gxr-home-creator.exe` to open the editor; it accepts the same `ui`
options from a terminal.

Keys, projects and exports live next to the executable:

```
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

Source runs use the current directory, or `GXR_RUNTIME_DIR` when set.

## Panorama mode

- Input is a 2:1 equirectangular image (JPG, PNG or WebP), minimum 1024 px wide
  and up to 200 MB.
- Output is 4K (4096) or 8K (8192), single-pass Lanczos, JPEG quality 98, 4:4:4.
- 8192 is Home's maximum texture width. Wider textures fail with
  `Failed to create Texture`; higher resolution needs split textures or KTX2.
- The visible environment is an inside-out unlit sphere GLB with the chosen yaw
  at the front. Home still requires a `<skybox>` resource, so the creator writes
  a tiny black placeholder IBL ZIP. Omitting it crashes Home with
  `FileNotFoundException resources/<environment>/<variant>/`.
- The creator generates perspective thumbnails for the picker and each variant.
- Custom GLB/model and IBL inputs are not accepted. Those fields are build
  internals; reintroducing user meshes or custom lighting would need a new
  schema, lit-mesh design and headset validation.

## Variants and Auto

Every variant is a panorama variant. `auto: true` requires variants named `day`
and `night`; Home resolves Auto by local clock time:

- `05:00`–`17:59` -> `day`
- `18:00`–`04:59` -> `night`

The creator writes `resources/<environment>/auto/auto.png` as a day/night split
thumbnail, prepends the matching `<environment>` entry to the descriptor and
records `"auto": true` in the manifest.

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

- OGG Vorbis and OGG Opus are accepted; the codec is detected from the first OGG
  packet. Files may use `.ogg` or `.opus`.
- Home attaches `SoundFieldAttributes(FIRST_ORDER)` to its ambient player and
  requires four channels. Mono/stereo sources are converted during build to
  4-channel Ogg Vorbis first-order ambisonics (W/Y horizontal soundfield).
  Four-channel sources are stored unchanged.
- Each sound is stored as `<variant>.ogg` inside the APK. Limit 25 MB per source
  variant.

## `.gxrhome` bundle

```
home.apk       signed data-only Home environment APK
home.json      package, variants, hashes, signature and sizes
thumbnail.png  picker thumbnail
project.json   source project with relative asset paths
previews/      generated previews and asset metadata
README.txt     explanation of the contents
```

Open it in GXR Manager (**Homes → Import .gxrhome**) or rename it to `.zip` to
inspect it. The manager validates the manifest, APK hash, package and signature.

## Signing

APKs use Signature Scheme v2/v3. The local key is generated on first use under
`homes/keys/` and should be backed up with the home library: if it is lost,
deployed packages must be re-signed and their signature preferences updated.

The vendored signing implementation is public-domain code from
[`sign-apk-py`](https://github.com/adityatelange/sign-apk-py); the license is in
`gxr_tools/home_creator/vendor/sign_apk/LICENSE`.

## Editor

![Creator editor](screenshots/creator/editor.png)

The editor uses the manager's card/header styling and a three-column workspace:

- **Projects/settings** - recent projects, new home, package, environment,
  version, Auto day/night, texture size, JPEG quality and project deletion.
  Changes save immediately.
- **Variants/assets** - panorama, thumbnail and ambient OGG/Opus per variant.
  A live validation summary enables **Build .gxrhome** only when the project is
  valid. Several panorama variants can be included in one bundle.
- **Preview** - interactive three.js panorama, audio waveform/player and picker
  card. Drag to look around; the yaw slider sets the forward view and snaps the
  camera back to it.

The browser shell is token-guarded and only binds to `127.0.0.1`. The UI never
touches the headset; use GXR Manager to import and deploy. The creator remembers
the last open project. Deleting a project removes its folder under
`homes/projects` and its local library copy under `homes/library`; exported
`.gxrhome` bundles are kept.

The `preview` CLI command emits panorama and thumbnail previews plus
`report.json` for non-GUI inspection.

## Dependencies

- `Pillow` - image decoding, resizing and thumbnails
- `soundfile` - stereo-to-4-channel ambisonic conversion and waveform peaks
- `cryptography` - keys, certificates and signing
- `numpy` - perspective preview sampling
- `typer` / `rich` - CLI
- `fastapi` / `uvicorn` - local editor server
- `pywebview` - native window (falls back to the default browser)

The editor vendors three.js r160 for the local WebGL panorama preview; the
license is in `gxr_tools/home_creator/server/web/vendor/three/LICENSE`.

## Non-goals

- Installing or modifying stock Samsung environments
- Writing Home preferences
- Talking to ADB
- Custom shaders or particle systems
- Redistributing stock Samsung assets
- User-supplied GLB models or custom IBL/HDR lighting (future investigation)
