"""FastAPI + webview application for the GXR Home Creator UI."""

from __future__ import annotations

import logging
import os
import secrets
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from gxr_tools.core.paths import ensure_writable_dir
from gxr_tools.core.server import (
    asset_version,
    can_open_browser,
    install_local_guard,
    resolve_port,
    start_uvicorn,
    wait_for_server,
)

from ..artifact import ArtifactError
from ..assets import AssetError
from ..audio import AudioError
from ..panorama import PanoramaError
from ..project import ProjectError
from ..store import CreatorError, CreatorNotFound, ProjectStore, asset_schema

WEB_DIR = str(Path(__file__).resolve().parent / "web")
COMMON_DIR = str(Path(__file__).resolve().parents[2] / "core" / "web_common")
JS_FILES = ("app.js", "preview.js")
log = logging.getLogger(__name__)


def _open_local_path(path: Path) -> None:
    """Open a folder in the platform file manager."""
    if os.name == "nt":
        os.startfile(str(path))  # noqa: S606
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        webbrowser.open(path.as_uri())


def _store(request: Request) -> ProjectStore:
    return request.app.state.store


def _fail(exc: Exception) -> HTTPException:
    if isinstance(exc, (CreatorError, CreatorNotFound)):
        return HTTPException(status_code=exc.status, detail=str(exc))
    if isinstance(exc, (ArtifactError, ProjectError, AssetError, AudioError, PanoramaError)):
        return HTTPException(status_code=400, detail=str(exc))
    log.error("unexpected creator operation failure", exc_info=(type(exc), exc, exc.__traceback__))
    return HTTPException(status_code=500, detail="internal creator error")


def create_creator_app(store: ProjectStore | None = None) -> FastAPI:
    app = FastAPI(title="GXR Home Creator")
    app.state.token = secrets.token_urlsafe(24)
    app.state.store = store or ProjectStore()

    @app.get("/")
    def index() -> HTMLResponse:
        html = (Path(WEB_DIR) / "index.html").read_text(encoding="utf-8")
        meta = f'<meta name="gxr-profiler-token" content="{app.state.token}" />'
        version = asset_version(
            os.path.join(COMMON_DIR, "common.js"),
            os.path.join(COMMON_DIR, "common.css"),
            os.path.join(WEB_DIR, "styles.css"),
            *(os.path.join(WEB_DIR, name) for name in JS_FILES),
        )
        html = html.replace("__GXR_ASSET_VERSION__", version)
        return HTMLResponse(html.replace("</head>", f"  {meta}\n</head>", 1))

    @app.get("/api/schema")
    def schema():
        return asset_schema()

    @app.get("/api/projects")
    def list_projects(request: Request):
        try:
            return {"projects": _store(request).list_projects()}
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/projects/new")
    def new_project(body: dict, request: Request):
        try:
            return _store(request).new(body)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/projects/open")
    def open_project(body: dict, request: Request):
        try:
            return _store(request).open(str(body.get("slug") or ""))
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/projects/close")
    def close_project(request: Request):
        try:
            return _store(request).close()
        except Exception as exc:
            raise _fail(exc) from exc

    @app.delete("/api/projects/{slug}")
    def delete_project(slug: str, request: Request):
        try:
            return _store(request).delete_project(slug)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/project")
    def project_state(request: Request):
        try:
            return _store(request).state()
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/project/fields")
    def project_fields(body: dict, request: Request):
        try:
            return _store(request).update_fields(body)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/project/variants")
    def add_variant(body: dict, request: Request):
        try:
            return _store(request).add_variant(body)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/project/variants/{name}")
    def update_variant(name: str, body: dict, request: Request):
        try:
            return _store(request).update_variant(name, body)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.delete("/api/project/variants/{name}")
    def remove_variant(name: str, request: Request):
        try:
            return _store(request).remove_variant(name)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/project/asset")
    async def upload_asset(
        request: Request,
        variant: str = "",
        kind: str = "",
        filename: str = "",
    ):
        try:
            data = await request.body()
            return _store(request).upload(variant, kind, filename, data)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.delete("/api/project/asset")
    def remove_asset(request: Request, variant: str = "", kind: str = ""):
        try:
            return _store(request).remove_asset(variant, kind)
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/preview/pano")
    def preview_pano(request: Request, variant: str, yaw: float = 0.0):
        try:
            data = _store(request).preview_panorama(variant, yaw)
            return Response(content=data, media_type="image/png", headers={"Cache-Control": "private, max-age=60"})
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/preview/equirect")
    def preview_equirect(request: Request, variant: str, width: int = 2048):
        try:
            data = _store(request).preview_equirectangular(variant, width)
            return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/preview/waveform")
    def preview_waveform(request: Request, variant: str, buckets: int = 240):
        try:
            return {"peaks": _store(request).preview_waveform(variant, buckets)}
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/preview/thumbnail")
    def preview_thumbnail(request: Request, variant: str, yaw: float | None = None):
        try:
            data = _store(request).preview_thumbnail(variant, yaw)
            return Response(content=data, media_type="image/png", headers={"Cache-Control": "private, max-age=60"})
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/asset/panorama")
    def asset_panorama(request: Request, variant: str):
        try:
            store = _store(request)
            return Response(
                content=store.asset_bytes(variant, "panorama"),
                media_type=store.asset_media_type(variant, "panorama"),
                headers={"Cache-Control": "private, max-age=60"},
            )
        except Exception as exc:
            raise _fail(exc) from exc

    @app.get("/api/asset/audio")
    def asset_audio(request: Request, variant: str):
        try:
            return Response(content=_store(request).asset_bytes(variant, "ambient"), media_type="audio/ogg")
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/project/build")
    def build_project_endpoint(request: Request):
        try:
            return _store(request).build()
        except Exception as exc:
            raise _fail(exc) from exc

    @app.post("/api/project/open-output")
    def open_output(request: Request):
        try:
            path = _store(request).exports
            ensure_writable_dir(str(path))
            _open_local_path(path)
            return {"ok": True, "path": str(path)}
        except Exception as exc:
            raise _fail(exc) from exc

    app.mount("/common", StaticFiles(directory=COMMON_DIR), name="common")
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    install_local_guard(app)
    return app


def run_ui(port: int = 8768, browser: bool = False, open_browser: bool = True) -> None:
    port = resolve_port(port)
    app = create_creator_app()
    url = f"http://127.0.0.1:{port}"

    webview = None
    if not browser:
        try:
            import webview as _wv

            _wv.settings["ALLOW_DOWNLOADS"] = True
            webview = _wv
        except Exception:
            webview = None

    if webview is None:
        import uvicorn

        print(f"GXR Home Creator: {url}  (Ctrl+C to stop)", flush=True)
        if open_browser and can_open_browser():
            threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        return

    thread = start_uvicorn(app, port)
    wait_for_server(url, thread)
    webview.create_window(
        "GXR Home Creator", url, width=1400, height=950, min_size=(1100, 720), maximized=True, text_select=True
    )
    webview.start()
