import json
import struct
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from gxr_tools.home_creator.artifact import ArtifactError, bundle, extract_artifact, read_artifact
from gxr_tools.home_creator.audio import AudioError, inspect_ogg
from gxr_tools.home_creator.build import build_project
from gxr_tools.home_creator.manifest import AudioMetadata, HomeManifest, VariantManifest, validate_manifest
from gxr_tools.home_creator.project import ProjectError, load_project, validate_project


def _image(path: Path, width=1024, height=512) -> Path:
    image = Image.new("RGB", (width, height), (30, 60, 90))
    image.save(path, format="JPEG", quality=92)
    return path


def _ogg_page(payload: bytes, granule: int, sequence: int = 0) -> bytes:
    segments = []
    remaining = len(payload)
    while remaining >= 255:
        segments.append(255)
        remaining -= 255
    segments.append(remaining)
    header = (
        b"OggS"
        + b"\x00\x00"
        + struct.pack("<q", granule)
        + struct.pack("<I", 1)
        + struct.pack("<I", sequence)
        + b"\x00\x00\x00\x00"
        + bytes([len(segments)])
        + bytes(segments)
    )
    return header + payload


def _vorbis_ogg(path: Path, *, seconds=2.0) -> Path:
    header = (
        b"\x01vorbis"
        + struct.pack("<I", 0)
        + bytes([2])
        + struct.pack("<I", 48_000)
        + struct.pack("<i", 0)
        + struct.pack("<i", 0)
        + struct.pack("<i", 0)
        + bytes([0xB8, 1])
    )
    data = _ogg_page(header, 0, 0) + _ogg_page(b"\x01\x02\x03", int(48_000 * seconds), 1)
    path.write_bytes(data)
    return path


def _opus_ogg(path: Path, *, seconds=2.0) -> Path:
    pre_skip = 312
    header = (
        b"OpusHead"
        + bytes([1, 2])
        + struct.pack("<H", pre_skip)
        + struct.pack("<I", 48_000)
        + struct.pack("<h", 0)
        + bytes([0])
    )
    granule = pre_skip + int(48_000 * seconds)
    path.write_bytes(_ogg_page(header, 0, 0) + _ogg_page(b"\x01\x02\x03", granule, 1))
    return path


def _real_ogg(
    path: Path,
    *,
    seconds: float = 1.0,
    channels: int = 2,
    subtype: str = "VORBIS",
) -> Path:
    import numpy as np
    import soundfile as sf

    rate = 48_000
    time = np.arange(int(rate * seconds), dtype="float32") / rate
    left = 0.08 * np.sin(2 * np.pi * 220 * time)
    right = 0.08 * np.sin(2 * np.pi * 330 * time)
    if channels == 1:
        data = left[:, None]
    elif channels == 2:
        data = np.stack([left, right], axis=1)
    elif channels == 4:
        data = np.stack(
            [
                (left + right) * 0.70710678,
                (left - right) * 0.70710678,
                np.zeros_like(left),
                np.zeros_like(left),
            ],
            axis=1,
        )
    else:
        raise ValueError("test helper supports 1, 2 or 4 channels")
    sf.write(path, data.astype("float32"), rate, format="OGG", subtype=subtype)
    return path


