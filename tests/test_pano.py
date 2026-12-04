import io
import json
import struct
import zipfile

import pytest
from PIL import Image, ImageDraw

from gxr_tools.home_creator.panorama import (
    PanoramaError,
    build_panorama_home,
    load_equirectangular,
)
from gxr_tools.home_creator.signing import generate_key_material


def _pano_bytes(width=1024, height=512) -> bytes:
    image = Image.new("RGB", (width, height), (24, 34, 54))
    draw = ImageDraw.Draw(image)
    for index, color in enumerate([(200, 60, 60), (60, 180, 90), (60, 90, 220), (220, 200, 60)]):
        x = int((index * 0.25 + 0.125) * width)
        draw.rectangle([x - 40, height // 3, x + 40, height * 2 // 3], fill=color)
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


def test_pano_builds_sphere_apk(tmp_path):
    apk = tmp_path / "home.apk"
    result = build_panorama_home(
        apk,
        _pano_bytes(),
        package="dev.gxr.homes.myhome",
        environment="myhome",
        label="My Home",
        key=generate_key_material("Test"),
        yaw_deg=90,
        width=1024,
    )
    assert apk.is_file()
    assert result.signature
    assert result.sha256
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        assert "assets/resources/myhome/day/day.glb" in names
        glb = archive.read("assets/resources/myhome/day/day.glb")
    assert glb[:4] == b"glTF"
    json_length, json_type = struct.unpack("<I4s", glb[12:20])
    assert json_type == b"JSON"
    doc = json.loads(glb[20 : 20 + json_length])
    assert doc["images"][0]["mimeType"] == "image/jpeg"
    assert doc["materials"][0]["doubleSided"] is True
    assert doc["extensionsUsed"] == ["KHR_materials_unlit"]


def test_pano_rejects_bad_input(tmp_path):
    square = Image.new("RGB", (1024, 1024), (0, 0, 0))
    buffer = io.BytesIO()
    square.save(buffer, format="PNG")
    with pytest.raises(PanoramaError):
        load_equirectangular(buffer.getvalue())
    with pytest.raises(PanoramaError):
        load_equirectangular(b"")
    with pytest.raises(PanoramaError):
        build_panorama_home(
            tmp_path / "bad.apk",
            _pano_bytes(),
            package="bad",
            environment="home",
            label="Home",
            key=generate_key_material("Test"),
        )
    with pytest.raises(PanoramaError):
        build_panorama_home(
            tmp_path / "bad.apk",
            _pano_bytes(),
            package="dev.gxr.homes.home",
            environment="Home",
            label="Home",
            key=generate_key_material("Test"),
        )


def test_sphere_uv_faces_the_right_way():
    from gxr_tools.home_creator.panorama import build_panorama_sphere_glb

    glb = build_panorama_sphere_glb(b"jpeg", segments=8, rings=4, yaw_deg=0)
    json_length = struct.unpack("<I", glb[12:16])[0]
    doc = json.loads(glb[20 : 20 + json_length])
    chunk = 20 + json_length
    chunk_length = struct.unpack("<I", glb[chunk : chunk + 4])[0]
    binary = glb[chunk + 8 : chunk + 8 + chunk_length]

    def read(accessor_index, components):
        accessor = doc["accessors"][accessor_index]
        view = doc["bufferViews"][accessor["bufferView"]]
        stride = 12 if components == 3 else 8
        return [
            struct.unpack_from(f"<{components}f", binary, view["byteOffset"] + index * stride)
            for index in range(accessor["count"])
        ]

    positions = read(0, 3)
    uvs = read(1, 2)
    # Builder clamps to at least 12 segments / 8 rings: equator ring, stride 13.
    stride = 13
    ring = 4
    right = ring * stride + 3
    front = ring * stride + 6
    left = ring * stride + 9
    assert positions[right][0] > 40 and abs(uvs[right][0] - 0.75) < 0.01
    assert positions[front][2] < -40 and abs(uvs[front][0] - 0.5) < 0.01
    assert positions[left][0] < -40 and abs(uvs[left][0] - 0.25) < 0.01
    # The seam must stay at 1.0/0.0, not wrap the first vertex back to 0.
    seam_start = ring * stride
    seam_end = ring * stride + 12
    assert abs(uvs[seam_start][0] - 1.0) < 0.01
    assert abs(uvs[seam_end][0]) < 0.01
    assert uvs[seam_start][0] > uvs[ring * stride + 1][0] > uvs[seam_end][0]

    yawed = build_panorama_sphere_glb(b"jpeg", segments=8, rings=4, yaw_deg=90)
    json_length = struct.unpack("<I", yawed[12:16])[0]
    doc = json.loads(yawed[20 : 20 + json_length])
    chunk = 20 + json_length
    chunk_length = struct.unpack("<I", yawed[chunk : chunk + 4])[0]
    binary = yawed[chunk + 8 : chunk + 8 + chunk_length]
    uvs = read(1, 2)
    front = ring * stride + 6
    assert abs(uvs[front][0] - 0.75) < 0.01
