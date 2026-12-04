"""Build a signed panorama Home APK and artifact directory from a project."""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable

from .apkbuild import BuildResult, build_home_apk
from .audio import AMBIENT_CHANNELS, inspect_ogg, to_first_order_ambisonic
from .ibl import build_black_ibl_zip
from .manifest import (
    APK_NAME,
    MANIFEST_NAME,
    PICKER_THUMB_NAME,
    PROJECT_NAME,
    README_NAME,
    AudioMetadata,
    HomeManifest,
    VariantManifest,
    readme_text,
)
from .panorama import (
    build_panorama_sphere_glb,
    encode_texture,
    load_equirectangular,
    normalize_width,
    perspective_preview,
)
from .project import AssetReport, Project, project_to_dict, validate_project
from .signing import load_or_generate_key
from .vendor.sign_apk.keys import KeyMaterial
from .xmlbuild import descriptor_xml, environment_list_xml

__all__ = ["BuildOutcome", "build_project"]


@dataclass
class BuildOutcome:
    artifact_dir: Path
    apk_path: Path
    manifest: dict
    result: BuildResult


def _png_bytes(path: Path) -> bytes:
    from PIL import Image

    with Image.open(path) as image:
        output = io.BytesIO()
        image.convert("RGB").save(output, format="PNG", optimize=True)
        return output.getvalue()


def _read_bytes(path: Path, limit_mb: int) -> bytes:
    data = path.read_bytes()
    if len(data) > limit_mb * 1024 * 1024:
        raise ValueError(f"{path.name} is larger than {limit_mb} MB")
    return data


