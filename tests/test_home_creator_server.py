from __future__ import annotations

import io
import json
import struct
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from gxr_tools.home_creator.server.app import create_creator_app
from gxr_tools.home_creator.store import ProjectStore


def _jpeg(width: int = 1024, height: int = 512) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), (34, 68, 102)).save(output, format="JPEG", quality=88)
    return output.getvalue()


def _png(width: int = 256, height: int = 144) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (width, height), (20, 30, 40)).save(output, format="PNG")
    return output.getvalue()


def _ogg_page(payload: bytes, granule: int, sequence: int = 0) -> bytes:
    segments = []
    remaining = len(payload)
    while remaining >= 255:
        segments.append(255)
        remaining -= 255
    segments.append(remaining)
    return (
        b"OggS"
        + b"\x00\x00"
        + struct.pack("<q", granule)
        + struct.pack("<I", 1)
        + struct.pack("<I", sequence)
        + b"\x00\x00\x00\x00"
        + bytes([len(segments)])
        + bytes(segments)
        + payload
    )


def _real_ogg(*, seconds: float = 1.0, subtype: str = "VORBIS") -> bytes:
    import numpy as np
    import soundfile as sf

    rate = 48_000
    time = np.arange(int(rate * seconds), dtype="float32") / rate
    data = np.stack([0.1 * np.sin(2 * np.pi * 220 * time), 0.1 * np.sin(2 * np.pi * 330 * time)], axis=1)
    output = io.BytesIO()
    sf.write(output, data, rate, format="OGG", subtype=subtype)
    return output.getvalue()


def _opus_ogg(*, seconds: float = 2.0) -> bytes:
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
    return _ogg_page(header, 0, 0) + _ogg_page(b"\x01\x02\x03", granule, 1)


@pytest.fixture
def client(tmp_path):
    store = ProjectStore(
        root=tmp_path / "projects",
        exports=tmp_path / "exports",
        key_dir=tmp_path / "keys",
    )
    app = create_creator_app(store)
    test_client = TestClient(app)
    test_client.headers.update({"X-GXR-Profiler-Token": app.state.token})
    return test_client, store


def _create_project(client: TestClient) -> dict:
    response = client.post("/api/projects/new", json={"name": "Test Home"})
    assert response.status_code == 200, response.text
    state = response.json()
    assert state["active"] == "test-home"
    response = client.post("/api/project/variants", json={"name": "day"})
    assert response.status_code == 200, response.text
    return response.json()


def _upload(client: TestClient, variant: str, kind: str, filename: str, data: bytes):
    return client.post(
        f"/api/project/asset?variant={variant}&kind={kind}&filename={filename}",
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )


def test_index_serves_creator_shell(client):
    test_client, _ = client
    response = test_client.get("/")
    assert response.status_code == 200
    assert "GXR Home Creator" in response.text
    assert "gxr-profiler-token" in response.text
    assert 'type="importmap"' in response.text
    assert "preview.js" in response.text


def test_static_preview_assets_expose_camera_reset(client):
    test_client, _ = client
    preview = test_client.get("/static/preview.js")
    assert preview.status_code == 200
    assert "resetPanoramaView" in preview.text
    app = test_client.get("/static/app.js")
    assert app.status_code == 200
    assert "resetPanoramaView()" in app.text


def test_asset_schema_is_exposed_to_the_ui(client):
    test_client, _ = client
    response = test_client.get("/api/schema")
    assert response.status_code == 200
    kinds = response.json()["kinds"]
    assert kinds["panorama"]["accept"] == ".jpg,.jpeg,.png,.webp"
    assert kinds["ambient"]["extensions"] == [".ogg", ".opus"]
    assert kinds["ambient"]["limit"] == 25 * 1024 * 1024


