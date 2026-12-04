import re

from fastapi.testclient import TestClient

from gxr_tools.manager.core.homes import HomeConflict
from gxr_tools.manager.server.app import create_manager_app
from gxr_tools.manager.server.deps import get_home_library_service, get_homes_service


def _token(client):
    html = client.get("/").text
    return re.search(r'name="gxr-profiler-token" content="([^"]+)"', html).group(1)


class FakeHomes:
    def __init__(self):
        self.calls = []
        self.fail = ""

    def snapshot(self):
        if self.fail == "conflict":
            raise HomeConflict("switch away first")
        return {"home": {"installed": True}, "environments": []}

    def deploy_sample(self, **kwargs):
        self.calls.append(("deploy", kwargs))
        return {"ok": True}

    def remove_sample(self, **kwargs):
        self.calls.append(("remove", kwargs))
        return {"ok": True}

    def set_freeze(self, **kwargs):
        self.calls.append(("freeze", kwargs))
        return {"ok": True}

    def open_picker(self):
        self.calls.append(("picker", {}))
        return {"ok": True}

    def remove_environment(self, **kwargs):
        self.calls.append(("remove_env", kwargs))
        return {"ok": True}

    def deploy_built(self, **kwargs):
        self.calls.append(("deploy_built", kwargs))
        return {"ok": True}

    def plan(self, action, **kwargs):
        self.calls.append(("plan", {"action": action, **kwargs}))
        return {"ok": True, "action": action, "steps": [], "notes": []}

    def thumbnail(self, **kwargs):
        self.calls.append(("thumbnail", kwargs))
        return b"\x89PNG\r\n\x1a\n"

    def clear_thumbnail_cache(self):
        self.calls.append(("clear_cache", {}))
        return {"ok": True, "removed": 0, "files": 0, "bytes": 0}


class FakeLibrary:
    def __init__(self):
        self.calls = []

    def preview(self, data, filename=""):
        self.calls.append(("preview", len(data), filename))
        return {
            "ok": True,
            "import_id": "a" * 16,
            "filename": filename,
            "manifest": {"displayName": "My Home", "package": "dev.gxr.homes.myhome"},
            "thumbnail_url": "/api/homes/import/" + "a" * 16 + "/thumbnail",
            "warnings": [],
        }

    def thumbnail(self, import_id):
        self.calls.append(("thumbnail", import_id))
        return b"\x89PNG\r\n\x1a\n"

    def deploy(self, import_id, **kwargs):
        self.calls.append(("deploy", import_id, kwargs))
        return {"ok": True}

    def list_library(self):
        self.calls.append(("list", {}))
        return []

    def delete_library(self, package):
        self.calls.append(("delete", package))
        return {"ok": True}

    def list_exports(self):
        self.calls.append(("exports", {}))
        return [{"name": "demo.gxrhome", "package": "dev.gxr.homes.demo"}]

    def stage_export(self, name):
        self.calls.append(("stage_export", name))
        return {
            "ok": True,
            "import_id": "b" * 16,
            "filename": name,
            "manifest": {"displayName": "Demo", "package": "dev.gxr.homes.demo"},
            "thumbnail_url": "/api/homes/import/" + "b" * 16 + "/thumbnail",
            "warnings": [],
        }

    def export_thumbnail(self, name):
        self.calls.append(("export_thumbnail", name))
        return b"\x89PNG\r\n\x1a\n"


def _client():
    app = create_manager_app(serial="fake")
    homes = FakeHomes()
    library = FakeLibrary()
    app.dependency_overrides[get_homes_service] = lambda: homes
    app.dependency_overrides[get_home_library_service] = lambda: library
    return TestClient(app), homes, library


def test_homes_routes_require_token_for_changes():
    client, homes, _library = _client()
    assert client.get("/api/homes").status_code == 200
    assert client.post("/api/homes/sample/deploy", json={"confirm": True}).status_code == 403
    headers = {"X-GXR-Profiler-Token": _token(client)}
    response = client.post(
        "/api/homes/sample/deploy",
        json={"confirm": True, "freeze": False, "open_picker": False},
        headers=headers,
    )
    assert response.status_code == 200
    assert homes.calls == [("deploy", {"confirm": True, "freeze": False, "open_picker": False})]