def _project(tmp_path: Path, *, audio: Path | None = None) -> Path:
    image = _image(tmp_path / "day.jpg")
    variants = {
        "day": {"panorama": str(image), "yaw": 0},
        "night": {"panorama": str(image), "yaw": 180},
    }
    if audio is not None:
        variants["day"]["ambientSound"] = str(audio)
    data = {
        "schema": 1,
        "package": "dev.gxr.homes.creatorproject",
        "environment": "creatorproject",
        "name": "Creator Project",
        "versionCode": 2,
        "variants": variants,
        "size": 1024,
        "quality": 95,
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_audio_vorbis_and_opus(tmp_path):
    vorbis = inspect_ogg(_vorbis_ogg(tmp_path / "v.ogg", seconds=2.5))
    assert vorbis.codec == "vorbis"
    assert vorbis.sample_rate == 48_000
    assert vorbis.channels == 2
    assert vorbis.duration == pytest.approx(2.5, abs=0.01)

    opus = inspect_ogg(_opus_ogg(tmp_path / "o.ogg", seconds=3.0))
    assert opus.codec == "opus"
    assert opus.sample_rate == 48_000
    assert opus.duration == pytest.approx(3.0, abs=0.01)

    (tmp_path / "bad.ogg").write_bytes(b"not ogg")
    with pytest.raises(AudioError):
        inspect_ogg(tmp_path / "bad.ogg")


def test_relative_asset_path_cannot_escape_project_directory(tmp_path):
    data = {
        "schema": 1,
        "package": "dev.gxr.homes.escape",
        "environment": "escape",
        "name": "Escape",
        "variants": {"day": {"panorama": "../../outside.jpg"}},
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectError, match="escapes"):
        load_project(path)


def test_removed_model_and_ibl_fields_are_rejected(tmp_path):
    image = _image(tmp_path / "pano.jpg")
    for field, value in (
        ("model", "scene.glb"),
        ("skybox", "lighting.zip"),
        ("animationName", "Idle"),
    ):
        data = {
            "schema": 1,
            "package": "dev.gxr.homes.legacy",
            "environment": "legacy",
            "name": "Legacy",
            "variants": {"day": {"panorama": str(image), field: value}},
        }
        path = tmp_path / f"{field}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(ProjectError, match="removed"):
            load_project(path)


def test_auto_theme_builds_picker_entry(tmp_path):
    path = _project(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["auto"] = True
    path.write_text(json.dumps(data), encoding="utf-8")

    project = load_project(path)
    assert project.auto is True
    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    with zipfile.ZipFile(outcome.apk_path) as archive:
        names = set(archive.namelist())
        descriptor = archive.read("assets/resources/creatorproject/environment_information_jxr.xml").decode()
    assert "assets/resources/creatorproject/auto/auto.png" in names
    assert descriptor.index("<name>auto</name>") < descriptor.index("<name>day</name>")
    auto_xml = descriptor.split("<name>auto</name>", 1)[1].split("</environment>", 1)[0]
    assert "<path>resources/creatorproject/auto</path>" in auto_xml
    assert "<model>" not in auto_xml
    assert "<skybox>" not in auto_xml
    assert outcome.manifest.get("auto") is True
    project_data = json.loads((outcome.artifact_dir / "project.json").read_text(encoding="utf-8"))
    assert project_data["auto"] is True


def test_auto_requires_day_and_night(tmp_path):
    path = _project(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["auto"] = True
    data["variants"].pop("night")
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectError, match="auto theme requires"):
        validate_project(load_project(path))


def test_project_loads_and_builds_variants(tmp_path):
    audio = _real_ogg(tmp_path / "ambient.ogg", channels=2, subtype="VORBIS")
    project_path = _project(tmp_path, audio=audio)
    project = load_project(project_path)
    assert project.package == "dev.gxr.homes.creatorproject"
    assert set(project.variants) == {"day", "night"}
    report = validate_project(project)
    assert report.audio["day"].codec == "vorbis"
    assert report.audio["day"].channels == 2

    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=True)
    with zipfile.ZipFile(outcome.apk_path) as archive:
        names = set(archive.namelist())
        descriptor = archive.read("assets/resources/creatorproject/environment_information_jxr.xml").decode()
        catalogue = archive.read("assets/environment_list.xml").decode()
    assert "<thumbnail>creatorproject.png</thumbnail>" in catalogue
    assert "assets/resources/creatorproject/day/day.glb" in names
    assert "assets/resources/creatorproject/night/night.glb" in names
    assert "assets/resources/creatorproject/day/day.ogg" in names
    assert "assets/resources/creatorproject/day/lighting.zip" in names
    assert "assets/resources/creatorproject/thumbnail/creatorproject.png" in names
    assert "assets/resources/creatorproject/thumbnail/thumbnail.png" not in names
    assert "<ambientSound>day.ogg</ambientSound>" in descriptor
    assert descriptor.count("<environment>") == 2
    assert outcome.manifest["thumbnail"] == "creatorproject.png"
    assert outcome.manifest["variants"][0]["audioCodec"] == "vorbis"
    assert outcome.manifest["variants"][0]["audioChannels"] == 4
    assert outcome.manifest["variants"][0]["audioConverted"] is True
    assert (tmp_path / "artifact" / "previews" / "day-view.png").is_file()
    assert (tmp_path / "artifact" / "previews" / "assets.json").is_file()


def test_opus_audio_is_accepted_and_converted(tmp_path):
    audio = _real_ogg(tmp_path / "ambient.opus", seconds=1.0, subtype="OPUS")
    project = load_project(_project(tmp_path, audio=audio))
    report = validate_project(project)
    assert report.audio["day"].codec == "opus"
    assert report.audio["day"].channels == 2

    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    with zipfile.ZipFile(outcome.apk_path) as archive:
        names = set(archive.namelist())
        descriptor = archive.read("assets/resources/creatorproject/environment_information_jxr.xml").decode()
    assert "assets/resources/creatorproject/day/day.ogg" in names
    assert "<ambientSound>day.ogg</ambientSound>" in descriptor
    assert outcome.manifest["variants"][0]["audioCodec"] == "vorbis"
    assert outcome.manifest["variants"][0]["audioChannels"] == 4
    assert outcome.manifest["variants"][0]["audioConverted"] is True


def test_four_channel_audio_is_passed_through(tmp_path):
    audio = _real_ogg(tmp_path / "ambient.ogg", seconds=1.0, channels=4, subtype="VORBIS")
    project = load_project(_project(tmp_path, audio=audio))
    report = validate_project(project)
    assert report.audio["day"].channels == 4

    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    with zipfile.ZipFile(outcome.apk_path) as archive:
        stored = archive.read("assets/resources/creatorproject/day/day.ogg")
    assert stored == audio.read_bytes()
    assert outcome.manifest["variants"][0]["audioChannels"] == 4
    assert outcome.manifest["variants"][0]["audioConverted"] is False


def test_project_validation_errors(tmp_path):
    image = _image(tmp_path / "pano.jpg")
    bad = {
        "schema": 1,
        "package": "com.example.home",
        "environment": "home",
        "name": "Bad",
        "variants": {"day": {"panorama": str(image)}},
    }
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ProjectError):
        load_project(path)


