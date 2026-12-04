"""Shared device-connection status and local API routes.

Both the profiler and manager use the same connect/pair flow. The routes are
deliberately thin: all subprocess work lives in :mod:`gxr_tools.core.adb`.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .adb import AdbError, adb_connect, adb_pair, device_status
from .app_settings import AppSettings

log = logging.getLogger(__name__)

router = APIRouter()


class DeviceConnectRequest(BaseModel):
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    pair_port: int | None = Field(default=None, ge=1, le=65535)
    pairing_code: str = Field(default="", max_length=32)


class DeviceConnectionService:
    """Own the shared ADB status and connect/pair flow for one app process."""

    def __init__(self, serial: str | None = None, settings: AppSettings | None = None) -> None:
        self.serial = serial
        self.settings = settings or AppSettings()

    def last_target(self) -> dict:
        host = self.settings.get("device", "host", "")
        host = host.strip() if isinstance(host, str) else ""
        try:
            port = int(self.settings.get("device", "port", 0))
        except (TypeError, ValueError):
            port = 0
        if not host or not 1 <= port <= 65535:
            return {"host": "", "port": None}
        return {"host": host, "port": port}

    def _remember_target(self, host: str, port: int) -> None:
        try:
            self.settings.update("device", {"host": host, "port": port})
        except OSError as exc:
            log.warning("could not save device address: %s", exc)

    def status(self) -> dict:
        return {**device_status(self.serial), "last_device": self.last_target()}

    def connect(
        self,
        host: str,
        port: int,
        *,
        pair_port: int | None = None,
        pairing_code: str = "",
    ) -> dict:
        code = (pairing_code or "").strip()
        paired = None
        if pair_port is not None or code:
            if pair_port is None:
                raise AdbError("enter the pairing port shown on the headset")
            if not code:
                raise AdbError("enter the pairing code shown on the headset")
            paired = adb_pair(host, pair_port, code)
        try:
            result = adb_connect(host, port, serial=self.serial)
        except AdbError as exc:
            if paired and paired.get("output"):
                raise AdbError(f"{paired['output']}\n{exc}") from exc
            raise
        status = self.status()
        if not status.get("connected"):
            detail = status.get("error") or f"connected to {result['address']} but the device is not ready"
            if result.get("output"):
                detail = f"{result['output']}\n{detail}"
            raise AdbError(detail)
        self._remember_target(host, port)
        status["last_device"] = self.last_target()
        result["paired"] = paired
        result["status"] = status
        return result


def get_device_service(request: Request) -> DeviceConnectionService:
    return request.app.state.device


DeviceDep = Annotated[DeviceConnectionService, Depends(get_device_service)]


@router.get("/api/device/status")
def get_device_status(device: DeviceDep):
    return device.status()


@router.post("/api/device/connect")
def connect_device(body: DeviceConnectRequest, device: DeviceDep):
    try:
        return device.connect(
            body.host,
            body.port,
            pair_port=body.pair_port,
            pairing_code=body.pairing_code,
        )
    except AdbError as exc:
        status_code = 503 if "adb executable not found" in str(exc) else 400
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
