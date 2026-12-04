import re

from fastapi.testclient import TestClient

from gxr_tools.core.adb import AdbError
from gxr_tools.manager.server.app import create_manager_app
from gxr_tools.profiler.server.app import create_app as create_profiler_app


def _token(client):
    html = client.get("/").text
    return re.search(r'name="gxr-profiler-token" content="([^"]+)"', html).group(1)


class FakeDeviceService:
    def __init__(self):
        self.calls = []
        self.error = None

    def status(self):
        return {
            "connected": True,
            "serial": "192.168.0.2:5555",
            "devices": [{"serial": "192.168.0.2:5555", "state": "device"}],
            "adb": "adb",
            "adb_found": True,
            "error": "",
        }

    def connect(self, host, port, *, pair_port=None, pairing_code=""):
        self.calls.append((host, port, pair_port, pairing_code))
        if self.error is not None:
            raise self.error
        return {
            "serial": "192.168.0.2:5555",
            "status": self.status(),
            "paired": {"address": "192.168.0.2:41234"} if pair_port else None,
        }


def test_manager_device_status_and_connect_routes(tmp_path):
    app = create_manager_app(serial="fake")
    fake = FakeDeviceService()
    app.state.device = fake
    client = TestClient(app)
    token = _token(client)

    status = client.get("/api/device/status")
    assert status.status_code == 200
    assert status.json()["serial"] == "192.168.0.2:5555"

    body = {"host": "192.168.0.2", "port": 5555}
    assert client.post("/api/device/connect", json=body).status_code == 403

    response = client.post(
        "/api/device/connect",
        json=body,
        headers={"X-GXR-Profiler-Token": token},
    )
    assert response.status_code == 200
    assert response.json()["serial"] == "192.168.0.2:5555"
    assert fake.calls == [("192.168.0.2", 5555, None, "")]

    paired = client.post(
        "/api/device/connect",
        json={**body, "pair_port": 41234, "pairing_code": "123456"},
        headers={"X-GXR-Profiler-Token": token},
    )
    assert paired.status_code == 200
    assert fake.calls[-1] == ("192.168.0.2", 5555, 41234, "123456")

    assert (
        client.post(
            "/api/device/connect",
            json={"host": "", "port": 0},
            headers={"X-GXR-Profiler-Token": token},
        ).status_code
        == 422
    )

    fake.error = AdbError("failed to connect to 192.168.0.2:5555")
    failed = client.post(
        "/api/device/connect",
        json=body,
        headers={"X-GXR-Profiler-Token": token},
    )
    assert failed.status_code == 400
    assert "failed to connect" in failed.json()["detail"]


def test_profiler_registers_device_routes(tmp_path):
    app = create_profiler_app(str(tmp_path / "runs"))
    app.state.device = FakeDeviceService()
    client = TestClient(app)
    status = client.get("/api/device/status")
    assert status.status_code == 200
    assert status.json()["connected"] is True