def test_bundle_roundtrip_and_unsafe_zip(tmp_path):
    project = load_project(_project(tmp_path))
    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    target = bundle(outcome.artifact_dir, tmp_path / "home.gxrhome")
    artifact = read_artifact(target)
    assert artifact.manifest["package"] == project.package
    assert artifact.apk_bytes
    assert artifact.thumbnail_bytes.startswith(b"\x89PNG")

    bad = tmp_path / "unsafe.gxrhome"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("../escape.txt", b"x")
        archive.writestr("home.json", b"{}")
    with pytest.raises(ArtifactError):
        read_artifact(bad)


def test_variant_manifest_round_trips_audio_metadata():
    variant = VariantManifest(
        name="day",
        thumbnail="day.png",
        model="day.glb",
        width=1024,
        height=512,
        yaw=12.5,
        ambient_sound="day.ogg",
        audio=AudioMetadata(codec="vorbis", channels=4, converted=True, duration=12.5),
    )
    restored = VariantManifest.from_dict(variant.to_dict())
    assert restored == variant
    assert restored.to_dict()["audioConverted"] is True
    assert restored.to_dict()["ambientSound"] == "day.ogg"


def test_home_manifest_round_trips_and_preserves_extra_fields():
    manifest = HomeManifest(
        package="dev.gxr.homes.demo",
        environment="demo",
        display_name="Demo",
        variants=[VariantManifest(name="day", thumbnail="day.png", model="day.glb")],
        generator="gxr-home-creator",
        created_at="2026-01-01T00:00:00Z",
        thumbnail="thumbnail.png",
        apk="home.apk",
        signature="sig",
        sha256="a" * 64,
        size=123,
        auto=True,
        compatibility={"homePackage": "com.samsung.android.app.xr.home"},
        project="project.json",
        extra={"unknown": "kept"},
    )
    restored = HomeManifest.from_dict(manifest.to_dict())
    assert restored == manifest
    assert restored.to_dict()["unknown"] == "kept"
    assert restored.to_dict()["auto"] is True