def test_new_project_and_variant_defaults(client):
    test_client, _ = client
    state = _create_project(test_client)
    project = state["project"]
    assert project["environment"] == "testhome"
    assert project["package"] == "dev.gxr.homes.testhome"
    assert project["size"] == "8k"
    assert list(project["variants"]) == ["day"]
    assert state["validation"]["ok"] is False
    assert any("panorama" in item for item in state["validation"]["errors"])


def test_panorama_upload_enables_build_and_previews(client):
    test_client, _ = client
    _create_project(test_client)
    response = _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    assert response.status_code == 200, response.text
    state = response.json()
    panorama = state["assets"]["day"]["panorama"]
    assert panorama["width"] == 1024
    assert panorama["height"] == 512
    assert state["validation"]["ok"] is True
    assert state["assets"]["day"]["thumbnail"]["generated"] is True

    assert test_client.get("/api/asset/panorama?variant=day").headers["content-type"] == "image/jpeg"
    assert test_client.get("/api/preview/equirect?variant=day").headers["content-type"] == "image/jpeg"
    assert test_client.get("/api/preview/pano?variant=day&yaw=90").headers["content-type"] == "image/png"
    assert test_client.get("/api/preview/thumbnail?variant=day").headers["content-type"] == "image/png"
    assert panorama["asset_url"].startswith("/api/preview/equirect?")


def test_opus_ambient_upload_is_selectable_and_playable(client):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())

    response = _upload(test_client, "day", "ambient", "ambient.opus", _opus_ogg(seconds=3.0))
    assert response.status_code == 200, response.text
    ambient = response.json()["assets"]["day"]["ambient"]
    assert ambient["filename"] == "ambient.opus"
    assert ambient["codec"] == "opus"

    audio = test_client.get("/api/asset/audio?variant=day")
    assert audio.status_code == 200
    assert audio.headers["content-type"] == "audio/ogg"
    assert audio.content.startswith(b"OggS")

    rejected = _upload(test_client, "day", "ambient", "ambient.mp3", b"not ogg")
    assert rejected.status_code == 400
    assert ".ogg" in rejected.json()["detail"] and ".opus" in rejected.json()["detail"]


def test_legacy_ambient_key_still_previews(client):
    test_client, store = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    _upload(test_client, "day", "ambient", "ambient.ogg", _real_ogg(seconds=1.0))
    project_path = store.root / "test-home" / "project.json"
    data = json.loads(project_path.read_text(encoding="utf-8"))
    variant = data["variants"]["day"]
    variant["ambient"] = variant.pop("ambientSound")
    project_path.write_text(json.dumps(data), encoding="utf-8")

    state = test_client.get("/api/project").json()
    ambient = state["assets"]["day"].get("ambient")
    assert ambient and ambient["filename"] == "ambient.ogg"
    assert test_client.get("/api/preview/waveform?variant=day").status_code == 200

    removed = test_client.delete("/api/project/asset?variant=day&kind=ambient")
    assert removed.status_code == 200, removed.text
    assert "ambient" not in removed.json()["assets"]["day"]
    assert "ambient" not in removed.json()["project"]["variants"]["day"]


def test_waveform_peaks_are_generated_server_side(client):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    response = _upload(test_client, "day", "ambient", "ambient.ogg", _real_ogg(seconds=1.0))
    assert response.status_code == 200, response.text
    waveform = test_client.get("/api/preview/waveform?variant=day")
    assert waveform.status_code == 200
    peaks = waveform.json()["peaks"]
    assert len(peaks) == 240
    assert max(peaks) == 1.0
    assert all(0 <= value <= 1 for value in peaks)

    missing = test_client.get("/api/preview/waveform?variant=night")
    assert missing.status_code == 404


def test_invalid_upload_keeps_previous_asset(client):
    test_client, _ = client
    _create_project(test_client)
    assert _upload(test_client, "day", "panorama", "pano.jpg", _jpeg()).status_code == 200

    bad = _jpeg(width=1000, height=500)  # valid ratio but below the minimum width
    response = _upload(test_client, "day", "panorama", "pano.jpg", bad)
    assert response.status_code == 400
    assert "at least 1024" in response.json()["detail"]

    state = test_client.get("/api/project").json()
    assert state["assets"]["day"]["panorama"]["width"] == 1024
    assert state["validation"]["ok"] is True