def test_homes_routes_remove_freeze_picker_and_thumbnail():
    client, homes, _library = _client()
    headers = {"X-GXR-Profiler-Token": _token(client)}
    assert client.post("/api/homes/sample/remove", json={"confirm": True}, headers=headers).status_code == 200
    assert client.post("/api/homes/freeze", json={"enabled": True, "confirm": True}, headers=headers).status_code == 200
    assert client.post("/api/homes/open-picker", headers=headers).status_code == 200
    thumb = client.get("/api/homes/thumbnail?source=sample")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"].startswith("image/png")
    assert homes.calls[0][0] == "remove"
    assert homes.calls[1] == ("freeze", {"enabled": True, "confirm": True})
    assert homes.calls[2][0] == "picker"
    assert homes.calls[3][0] == "thumbnail"


def test_homes_plan_route():
    client, homes, _library = _client()
    assert client.post("/api/homes/plan", json={"action": "deploy"}).status_code == 403
    headers = {"X-GXR-Profiler-Token": _token(client)}
    response = client.post("/api/homes/plan", json={"action": "deploy", "freeze": False}, headers=headers)
    assert response.status_code == 200
    assert homes.calls[-1] == (
        "plan",
        {"action": "deploy", "freeze": False, "package": "", "environment": "", "thumbnail": ""},
    )


def test_homes_route_maps_conflict():
    client, homes, _library = _client()
    homes.fail = "conflict"
    assert client.get("/api/homes").status_code == 409


def test_homes_clear_thumbnail_cache_route():
    client, homes, _library = _client()
    headers = {"X-GXR-Profiler-Token": _token(client)}
    response = client.post("/api/homes/thumbnails/clear", headers=headers)
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert homes.calls[-1][0] == "clear_cache"


def test_homes_remove_environment_route():
    client, homes, _library = _client()
    headers = {"X-GXR-Profiler-Token": _token(client)}
    response = client.post(
        "/api/homes/remove",
        json={"package": "dev.gxr.homes.demo", "confirm": True},
        headers=headers,
    )
    assert response.status_code == 200
    assert homes.calls[-1] == ("remove_env", {"package": "dev.gxr.homes.demo", "confirm": True})


def test_import_upload_preview_deploy_routes():
    client, homes, library = _client()
    headers = {"X-GXR-Profiler-Token": _token(client)}
    assert client.post("/api/homes/import/upload", content=b"bundle").status_code == 403
    upload = client.post(
        "/api/homes/import/upload",
        content=b"bundle-bytes",
        headers={**headers, "X-GXR-Filename": "home.gxrhome"},
    )
    assert upload.status_code == 200
    assert upload.json()["import_id"] == "a" * 16
    thumb = client.get("/api/homes/import/" + "a" * 16 + "/thumbnail")
    assert thumb.status_code == 200
    assert thumb.content.startswith(b"\x89PNG")
    deploy = client.post(
        "/api/homes/import/deploy",
        json={
            "import_id": "a" * 16,
            "confirm": True,
            "freeze": False,
            "open_picker": False,
        },
        headers=headers,
    )
    assert deploy.status_code == 200
    assert library.calls[0] == ("preview", 12, "home.gxrhome")
    assert library.calls[1] == ("thumbnail", "a" * 16)
    assert library.calls[2] == (
        "deploy",
        "a" * 16,
        {"confirm": True, "freeze": False, "open_picker": False},
    )


def test_home_library_routes():
    client, homes, library = _client()
    headers = {"X-GXR-Profiler-Token": _token(client)}
    listed = client.get("/api/homes/library")
    assert listed.status_code == 200
    assert listed.json()["items"] == []
    deleted = client.post(
        "/api/homes/library/delete",
        json={"package": "dev.gxr.homes.demo"},
        headers=headers,
    )
    assert deleted.status_code == 200
    assert library.calls[-1] == ("delete", "dev.gxr.homes.demo")
    assert homes.calls == []


def test_home_export_routes():
    client, homes, library = _client()
    headers = {"X-GXR-Profiler-Token": _token(client)}
    listed = client.get("/api/homes/exports")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["name"] == "demo.gxrhome"

    denied = client.post("/api/homes/exports/stage", json={"name": "demo.gxrhome"})
    assert denied.status_code == 403
    staged = client.post(
        "/api/homes/exports/stage",
        json={"name": "demo.gxrhome"},
        headers=headers,
    )
    assert staged.status_code == 200
    assert staged.json()["import_id"] == "b" * 16
    assert library.calls[-1] == ("stage_export", "demo.gxrhome")

    thumb = client.get("/api/homes/exports/demo.gxrhome/thumbnail")
    assert thumb.status_code == 200
    assert thumb.content.startswith(b"\x89PNG")
    assert homes.calls == []
