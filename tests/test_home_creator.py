import io
import json
import struct
import zipfile

import pytest

from gxr_tools.home_creator.axml import build_manifest, empty_resources_arsc
from gxr_tools.home_creator.glb import build_black_cube_glb
from gxr_tools.home_creator.ibl import build_black_ibl_zip
from gxr_tools.home_creator.sample import build_black_void
from gxr_tools.home_creator.signing import apk_signature_metadata
from gxr_tools.manager.core.apk import parse_axml_manifest, read_apk_metadata


def test_manifest_round_trips():
    data = build_manifest(package="dev.gxr.test", label="Test Home", version_code=7, version_name="1.2")
    attrs = parse_axml_manifest(data)
    assert attrs["package"] == "dev.gxr.test"
    assert attrs["versionCode"] == 7
    assert attrs["versionName"] == "1.2"
    assert len(empty_resources_arsc()) == 40


def test_black_cube_glb_is_valid_glb():
    glb = build_black_cube_glb()
    magic, version, length = struct.unpack("<4sII", glb[:12])
    assert magic == b"glTF"
    assert version == 2
    assert length == len(glb)
    json_len, json_kind = struct.unpack("<I4s", glb[12:20])
    assert json_kind == b"JSON"
    doc = json.loads(glb[20 : 20 + json_len])
    assert "KHR_materials_unlit" in doc["extensionsUsed"]
    assert doc["materials"][0]["doubleSided"] is True
    assert doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] == [0.0, 0.0, 0.0, 1.0]
    assert doc["meshes"][0]["primitives"][0]["indices"] == 1


def test_black_ibl_zip_has_expected_cubemap_files():
    archive = zipfile.ZipFile(io.BytesIO(build_black_ibl_zip()))
    names = set(archive.namelist())
    for face in ("px", "nx", "py", "ny", "pz", "nz"):
        assert f"black_skybox/{face}.rgb32f" in names
    for level in range(4):
        assert f"black_skybox/m{level}_px.rgb32f" in names
    assert "black_skybox/sh.txt" in names
    assert archive.read("black_skybox/px.rgb32f").startswith(b"\x89PNG\r\n\x1a\n")


def test_sample_builds_and_signs(tmp_path):
    from gxr_tools.home_creator.signing import generate_key_material

    result = build_black_void(tmp_path / "blackvoid.apk", generate_key_material("Test Home"))
    meta = read_apk_metadata(result.apk_path)
    assert meta["package"] == "dev.gxr.samples.blackvoid"
    assert meta["version_code"] == 1
    assert result.signature
    assert apk_signature_metadata(result.apk_path)["signature"] == result.signature
    with zipfile.ZipFile(result.apk_path) as archive:
        names = set(archive.namelist())
        assert "assets/resources/blackvoid/day/black.glb" in names
        assert "assets/resources/blackvoid/day/lighting.zip" in names
        assert "assets/resources/blackvoid/thumbnail/blackvoid.png" in names


def test_asset_paths_reject_traversal(tmp_path):
    from gxr_tools.home_creator.apkbuild import build_home_apk
    from gxr_tools.home_creator.signing import generate_key_material

    key = generate_key_material("Test")
    with pytest.raises(ValueError):
        build_home_apk(
            tmp_path / "bad.apk",
            package="dev.gxr.bad",
            environment="bad",
            label="Bad",
            assets={"../escape": b"x"},
            key=key,
        )