def _auto_thumbnail(day_bytes: bytes, night_bytes: bytes) -> bytes:
    from PIL import Image, ImageDraw, ImageOps

    size = 512
    with Image.open(io.BytesIO(day_bytes)) as day_image, Image.open(io.BytesIO(night_bytes)) as night_image:
        day_square = ImageOps.fit(day_image.convert("RGB"), (size, size), Image.Resampling.LANCZOS)
        night_square = ImageOps.fit(night_image.convert("RGB"), (size, size), Image.Resampling.LANCZOS)
    output = Image.new("RGB", (size, size))
    output.paste(day_square.crop((0, 0, size // 2, size)), (0, 0))
    output.paste(night_square.crop((size // 2, 0, size, size)), (size // 2, 0))
    ImageDraw.Draw(output).rectangle([size // 2 - 1, 0, size // 2, size], fill=(245, 245, 245))
    buffer = io.BytesIO()
    output.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def build_project(
    project: Project,
    output_dir: str | Path,
    *,
    key_dir: str | Path,
    generate_previews: bool = True,
    progress: Callable[[str], None] | None = None,
    report: AssetReport | None = None,
    key: KeyMaterial | None = None,
) -> BuildOutcome:
    """Validate, build, sign and write a ``.gxrhome`` source directory."""
    report = report or validate_project(project, inspect_assets=True)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    preview_dir = output / "previews"
    if generate_previews:
        preview_dir.mkdir(parents=True, exist_ok=True)

    def note(message: str) -> None:
        if progress is not None:
            progress(message)

    assets: dict[str, bytes] = {}
    variant_manifest: list[VariantManifest] = []
    thumbnails: dict[str, bytes] = {}
    picker_png: bytes | None = None

    for variant in project.variants.values():
        note(f"preparing {variant.name}")
        variant_dir = f"resources/{project.environment}/{variant.name}"
        thumb_name = f"{variant.name}.png"
        model_name = f"{variant.name}.glb"
        audio_name = f"{variant.name}.ogg" if variant.ambient else ""

        image_data = _read_bytes(variant.panorama, 200)
        panorama = load_equirectangular(image_data)
        resized = normalize_width(panorama.image, variant.size or project.size)
        texture = encode_texture(resized, quality=variant.quality or project.quality, subsampling=0)
        assets[f"{variant_dir}/{model_name}"] = build_panorama_sphere_glb(texture, yaw_deg=variant.yaw)
        assets[f"{variant_dir}/{thumb_name}"] = perspective_preview(resized, yaw_deg=variant.yaw, size=512)
        if variant.thumbnail is not None:
            assets[f"{variant_dir}/{thumb_name}"] = _png_bytes(variant.thumbnail)
        if generate_previews:
            (preview_dir / f"{variant.name}-view.png").write_bytes(
                perspective_preview(resized, yaw_deg=variant.yaw, size=768)
            )

        # Home requires a skybox resource even for an unlit panorama.
        assets[f"{variant_dir}/lighting.zip"] = build_black_ibl_zip()

        audio_codec = ""
        audio_duration = 0.0
        audio_channels = 0
        audio_converted = False
        if variant.ambient is not None:
            audio_info = report.audio.get(variant.name) or inspect_ogg(variant.ambient)
            audio_data = _read_bytes(variant.ambient, 25)
            audio_converted = audio_info.channels != AMBIENT_CHANNELS
            if audio_converted:
                audio_data, audio_info = to_first_order_ambisonic(audio_data, audio_info)
            assets[f"{variant_dir}/{audio_name}"] = audio_data
            audio_codec = audio_info.codec
            audio_duration = audio_info.duration
            audio_channels = audio_info.channels

        image_info = report.images.get(variant.name)
        variant_manifest.append(
            VariantManifest(
                name=variant.name,
                thumbnail=thumb_name,
                model=model_name,
                width=image_info.width if image_info else None,
                height=image_info.height if image_info else None,
                yaw=variant.yaw,
                ambient_sound=audio_name,
                audio=AudioMetadata(
                    codec=audio_codec,
                    channels=audio_channels,
                    converted=audio_converted,
                    duration=audio_duration,
                ),
            )
        )
        thumbnails[variant.name] = assets[f"{variant_dir}/{thumb_name}"]
        if picker_png is None:
            picker_png = assets[f"{variant_dir}/{thumb_name}"]

    auto_thumb_name = ""
    if project.auto:
        day_thumb = thumbnails.get("day")
        night_thumb = thumbnails.get("night")
        if not day_thumb or not night_thumb:
            raise ValueError("auto theme requires day and night variants")
        auto_thumb_name = "auto.png"
        auto_png = _auto_thumbnail(day_thumb, night_thumb)
        assets[f"resources/{project.environment}/auto/{auto_thumb_name}"] = auto_png
        if generate_previews:
            (preview_dir / "auto.png").write_bytes(auto_png)

    if project.thumbnail is not None:
        picker_png = _png_bytes(project.thumbnail)
    if picker_png is None:
        raise ValueError("a picker thumbnail could not be generated")

    # Use a per-environment name for the APK thumbnail. Home also uses this
    # name for the fallback file in its private thumbnail directory, so a
    # constant name would make custom homes overwrite each other.
    picker_name = f"{project.environment}.png"
    assets["environment_list.xml"] = environment_list_xml(
        package=project.package,
        environment=project.environment,
        display_name=project.name,
        thumbnail=picker_name,
    )
    assets[f"resources/{project.environment}/environment_information_jxr.xml"] = descriptor_xml(
        environment=project.environment,
        variants=[item.to_dict() for item in variant_manifest],
        auto_thumbnail=auto_thumb_name,
    )
    assets[f"resources/{project.environment}/thumbnail/{picker_name}"] = picker_png

    note("signing APK")
    signing_key = key or load_or_generate_key(Path(key_dir) / "home-key.pem", Path(key_dir) / "home-cert.pem")
    apk_path = output / APK_NAME
    result = build_home_apk(
        apk_path,
        package=project.package,
        environment=project.environment,
        label=project.name,
        assets=assets,
        key=signing_key,
        version_code=project.version_code,
        version_name=project.version_name,
        thumbnail=picker_name,
    )

    manifest_model = HomeManifest(
        package=result.package,
        environment=result.environment,
        display_name=result.display_name,
        variants=variant_manifest,
        generator="gxr-home-creator",
        created_at=datetime.now(UTC).isoformat(),
        thumbnail=picker_name,
        apk=APK_NAME,
        version_code=result.version_code,
        version_name=result.version_name,
        signature=result.signature,
        certificate_sha256=result.certificate_sha256,
        sha256=result.sha256,
        size=result.size,
        auto=True if project.auto else None,
        compatibility={
            "homePackage": "com.samsung.android.app.xr.home",
            "testedHomeVersion": "1.0.02.4",
        },
        project=PROJECT_NAME,
    )
    manifest = manifest_model.to_dict()
    (output / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (output / PICKER_THUMB_NAME).write_bytes(picker_png)
    (output / PROJECT_NAME).write_text(
        json.dumps(project_to_dict(project, base_dir=project.base_dir), indent=2),
        encoding="utf-8",
    )
    (output / README_NAME).write_text(readme_text(), encoding="utf-8")
    if generate_previews:
        (preview_dir / "assets.json").write_text(
            json.dumps(report.as_dict(), indent=2, default=str),
            encoding="utf-8",
        )
    return BuildOutcome(artifact_dir=output, apk_path=apk_path, manifest=manifest, result=result)
