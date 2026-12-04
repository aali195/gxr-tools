"""Bundled Black Void sample home."""

from __future__ import annotations

from pathlib import Path

from .apkbuild import BuildResult, build_home_apk
from .glb import build_black_cube_glb
from .ibl import build_black_ibl_zip
from .png import black_void_thumbnail_png
from .vendor.sign_apk.keys import KeyMaterial
from .xmlbuild import descriptor_xml, environment_list_xml

SAMPLE_PACKAGE = "dev.gxr.samples.blackvoid"
SAMPLE_ENVIRONMENT = "blackvoid"
SAMPLE_LABEL = "Black Void"
SAMPLE_VERSION = 1
SAMPLE_THUMBNAIL = "blackvoid.png"


def build_black_void(output_path: str | Path, key: KeyMaterial) -> BuildResult:
    thumbnail = black_void_thumbnail_png(512)
    day_thumbnail = black_void_thumbnail_png(256)
    assets = {
        "environment_list.xml": environment_list_xml(
            package=SAMPLE_PACKAGE,
            environment=SAMPLE_ENVIRONMENT,
            display_name=SAMPLE_LABEL,
            thumbnail=SAMPLE_THUMBNAIL,
        ),
        f"resources/{SAMPLE_ENVIRONMENT}/environment_information_jxr.xml": descriptor_xml(
            environment=SAMPLE_ENVIRONMENT,
            variants=[{"name": "day", "thumbnail": SAMPLE_THUMBNAIL, "model": "black.glb"}],
        ),
        f"resources/{SAMPLE_ENVIRONMENT}/day/black.glb": build_black_cube_glb(),
        f"resources/{SAMPLE_ENVIRONMENT}/day/lighting.zip": build_black_ibl_zip(),
        f"resources/{SAMPLE_ENVIRONMENT}/day/{SAMPLE_THUMBNAIL}": day_thumbnail,
        f"resources/{SAMPLE_ENVIRONMENT}/thumbnail/{SAMPLE_THUMBNAIL}": thumbnail,
    }
    return build_home_apk(
        output_path,
        package=SAMPLE_PACKAGE,
        environment=SAMPLE_ENVIRONMENT,
        label=SAMPLE_LABEL,
        assets=assets,
        key=key,
        version_code=SAMPLE_VERSION,
        version_name="1.0",
        thumbnail=SAMPLE_THUMBNAIL,
    )