def test_manifest_rejects_invalid_hash_and_audio_metadata(tmp_path):
    project = load_project(_project(tmp_path))
    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    validate_manifest(outcome.manifest)

    bad_hash = dict(outcome.manifest)
    bad_hash["sha256"] = "not-a-hash"
    with pytest.raises(ArtifactError, match="sha256"):
        validate_manifest(bad_hash)

    bad_audio = json.loads(json.dumps(outcome.manifest))
    bad_audio["variants"][0]["audioChannels"] = 9
    with pytest.raises(ArtifactError, match="channel"):
        validate_manifest(bad_audio)


def test_artifact_project_paths_are_relative(tmp_path):
    project = load_project(_project(tmp_path))
    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    data = json.loads((outcome.artifact_dir / "project.json").read_text(encoding="utf-8"))
    for variant in data["variants"].values():
        for key in ("panorama", "ambientSound", "thumbnail"):
            if key in variant:
                assert not Path(variant[key]).is_absolute()
                assert ":" not in variant[key]


def test_extract_rejects_directory_symlinks(tmp_path):
    source = tmp_path / "artifact-dir"
    source.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    try:
        (source / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation is unavailable")
    with pytest.raises(ArtifactError, match="symbolic link"):
        extract_artifact(source, tmp_path / "dir-out")


def test_extract_rejects_unsafe_paths_and_zip_bombs(tmp_path):
    unsafe = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(unsafe, "w") as archive:
        archive.writestr("..\\escape.txt", b"x")
    with pytest.raises(ArtifactError):
        extract_artifact(unsafe, tmp_path / "unsafe-out")

    ads = tmp_path / "ads.zip"
    with zipfile.ZipFile(ads, "w") as archive:
        archive.writestr("dir/file:stream", b"x")
    with pytest.raises(ArtifactError):
        extract_artifact(ads, tmp_path / "ads-out")

    bomb = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("zeros.bin", b"\x00" * (1024 * 1024))
    with pytest.raises(ArtifactError, match="compression ratio"):
        extract_artifact(bomb, tmp_path / "bomb-out")


def test_panorama_always_gets_black_ibl_placeholder(tmp_path):
    image = _image(tmp_path / "pano.jpg")
    project = {
        "schema": 1,
        "package": "dev.gxr.homes.placeholder",
        "environment": "placeholder",
        "name": "Placeholder",
        "variants": {"day": {"panorama": str(image)}},
        "size": 1024,
    }
    path = tmp_path / "project.json"
    path.write_text(json.dumps(project), encoding="utf-8")
    outcome = build_project(
        load_project(path),
        tmp_path / "artifact",
        key_dir=tmp_path / "keys",
        generate_previews=False,
    )
    with zipfile.ZipFile(outcome.apk_path) as archive:
        names = set(archive.namelist())
        descriptor = archive.read("assets/resources/placeholder/environment_information_jxr.xml").decode()
    assert "assets/resources/placeholder/day/lighting.zip" in names
    assert "<skybox>lighting.zip</skybox>" in descriptor
    assert outcome.manifest["variants"][0]["kind"] == "panorama"


def test_built_apk_matches_manifest_and_signature(tmp_path):
    from gxr_tools.home_creator.signing import apk_signature_metadata

    project = load_project(_project(tmp_path))
    outcome = build_project(project, tmp_path / "artifact", key_dir=tmp_path / "keys", generate_previews=False)
    assert apk_signature_metadata(outcome.apk_path)["signature"] == outcome.manifest["signature"]
    assert outcome.manifest["sha256"]
    assert outcome.manifest["variants"][0]["kind"] == "panorama"
