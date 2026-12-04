"""Home-environment listing, sample deployment and picker routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from gxr_tools.core.adb import AdbError

from ...core.file_errors import FileOperationError
from ...core.home_library import HomeImportError
from ...core.homes import HomeOperationError
from ..deps import HomeLibraryDep, HomesDep, IdleDep
from ..models import (
    HomeActionRequest,
    HomeExportRequest,
    HomeFreezeRequest,
    HomeImportDeployRequest,
    HomePlanRequest,
    HomeRemoveRequest,
)

log = logging.getLogger(__name__)
router = APIRouter()


def _fail(exc: Exception) -> HTTPException:
    if isinstance(exc, HomeOperationError):
        return HTTPException(status_code=exc.status, detail=str(exc))
    if isinstance(exc, HomeImportError):
        return HTTPException(status_code=exc.status, detail=str(exc))
    if isinstance(exc, FileOperationError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, AdbError):
        return HTTPException(status_code=503, detail=str(exc))
    log.exception("home-environment operation failed")
    return HTTPException(status_code=500, detail="home-environment operation failed")


@router.get("/api/homes")
def list_homes(homes: HomesDep):
    try:
        return homes.snapshot()
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/sample/deploy")
def deploy_sample(body: HomeActionRequest, homes: HomesDep, _idle: IdleDep):
    try:
        return homes.deploy_sample(
            confirm=body.confirm,
            freeze=body.freeze,
            open_picker=body.open_picker,
        )
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/sample/remove")
def remove_sample(body: HomeActionRequest, homes: HomesDep, _idle: IdleDep):
    try:
        return homes.remove_sample(confirm=body.confirm)
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/freeze")
def set_freeze(body: HomeFreezeRequest, homes: HomesDep, _idle: IdleDep):
    try:
        return homes.set_freeze(enabled=body.enabled, confirm=body.confirm)
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/remove")
def remove_environment(body: HomeRemoveRequest, homes: HomesDep, _idle: IdleDep):
    try:
        return homes.remove_environment(package=body.package, confirm=body.confirm)
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/plan")
def plan_home_change(body: HomePlanRequest, homes: HomesDep):
    try:
        return homes.plan(
            body.action,
            freeze=body.freeze,
            package=body.package,
            environment=body.environment,
            thumbnail=body.thumbnail,
        )
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/import/upload")
async def upload_import(request: Request, library: HomeLibraryDep, _idle: IdleDep):
    try:
        data = await request.body()
        return library.preview(data, request.headers.get("x-gxr-filename", ""))
    except Exception as exc:
        raise _fail(exc) from exc


@router.get("/api/homes/import/{import_id}/thumbnail")
def import_thumbnail(library: HomeLibraryDep, import_id: str):
    try:
        data = library.thumbnail(import_id)
        return Response(
            content=data,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=300"},
        )
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/import/deploy")
def deploy_import(body: HomeImportDeployRequest, library: HomeLibraryDep, _idle: IdleDep):
    try:
        return library.deploy(
            body.import_id,
            confirm=body.confirm,
            freeze=body.freeze,
            open_picker=body.open_picker,
        )
    except Exception as exc:
        raise _fail(exc) from exc


@router.get("/api/homes/exports")
def list_exports(library: HomeLibraryDep):
    try:
        return {"items": library.list_exports()}
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/exports/stage")
def stage_export(body: HomeExportRequest, library: HomeLibraryDep, _idle: IdleDep):
    try:
        return library.stage_export(body.name)
    except Exception as exc:
        raise _fail(exc) from exc


@router.get("/api/homes/exports/{name}/thumbnail")
def export_thumbnail(library: HomeLibraryDep, name: str):
    try:
        data = library.export_thumbnail(name)
        return Response(
            content=data,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=60"},
        )
    except Exception as exc:
        raise _fail(exc) from exc


@router.get("/api/homes/library")
def home_library(library: HomeLibraryDep):
    try:
        return {"items": library.list_library()}
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/library/delete")
def delete_library_item(body: HomeRemoveRequest, library: HomeLibraryDep):
    try:
        return library.delete_library(body.package)
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/open-picker")
def open_picker(homes: HomesDep, _idle: IdleDep):
    try:
        return homes.open_picker()
    except Exception as exc:
        raise _fail(exc) from exc


@router.get("/api/homes/thumbnail")
def home_thumbnail(
    homes: HomesDep,
    source: str = Query(..., min_length=1, max_length=32),
    package: str = Query("", max_length=255),
    environment: str = Query("", max_length=128),
    thumbnail: str = Query("", max_length=255),
    v: str = Query("", max_length=128),
):
    try:
        data = homes.thumbnail(
            source=source,
            package=package,
            environment=environment,
            thumbnail=thumbnail,
            cache_version=v,
        )
        return Response(
            content=data,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=60"},
        )
    except Exception as exc:
        raise _fail(exc) from exc


@router.post("/api/homes/thumbnails/clear")
def clear_home_thumbnail_cache(homes: HomesDep):
    try:
        return homes.clear_thumbnail_cache()
    except Exception as exc:
        raise _fail(exc) from exc