def test_removed_asset_kinds_and_previews_are_rejected(client):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())

    for kind, filename, data in (
        ("model", "scene.glb", b"glTF"),
        ("skybox", "lighting.zip", b"PK"),
    ):
        response = _upload(test_client, "day", kind, filename, data)
        assert response.status_code == 400
        assert "unknown asset type" in response.json()["detail"]

    assert test_client.get("/api/preview/skybox?variant=day").status_code == 404
    assert test_client.get("/api/preview/skybox/face?variant=day&face=px").status_code == 404
    assert test_client.get("/api/asset/glb?variant=day").status_code == 404


def test_asset_removal_and_variant_removal(client):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())

    response = test_client.delete("/api/project/asset?variant=day&kind=panorama")
    assert response.status_code == 200, response.text
    assert "panorama" not in response.json()["assets"]["day"]

    response = test_client.delete("/api/project/variants/day")
    assert response.status_code == 200, response.text
    assert response.json()["project"]["variants"] == {}


def test_build_writes_bundle_and_exports(client, tmp_path):
    test_client, store = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    response = test_client.post("/api/project/fields", json={"size": "4k", "quality": 95})
    assert response.status_code == 200, response.text

    response = test_client.post("/api/project/build", json={})
    assert response.status_code == 200, response.text
    build = response.json()
    assert build["ok"] is True
    assert build["path"].endswith("testhome.gxrhome")
    assert build["size"] > 0
    assert (tmp_path / "exports" / "testhome.gxrhome").is_file()
    assert build["manifest"]["package"] == "dev.gxr.homes.testhome"
    assert build["manifest"]["variants"][0]["kind"] == "panorama"

    state = test_client.get("/api/project").json()
    assert state["build"]["path"] == build["path"]
    assert state["validation"]["ok"] is True


def test_auto_setting_requires_day_and_night(client):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())

    response = test_client.post("/api/project/fields", json={"auto": True})
    assert response.status_code == 400
    assert "day and night" in response.json()["detail"]

    test_client.post("/api/project/variants", json={"name": "night"})
    _upload(test_client, "night", "panorama", "night.jpg", _jpeg())
    response = test_client.post("/api/project/fields", json={"auto": True})
    assert response.status_code == 200, response.text
    assert response.json()["project"]["auto"] is True
    assert response.json()["validation"]["ok"] is True

    test_client.delete("/api/project/variants/night")
    state = test_client.get("/api/project").json()
    assert state["project"]["auto"] is True
    assert state["validation"]["ok"] is False
    assert any("day and night" in item for item in state["validation"]["errors"])


def test_delete_projects(client):
    test_client, store = client
    first = test_client.post("/api/projects/new", json={"name": "First"}).json()
    assert first["active"] == "first"
    second = test_client.post("/api/projects/new", json={"name": "Second"}).json()
    assert second["active"] == "second"
    assert (store.root / "first" / "project.json").is_file()

    package = first["project"]["package"]
    library = store.root.parent / "library" / package
    library.mkdir(parents=True)
    (library / "home.json").write_text("{}", encoding="utf-8")
    export = store.exports / "first.gxrhome"
    export.write_bytes(b"bundle")

    response = test_client.delete("/api/projects/first")
    assert response.status_code == 200, response.text
    state = response.json()
    assert state["active"] == "second"
    assert not (store.root / "first").exists()
    assert not library.exists()
    assert export.is_file()

    response = test_client.delete("/api/projects/second")
    assert response.status_code == 200, response.text
    state = response.json()
    assert state["active"] is None
    assert state["projects"] == []
    assert not (store.root / "second").exists()
    assert not (store.root / ".last-project").exists()


