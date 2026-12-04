import pytest

from gxr_tools.core import device_connection
from gxr_tools.core.adb import AdbError


def test_connect_pairs_before_connecting(monkeypatch):
    calls = []

    def fake_pair(host, port, code):
        calls.append(("pair", host, port, code))
        return {"address": f"{host}:{port}", "output": "Successfully paired"}

    def fake_connect(host, port, *, serial=None):
        calls.append(("connect", host, port, serial))
        return {"address": f"{host}:{port}", "serial": "ready"}

    monkeypatch.setattr(device_connection, "adb_pair", fake_pair)
    monkeypatch.setattr(device_connection, "adb_connect", fake_connect)
    monkeypatch.setattr(
        device_connection,
        "device_status",
        lambda serial=None: {"connected": True, "serial": "ready", "error": ""},
    )

    service = device_connection.DeviceConnectionService()
    result = service.connect("192.168.0.2", 5555, pair_port=41234, pairing_code="123456")
    assert calls == [
        ("pair", "192.168.0.2", 41234, "123456"),
        ("connect", "192.168.0.2", 5555, None),
    ]
    assert result["serial"] == "ready"


def test_connect_rejects_incomplete_pairing_and_unready_device(monkeypatch):
    service = device_connection.DeviceConnectionService()
    with pytest.raises(AdbError, match="pairing port"):
        service.connect("192.168.0.2", 5555, pairing_code="123456")
    with pytest.raises(AdbError, match="pairing code"):
        service.connect("192.168.0.2", 5555, pair_port=41234)

    monkeypatch.setattr(
        device_connection,
        "adb_connect",
        lambda host, port, *, serial=None: {"address": "192.168.0.2:5555", "serial": "ready"},
    )
    monkeypatch.setattr(
        device_connection,
        "device_status",
        lambda serial=None: {"connected": False, "serial": "", "error": "device is offline"},
    )
    with pytest.raises(AdbError, match="offline"):
        service.connect("192.168.0.2", 5555)