def test_unexpected_creator_error_is_internal_server_error(client, monkeypatch):
    test_client, store = client
    monkeypatch.setattr(store, "list_projects", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    response = test_client.get("/api/projects")
    assert response.status_code == 500
    assert response.json()["detail"] == "internal creator error"


def test_project_settings_validation(client):
    test_client, _ = client
    _create_project(test_client)
    assert test_client.post("/api/project/fields", json={"size": "16k"}).status_code == 400
    assert test_client.post("/api/project/fields", json={"quality": 80}).status_code == 400
    assert test_client.post("/api/project/fields", json={"package": "nope"}).status_code == 400

    response = test_client.post("/api/project/fields", json={"name": "Renamed", "size": "4k"})
    assert response.status_code == 200
    assert response.json()["project"]["name"] == "Renamed"
    assert response.json()["project"]["size"] == "4k"


def test_failed_build_preserves_previous_output(client, monkeypatch):
    test_client, store = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    assert test_client.post("/api/project/build", json={}).status_code == 200
    workspace = store.root / "test-home"
    old_apk = (workspace / "build" / "home.apk").read_bytes()
    old_export = (store.exports / "testhome.gxrhome").read_bytes()

    def fail(*args, **kwargs):
        raise RuntimeError("build failed")

    monkeypatch.setattr("gxr_tools.home_creator.store.build_project", fail)
    with pytest.raises(RuntimeError, match="build failed"):
        store.build()
    assert (workspace / "build" / "home.apk").read_bytes() == old_apk
    assert (store.exports / "testhome.gxrhome").read_bytes() == old_export


def test_bundle_contents_are_readable(client, tmp_path):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    test_client.post("/api/project/fields", json={"size": "4k"})
    test_client.post("/api/project/build", json={})
    bundle = tmp_path / "exports" / "testhome.gxrhome"
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
    assert {"home.apk", "home.json", "project.json", "thumbnail.png", "README.txt"} <= names


def test_unknown_variant_is_rejected(client):
    test_client, _ = client
    _create_project(test_client)
    response = test_client.get("/api/asset/panorama?variant=missing")
    assert response.status_code == 404


def test_project_json_is_plain_and_relative(client, tmp_path):
    test_client, _ = client
    _create_project(test_client)
    _upload(test_client, "day", "panorama", "pano.jpg", _jpeg())
    path = tmp_path / "projects" / "test-home" / "project.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["variants"]["day"]["panorama"].startswith("assets/")
    assert "/" in data["variants"]["day"]["panorama"]
    assert "\\" not in data["variants"]["day"]["panorama"]


def test_last_project_is_restored(tmp_path):
    first = ProjectStore(root=tmp_path / "projects", exports=tmp_path / "exports")
    state = first.new({"name": "Remember Me"})
    slug = state["active"]
    second = ProjectStore(root=tmp_path / "projects", exports=tmp_path / "exports")
    assert second.state()["active"] == slug
    second.close()
    third = ProjectStore(root=tmp_path / "projects", exports=tmp_path / "exports")
    assert third.state()["active"] is None


def test_generated_thumbnail_honors_variant_yaw(client):
    test_client, _ = client
    _create_project(test_client)
    output = io.BytesIO()
    image = Image.new("RGB", (1024, 512), (20, 20, 20))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, 511, 511], fill=(220, 40, 40))
    image.save(output, format="JPEG", quality=92)
    assert _upload(test_client, "day", "panorama", "split.jpg", output.getvalue()).status_code == 200

    home = test_client.get("/api/preview/thumbnail?variant=day&yaw=0").content
    turned = test_client.get("/api/preview/thumbnail?variant=day&yaw=180").content
    assert home != turned

    state = test_client.post("/api/project/variants/day", json={"yaw": 180}).json()
    thumbnail = state["assets"]["day"]["thumbnail"]
    assert "yaw=180" in thumbnail["url"]
    assert "yaw=180" in state["assets"]["day"]["panorama"]["preview_url"]
